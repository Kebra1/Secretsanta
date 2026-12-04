"""Приглашения только по ссылке. В базе лежит лишь хеш; сам токен выводится из id приглашения и секрета сервера."""
import base64, hashlib, hmac, os, time
from uuid import UUID
import httpx
from fastapi import APIRouter, HTTPException, BackgroundTasks, Request
from pydantic import BaseModel, ConfigDict
from .audit import record
from .db import new_id, utcnow
from .deps import DB, ME, digest, notify, rate_limit

router = APIRouter(prefix="/api")

def _secret() -> bytes:
    value = os.getenv("INVITE_SECRET") or os.getenv("CRON_SECRET")
    if not value:
        if os.getenv("VERCEL"):
            raise HTTPException(503, "Не настроен секрет приглашений")
        value = "local-development-only"
    return value.encode()

def token_for(invitation_id: str) -> str:
    return base64.urlsafe_b64encode(hmac.new(_secret(), b"invite:" + invitation_id.encode(), hashlib.sha256).digest()).decode().rstrip("=")

def revoke_own(con, gid, user_id):
    changed = con.execute("UPDATE group_invitations SET revoked_at=? WHERE group_id=? AND created_by=? AND revoked_at IS NULL",
                          (utcnow(), gid, user_id)).rowcount
    if changed:
        record(con, "invitation_revoked", gid, user_id)

def create_invitation(con, gid, user_id, single_use=False) -> str:
    """Отзывает прежнюю ссылку этого пользователя и создаёт новую."""
    revoke_own(con, gid, user_id)
    iid = new_id()
    token = token_for(iid)
    days = int(os.getenv("INVITE_TTL_DAYS") or 0)
    con.execute("INSERT INTO group_invitations(id,group_id,token_hash,created_by,expires_at,created_at,single_use) VALUES(?,?,?,?,?,?,?)",
                (iid, gid, digest(token), user_id, int(time.time()) + days * 86400 if days else None, utcnow(), int(single_use)))
    record(con, "invitation_created", gid, user_id)
    return token

_main_app: dict = {}

def has_main_app(token: str) -> bool:
    """Включён ли Main Mini App в BotFather: от этого зависит формат ссылки."""
    if token not in _main_app:
        try:
            r = httpx.get(f"https://api.telegram.org/bot{token}/getMe", timeout=5).json()
            if not r.get("ok"):
                return False
            _main_app[token] = bool(r["result"].get("has_main_web_app"))
        except Exception:
            return False
    return _main_app[token]

def invite_url(request: Request, token: str) -> str:
    bot, param = os.getenv("BOT_USERNAME", ""), "invite_" + token
    if not bot:
        return f"{str(request.base_url).rstrip('/')}/?join={param}"
    app_name = os.getenv("TELEGRAM_APP_NAME")
    if app_name:
        return f"https://t.me/{bot}/{app_name}?startapp={param}"
    key = "startapp" if os.getenv("BOT_TOKEN") and has_main_app(os.environ["BOT_TOKEN"]) else "start"
    return f"https://t.me/{bot}?{key}={param}"

def locked_group(con, gid, u):
    from .groups import member_group
    con.lock_group(gid)
    return member_group(con, gid, u)  # только участники

class NewInvite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    single_use: bool = False

@router.get("/groups/{gid}/invitations/current", dependencies=[rate_limit("invite-owner", 60)])
def current(gid: UUID, request: Request, u=ME, con=DB):
    g = locked_group(con, str(gid), u)
    row = con.execute("SELECT id,token_hash,expires_at,single_use FROM group_invitations WHERE group_id=? AND created_by=? AND revoked_at IS NULL",
                      (g["id"], u["id"])).fetchone()
    if not row or g["status"] != "OPEN" or (row["expires_at"] and row["expires_at"] <= time.time()):
        return {"url": None, "single_use": False}
    token = token_for(row["id"])
    return {"url": invite_url(request, token) if digest(token) == row["token_hash"] else None, "single_use": bool(row["single_use"])}

@router.post("/groups/{gid}/invitations", dependencies=[rate_limit("invite-owner", 60)])
def regenerate(gid: UUID, request: Request, body: NewInvite | None = None, u=ME, con=DB):
    g = locked_group(con, str(gid), u)
    if g["status"] != "OPEN":
        raise HTTPException(409, "Группа больше не принимает участников")
    single = bool(body and body.single_use)
    return {"url": invite_url(request, create_invitation(con, g["id"], u["id"], single)), "single_use": single}

@router.delete("/groups/{gid}/invitations/current", dependencies=[rate_limit("invite-owner", 60)])
def revoke(gid: UUID, u=ME, con=DB):
    g = locked_group(con, str(gid), u)
    revoke_own(con, g["id"], u["id"])
    return {"ok": True}

@router.get("/groups/{gid}/invitations", dependencies=[rate_limit("invite-owner", 60)])
def active_list(gid: UUID, u=ME, con=DB):
    """Организатор видит все действующие ссылки (без токенов), участник только свою."""
    g = locked_group(con, str(gid), u)
    rows = con.execute("SELECT i.id,i.created_by,i.single_use,x.display_name FROM group_invitations i LEFT JOIN users x ON x.id=i.created_by "
                       "WHERE i.group_id=? AND i.revoked_at IS NULL ORDER BY i.created_at", (g["id"],)).fetchall()
    return [{"id": r["id"], "creator": r["display_name"], "mine": r["created_by"] == u["id"], "single_use": bool(r["single_use"])}
            for r in rows if g["owner_id"] == u["id"] or r["created_by"] == u["id"]]

@router.delete("/groups/{gid}/invitations/{invitation_id}", dependencies=[rate_limit("invite-owner", 60)])
def revoke_one(gid: UUID, invitation_id: UUID, u=ME, con=DB):
    g = locked_group(con, str(gid), u)
    row = con.execute("SELECT created_by FROM group_invitations WHERE id=? AND group_id=?", (str(invitation_id), g["id"])).fetchone()
    if not row or (g["owner_id"] != u["id"] and row["created_by"] != u["id"]):
        raise HTTPException(404, "Приглашение не найдено")
    if con.execute("UPDATE group_invitations SET revoked_at=? WHERE id=? AND revoked_at IS NULL", (utcnow(), str(invitation_id))).rowcount:
        record(con, "invitation_revoked", g["id"], u["id"])
    return {"ok": True}

def resolve(con, token: str, user_id: str, lock=False):
    """Проверяет приглашение. Возвращает (группа, уже участник)."""
    inv = len(token) <= 64 and con.execute("SELECT * FROM group_invitations WHERE token_hash=?", (digest(token),)).fetchone()
    if not inv:
        raise HTTPException(404, "Приглашение не найдено: проверьте ссылку")
    if lock:
        con.lock_group(inv["group_id"])
        inv = con.execute("SELECT * FROM group_invitations WHERE id=?", (inv["id"],)).fetchone()
    g = con.execute("SELECT * FROM groups WHERE id=?", (inv["group_id"],)).fetchone()
    if con.execute("SELECT 1 FROM group_members WHERE group_id=? AND user_id=?", (g["id"], user_id)).fetchone():
        return g, True
    if inv["revoked_at"]:
        raise HTTPException(410, "Это приглашение уже использовано или отозвано")
    if inv["expires_at"] and inv["expires_at"] <= time.time():
        raise HTTPException(410, "Срок приглашения истёк")
    if g["status"] == "CANCELLED":
        raise HTTPException(409, "Эта группа отменена")
    if g["status"] != "OPEN":
        raise HTTPException(409, "Жеребьёвка уже прошла: группа не принимает участников")
    return g, False

@router.get("/invitations/{token}", dependencies=[rate_limit("invite-view", 30)])
def preview(token: str, u=ME, con=DB):
    from .groups import money
    g, member = resolve(con, token, u["id"])
    if member:
        return {"already_member": True, "group_id": g["id"]}
    count = con.execute("SELECT COUNT(*) c FROM group_members WHERE group_id=?", (g["id"],)).fetchone()["c"]
    return {"already_member": False, "group": {"name": g["name"], "budget_min": money(g["budget_min"]), "budget_max": money(g["budget_max"]),
            "currency": g["currency"], "draw_date": g["draw_date"], "exchange_date": g["exchange_date"], "participants": count}}

@router.post("/invitations/{token}/join", dependencies=[rate_limit("invite-join", 20)])
def join(token: str, bg: BackgroundTasks, u=ME, con=DB):
    g, member = resolve(con, token, u["id"], lock=True)
    if not member:
        added = con.execute("INSERT INTO group_members(id,group_id,user_id,role,joined_at) VALUES(?,?,?,'MEMBER',?) "
                            "ON CONFLICT(group_id,user_id) DO NOTHING", (new_id(), g["id"], u["id"], utcnow())).rowcount
        if added:
            record(con, "member_joined", g["id"], u["id"])
            con.execute("UPDATE group_invitations SET revoked_at=? WHERE token_hash=? AND single_use=1", (utcnow(), digest(token)))
            notify(bg, con, [g["owner_id"]], f"🎄 {u['display_name']} вступает в группу «{g['name']}»")
    return {"group_id": g["id"], "already_member": member}
