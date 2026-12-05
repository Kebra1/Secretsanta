"""Автоматическая регистрация, сессии, профиль и удаление аккаунта."""
import os, secrets, time
from typing import Literal
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from .audit import exclusion_pairs, rebalance, record
from .db import new_id, utcnow
from .deps import DB, ME, bearer, digest, notify, rate_limit
from .draw import draw, DrawImpossible
from .i18n import LANGS, user_lang
from .telegram_auth import InvalidInitData, verify_init_data

router = APIRouter(prefix="/api")

def clean(value, limit):
    return value[:limit] if isinstance(value, str) and value else None

def upsert_user(con, tg: dict) -> dict:
    """Один запрос с ON CONFLICT: параллельные первые входы не создают дублей."""
    first, last = clean(tg.get("first_name"), 100), clean(tg.get("last_name"), 100)
    photo = clean(tg.get("photo_url"), 1000)
    if photo and not photo.startswith("https://"):
        photo = None
    now = utcnow()
    return dict(con.execute(
        "INSERT INTO users(id,telegram_id,first_name,last_name,username,photo_url,language_code,display_name,created_at,updated_at,last_login_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(telegram_id) DO UPDATE SET first_name=excluded.first_name,last_name=excluded.last_name,"
        "username=excluded.username,photo_url=excluded.photo_url,language_code=excluded.language_code,"
        "updated_at=excluded.updated_at,last_login_at=excluded.last_login_at RETURNING *",
        (new_id(), tg["id"], first, last, clean(tg.get("username"), 100), photo, clean(tg.get("language_code"), 20),
         " ".join(filter(None, [first, last]))[:150], now, now, now)).fetchone())

def public(u: dict) -> dict:
    return {"id": u["id"], "telegram_id": str(u["telegram_id"]), "first_name": u["first_name"], "last_name": u["last_name"],
            "username": u["username"], "photo_url": u["photo_url"], "language_code": u["language_code"],
            "display_name": u["display_name"], "avatar": u["custom_avatar"] or u["photo_url"],
            "lang": user_lang(u), "lang_chosen": u.get("lang") in LANGS}

def dev_mode() -> bool:
    return os.getenv("DEV_AUTH") == "1" and not os.getenv("VERCEL")

class AuthIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    init_data: str = Field(min_length=1, max_length=4096)

@router.post("/auth/telegram", dependencies=[rate_limit("auth", 30)])
def authenticate(body: AuthIn, con=DB):
    if dev_mode() and body.init_data.startswith("dev:") and body.init_data[4:].isdigit():
        n = int(body.init_data[4:])
        tg = {"id": n, "first_name": ["Алия", "Данияр", "Сапар", "Мадина", "Арман", "Диана"][n % 6]}
    else:
        try:
            tg = verify_init_data(body.init_data, os.getenv("BOT_TOKEN") or os.getenv("TELEGRAM_BOT_TOKEN", ""))
        except InvalidInitData as e:
            raise HTTPException(401, "Сессия Telegram устарела: закройте приложение и откройте снова" if e.expired
                                else "Не удалось подтвердить вход через Telegram")
    u = upsert_user(con, tg)
    token, now = secrets.token_urlsafe(32), int(time.time())
    ttl = int(os.getenv("SESSION_TTL") or 43200)
    con.execute("DELETE FROM sessions WHERE expires_at<=?", (now,))
    con.execute("INSERT INTO sessions(token_hash,user_id,expires_at) VALUES(?,?,?)", (digest(token), u["id"], now + ttl))
    return {"authenticated": True, "user": public(u), "token": token, "expires_in": ttl}

@router.get("/auth/me")
def auth_me(u=ME):
    return {"authenticated": True, "user": public(u)}

@router.post("/auth/logout")
def logout(token: str = Depends(bearer), con=DB):
    if token:
        con.execute("DELETE FROM sessions WHERE token_hash=?", (digest(token),))
    return {"ok": True}

class ProfileIn(BaseModel):
    name: str = Field(min_length=1, max_length=40, pattern=r"\S")
    avatar: str | None = Field(None, max_length=60000, pattern=r"^data:image/jpeg;base64,[A-Za-z0-9+/=]+$")

@router.put("/me")
def edit_me(body: ProfileIn, u=ME, con=DB):
    con.execute("UPDATE users SET display_name=?, custom_avatar=COALESCE(?,custom_avatar), updated_at=? WHERE id=?",
                (body.name.strip(), body.avatar, utcnow(), u["id"]))
    return {"ok": True}

class LangIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lang: Literal["kk", "ru", "en"]

@router.put("/me/lang")
def set_lang(body: LangIn, u=ME, con=DB):
    """Язык интерфейса и сообщений бота."""
    con.execute("UPDATE users SET lang=?, updated_at=? WHERE id=?", (body.lang, utcnow(), u["id"]))
    return {"ok": True, "lang": body.lang}

@router.delete("/me")
def delete_me(bg: BackgroundTasks, u=ME, con=DB):
    me = u["id"]
    for p in con.execute("SELECT group_id,receiver FROM pairs WHERE giver=?", (me,)).fetchall():
        gid, r = p["group_id"], p["receiver"]
        con.lock_group(gid)
        name = con.execute("SELECT name FROM groups WHERE id=?", (gid,)).fetchone()["name"]
        g = con.execute("SELECT giver FROM pairs WHERE group_id=? AND receiver=?", (gid, me)).fetchone()["giver"]
        left = [x["user_id"] for x in con.execute("SELECT user_id FROM group_members WHERE group_id=? AND user_id!=?", (gid, me)).fetchall()]
        ex = exclusion_pairs(con, gid)
        con.execute("DELETE FROM pairs WHERE group_id=? AND (giver=? OR receiver=?)", (gid, me, me))
        if g != r and frozenset((g, r)) not in {frozenset(e) for e in ex}:
            con.execute("INSERT INTO pairs(group_id,giver,receiver) VALUES(?,?,?)", (gid, g, r))
            notify(bg, con, [g], "recipient_changed", name=name)
        else:  # цепочку не склеить: новая жеребьёвка для группы
            con.execute("DELETE FROM pairs WHERE group_id=?", (gid,))
            notify(bg, con, left, "redraw", name=name)
            try:
                for a, b in draw(left, ex).items():
                    con.execute("INSERT INTO pairs(group_id,giver,receiver) VALUES(?,?,?)", (gid, a, b))
            except DrawImpossible:
                con.execute("UPDATE groups SET status='OPEN' WHERE id=? AND status!='CANCELLED'", (gid,))
    # аккаунт удаляется, поэтому группы переходят другому участнику
    for g in con.execute("SELECT id FROM groups WHERE owner_id=?", (me,)).fetchall():
        nxt = con.execute("SELECT user_id FROM group_members WHERE group_id=? AND user_id!=? ORDER BY joined_at", (g["id"], me)).fetchone()
        if nxt:
            con.execute("UPDATE groups SET owner_id=? WHERE id=?", (nxt["user_id"], g["id"]))
            con.execute("UPDATE group_members SET role='OWNER' WHERE group_id=? AND user_id=?", (g["id"], nxt["user_id"]))
        else:
            con.execute("DELETE FROM groups WHERE id=?", (g["id"],))
    opened = [r["id"] for r in con.execute("SELECT g.id FROM groups g JOIN group_members m ON m.group_id=g.id WHERE m.user_id=? AND g.status='OPEN'", (me,)).fetchall()]
    record(con, "account_deleted")
    con.execute("UPDATE audit_log SET actor_id=NULL WHERE actor_id=?", (me,))
    con.execute("DELETE FROM users WHERE id=?", (me,))
    for gid in opened:
        if con.execute("SELECT 1 FROM groups WHERE id=?", (gid,)).fetchone():
            rebalance(con, gid)
    return {"ok": True}
