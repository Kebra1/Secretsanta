import asyncio, os, secrets, time
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import httpx
from fastapi import FastAPI, Depends, Header, HTTPException, BackgroundTasks
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from .auth import verify_init_data
from .db import connect
from .draw import draw, DrawImpossible
from .jobs import perform_draw, tick, today
from .bot import poll, send, handle, set_webhook, webhook_secret

@asynccontextmanager
async def lifespan(_):
    async def scheduler():
        while True:
            try:
                await asyncio.to_thread(tick)
            except Exception as e:
                print("scheduler:", type(e).__name__)
            await asyncio.sleep(60)
    tasks = []
    if os.getenv("VERCEL"):
        await asyncio.to_thread(set_webhook)
    else:
        tasks.append(asyncio.create_task(scheduler()))
        if os.getenv("BOT_TOKEN"):
            tasks.append(asyncio.create_task(poll()))
    yield
    for t in tasks:
        t.cancel()

app = FastAPI(title="Тайный Санта", lifespan=lifespan)

def db():
    con = connect()
    try:
        yield con
        con.commit()
    finally:
        con.close()

def me(x_init_data: str = Header(""), x_dev_user: str = Header(""), con=Depends(db, scope="function")):
    if os.getenv("DEV_AUTH") == "1" and not os.getenv("VERCEL") and x_dev_user.isdigit():
        names = ["Алия", "Данияр", "Сапар", "Мадина", "Арман", "Диана"]
        u = {"id": int(x_dev_user), "first_name": names[int(x_dev_user) % 6]}
    else:
        u = verify_init_data(x_init_data, os.getenv("BOT_TOKEN", ""))
    if not u:
        raise HTTPException(401, "Откройте приложение через Telegram")
    con.execute("INSERT INTO users(tg_id,name,avatar) VALUES(?,?,?) ON CONFLICT(tg_id) DO NOTHING", (u["id"], u["first_name"], u.get("photo_url")))
    con.commit()
    return dict(con.execute("SELECT * FROM users WHERE tg_id=?", (u["id"],)).fetchone())

DB = Depends(db, scope="function")
ME = Depends(me)

def notify(bg, con, user_ids, text):
    token = os.getenv("BOT_TOKEN")
    if not token:
        return
    for uid in user_ids:
        row = con.execute("SELECT tg_id FROM users WHERE id=?", (uid,)).fetchone()
        if row:
            bg.add_task(send, token, row["tg_id"], text)

def group_for(con, gid, user):
    g = con.execute("SELECT g.* FROM groups g JOIN members m ON m.group_id=g.id WHERE g.id=? AND m.user_id=?", (gid, user["id"])).fetchone()
    if not g:
        raise HTTPException(404, "Группа не найдена")
    return g

def owner_only(g, user):
    if g["owner_id"] != user["id"]:
        raise HTTPException(403, "Только организатор")

def wishlist(con, gid, uid):
    m = con.execute("SELECT stoplist,sizes FROM members WHERE group_id=? AND user_id=?", (gid, uid)).fetchone()
    items = con.execute("SELECT id,title,note,link FROM wishes WHERE group_id=? AND user_id=?", (gid, uid)).fetchall()
    return {"stoplist": m["stoplist"], "sizes": m["sizes"], "items": [dict(i) for i in items]}

class GroupIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    budget: int = Field(gt=0, le=10_000_000)
    draw_date: date
    gift_date: date

class WishIn(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    note: str = Field("", max_length=300)
    link: str = Field("", max_length=500, pattern=r"^(https?://\S+)?$")

class AboutIn(BaseModel):
    stoplist: str = Field("", max_length=300)
    sizes: str = Field("", max_length=100)

class PairIn(BaseModel):
    a: int
    b: int

class MsgIn(BaseModel):
    text: str = Field(min_length=1, max_length=1000)

_last_tick = 0.0

def lazy_tick():
    global _last_tick
    if time.monotonic() - _last_tick > 60:
        _last_tick = time.monotonic()
        tick()

@app.post("/api/tg")
def telegram_webhook(update: dict, x_telegram_bot_api_secret_token: str = Header("")):
    if not os.getenv("BOT_TOKEN") or not secrets.compare_digest(x_telegram_bot_api_secret_token.encode(), webhook_secret().encode()):
        raise HTTPException(403, "Нет доступа")
    handle(update)
    return {"ok": True}

@app.get("/api/cron")
def cron(authorization: str = Header("")):
    secret = os.getenv("CRON_SECRET", "")
    if not secret or not secrets.compare_digest(authorization.encode(), f"Bearer {secret}".encode()):
        raise HTTPException(403, "Нет доступа")
    tick()
    return {"ok": True}

@app.get("/api/me")
def get_me(bg: BackgroundTasks, u=ME, con=DB):
    bg.add_task(lazy_tick)  # подстраховка: на бесплатном Vercel cron запускается раз в день
    rows = con.execute("SELECT g.id,g.name,g.drawn FROM groups g JOIN members m ON m.group_id=g.id WHERE m.user_id=?", (u["id"],))
    return {"id": u["id"], "name": u["name"], "avatar": u["avatar"], "bot": os.getenv("BOT_USERNAME", ""), "groups": [dict(r) for r in rows]}

@app.delete("/api/me")
def delete_me(u=ME, con=DB):
    for p in con.execute("SELECT group_id,receiver FROM pairs WHERE giver=?", (u["id"],)).fetchall():
        gid = p["group_id"]
        incoming = con.execute("SELECT giver FROM pairs WHERE group_id=? AND receiver=?", (gid, u["id"])).fetchone()
        left = [r["user_id"] for r in con.execute("SELECT user_id FROM members WHERE group_id=? AND user_id!=?", (gid, u["id"]))]
        ex = [(r["a"], r["b"]) for r in con.execute("SELECT a,b FROM exclusions WHERE group_id=?", (gid,))]
        g, r = incoming["giver"], p["receiver"]
        con.execute("DELETE FROM pairs WHERE group_id=? AND (giver=? OR receiver=?)", (gid, u["id"], u["id"]))
        if g != r and frozenset((g, r)) not in {frozenset(e) for e in ex}:
            con.execute("INSERT INTO pairs(group_id,giver,receiver) VALUES(?,?,?)", (gid, g, r))
        else:  # цепочку не склеить: новая жеребьёвка для группы
            con.execute("DELETE FROM pairs WHERE group_id=?", (gid,))
            try:
                for a, b in draw(left, ex).items():
                    con.execute("INSERT INTO pairs(group_id,giver,receiver) VALUES(?,?,?)", (gid, a, b))
            except DrawImpossible:
                con.execute("UPDATE groups SET drawn=0 WHERE id=?", (gid,))
    # права организатора переходят другому участнику
    for g in con.execute("SELECT id FROM groups WHERE owner_id=?", (u["id"],)).fetchall():
        nxt = con.execute("SELECT user_id FROM members WHERE group_id=? AND user_id!=?", (g["id"], u["id"])).fetchone()
        if nxt:
            con.execute("UPDATE groups SET owner_id=? WHERE id=?", (nxt["user_id"], g["id"]))
        else:
            con.execute("DELETE FROM groups WHERE id=?", (g["id"],))
    con.execute("DELETE FROM users WHERE id=?", (u["id"],))
    return {"ok": True}

@app.post("/api/groups")
def create_group(body: GroupIn, u=ME, con=DB):
    if body.gift_date < body.draw_date:
        raise HTTPException(422, "Вручение не может быть раньше жеребьёвки")
    code = secrets.token_urlsafe(6)
    gid = con.execute("INSERT INTO groups(code,name,budget,draw_date,gift_date,owner_id) VALUES(?,?,?,?,?,?) RETURNING id",
                      (code, body.name, body.budget, str(body.draw_date), str(body.gift_date), u["id"])).fetchone()["id"]
    con.execute("INSERT INTO members(group_id,user_id) VALUES(?,?)", (gid, u["id"]))
    return {"id": gid, "code": code}

@app.post("/api/join/{code}")
def join(code: str, u=ME, con=DB):
    g = con.execute("SELECT * FROM groups WHERE code=?", (code,)).fetchone()
    if not g:
        raise HTTPException(404, "Неверный код приглашения")
    con.lock_group(g["id"])  # чтобы никто не вступил во время жеребьёвки
    g = con.execute("SELECT * FROM groups WHERE id=?", (g["id"],)).fetchone()
    member = con.execute("SELECT 1 FROM members WHERE group_id=? AND user_id=?", (g["id"], u["id"])).fetchone()
    if not member:
        if g["drawn"]:
            raise HTTPException(409, "Жеребьёвка уже прошла")
        con.execute("INSERT INTO members(group_id,user_id) VALUES(?,?)", (g["id"], u["id"]))
    return {"id": g["id"]}

@app.get("/api/groups/{gid}")
def get_group(gid: int, u=ME, con=DB):
    g = group_for(con, gid, u)
    members = con.execute("SELECT u.id,u.name,u.avatar FROM users u JOIN members m ON m.user_id=u.id WHERE m.group_id=? ORDER BY u.name", (gid,))
    s = con.execute("SELECT COUNT(*) total, COALESCE(SUM(bought),0) bought, COALESCE(SUM(received),0) received FROM pairs WHERE group_id=?", (gid,)).fetchone()
    mine = con.execute("SELECT p.*,u.name FROM pairs p JOIN users u ON u.id=p.receiver WHERE group_id=? AND giver=?", (gid, u["id"])).fetchone()
    incoming = con.execute("SELECT received FROM pairs WHERE group_id=? AND receiver=?", (gid, u["id"])).fetchone()
    out = {**dict(g), "is_owner": g["owner_id"] == u["id"], "members": [dict(m) for m in members], "progress": dict(s),
           "my_wishlist": wishlist(con, gid, u["id"]), "recipient": None, "received": bool(incoming and incoming["received"])}
    if mine:
        out["recipient"] = {"name": mine["name"], "bought": bool(mine["bought"]), "wishlist": wishlist(con, gid, mine["receiver"])}
    votes = [r["user_id"] for r in con.execute("SELECT user_id FROM votes WHERE group_id=?", (gid,))]
    out["reveal"] = {"open": bool(g["drawn"]) and str(today()) >= g["gift_date"], "votes": len(votes), "need": len(out["members"]) // 2 + 1,
                     "voted": u["id"] in votes, "pairs": None}
    if g["revealed"]:
        q = "SELECT a.name giver, b.name receiver FROM pairs p JOIN users a ON a.id=p.giver JOIN users b ON b.id=p.receiver WHERE p.group_id=? ORDER BY a.name"
        out["reveal"]["pairs"] = [dict(r) for r in con.execute(q, (gid,))]
    if out["is_owner"]:
        out["exclusions"] = [dict(r) for r in con.execute("SELECT a,b FROM exclusions WHERE group_id=?", (gid,))]
    return out

@app.post("/api/groups/{gid}/wishes")
def add_wish(gid: int, body: WishIn, u=ME, con=DB):
    group_for(con, gid, u)
    con.execute("INSERT INTO wishes(group_id,user_id,title,note,link) VALUES(?,?,?,?,?)", (gid, u["id"], body.title, body.note, body.link))
    return {"ok": True}

@app.delete("/api/wishes/{wid}")
def del_wish(wid: int, u=ME, con=DB):
    con.execute("DELETE FROM wishes WHERE id=? AND user_id=?", (wid, u["id"]))
    return {"ok": True}

@app.put("/api/groups/{gid}/about")
def about(gid: int, body: AboutIn, u=ME, con=DB):
    group_for(con, gid, u)
    con.execute("UPDATE members SET stoplist=?,sizes=? WHERE group_id=? AND user_id=?", (body.stoplist, body.sizes, gid, u["id"]))
    return {"ok": True}

@app.post("/api/groups/{gid}/exclusions")
def exclude(gid: int, body: PairIn, u=ME, con=DB):
    g = group_for(con, gid, u)
    owner_only(g, u)
    ids = {r["user_id"] for r in con.execute("SELECT user_id FROM members WHERE group_id=?", (gid,))}
    if body.a == body.b or not {body.a, body.b} <= ids or g["drawn"]:
        raise HTTPException(422, "Нельзя добавить такое исключение")
    con.execute("INSERT INTO exclusions VALUES(?,?,?) ON CONFLICT DO NOTHING", (gid, min(body.a, body.b), max(body.a, body.b)))
    return {"ok": True}

@app.post("/api/groups/{gid}/draw")
def run_draw(gid: int, bg: BackgroundTasks, u=ME, con=DB):
    owner_only(group_for(con, gid, u), u)
    try:
        ids = perform_draw(con, gid)
    except DrawImpossible as e:
        raise HTTPException(422, str(e))
    if ids is None:
        raise HTTPException(409, "Жеребьёвка уже проведена")
    notify(bg, con, ids, "🎄 Жеребьёвка прошла! Откройте приложение и узнайте, кому дарите подарок.")
    return {"ok": True}

def pair_for(con, gid, u, side):
    col = {"recipient": "giver", "santa": "receiver"}.get(side)
    if not col:
        raise HTTPException(404, "Нет такого чата")
    group_for(con, gid, u)
    p = con.execute(f"SELECT * FROM pairs WHERE group_id=? AND {col}=?", (gid, u["id"])).fetchone()
    if not p:
        raise HTTPException(409, "Жеребьёвка ещё не проведена")
    return p

@app.get("/api/groups/{gid}/chat/{side}")
def chat(gid: int, side: str, u=ME, con=DB):
    p = pair_for(con, gid, u, side)
    rows = con.execute("SELECT from_santa,text,at FROM messages WHERE pair_id=? ORDER BY id", (p["id"],))
    # наружу не уходят ни id пары, ни id собеседника
    return [{"mine": bool(r["from_santa"]) == (side == "recipient"), "text": r["text"], "at": r["at"]} for r in rows]

@app.post("/api/groups/{gid}/chat/{side}")
def post_msg(gid: int, side: str, body: MsgIn, bg: BackgroundTasks, u=ME, con=DB):
    p = pair_for(con, gid, u, side)
    santa = side == "recipient"
    con.execute("INSERT INTO messages(pair_id,from_santa,text) VALUES(?,?,?)", (p["id"], int(santa), body.text))
    notify(bg, con, [p["receiver"] if santa else p["giver"]], "✉️ Новое письмо от Тайного Санты" if santa else "✉️ Ваш получатель ответил Санте")
    return {"ok": True}

@app.post("/api/groups/{gid}/bought")
def bought(gid: int, u=ME, con=DB):
    p = pair_for(con, gid, u, "recipient")
    con.execute("UPDATE pairs SET bought=1 WHERE id=?", (p["id"],))
    return {"ok": True}

@app.post("/api/groups/{gid}/received")
def received(gid: int, u=ME, con=DB):
    p = pair_for(con, gid, u, "santa")
    con.execute("UPDATE pairs SET received=1 WHERE id=?", (p["id"],))
    return {"ok": True}

class ProfileIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    avatar: str | None = Field(None, max_length=60000, pattern=r"^data:image/jpeg;base64,[A-Za-z0-9+/=]+$")

@app.put("/api/me")
def edit_me(body: ProfileIn, u=ME, con=DB):
    con.execute("UPDATE users SET name=?, avatar=COALESCE(?,avatar) WHERE id=?", (body.name, body.avatar, u["id"]))
    return {"ok": True}

@app.delete("/api/groups/{gid}/exclusions/{a}/{b}")
def unexclude(gid: int, a: int, b: int, u=ME, con=DB):
    owner_only(group_for(con, gid, u), u)
    con.execute("DELETE FROM exclusions WHERE group_id=? AND a=? AND b=?", (gid, a, b))
    return {"ok": True}

@app.post("/api/groups/{gid}/reveal")
def vote_reveal(gid: int, bg: BackgroundTasks, u=ME, con=DB):
    g = group_for(con, gid, u)
    if not g["drawn"] or str(today()) < g["gift_date"]:
        raise HTTPException(409, "Раскрыть пары можно только в день вручения")
    con.execute("INSERT INTO votes VALUES(?,?) ON CONFLICT DO NOTHING", (gid, u["id"]))
    ids = [r["user_id"] for r in con.execute("SELECT user_id FROM members WHERE group_id=?", (gid,))]
    count = con.execute("SELECT COUNT(*) c FROM votes WHERE group_id=?", (gid,)).fetchone()["c"]
    if count > len(ids) // 2 and not g["revealed"]:
        con.execute("UPDATE groups SET revealed=1 WHERE id=?", (gid,))
        notify(bg, con, ids, "🎁 Секреты раскрыты! Посмотрите, кто кому дарил.")
    return {"ok": True}

app.mount("/", StaticFiles(directory=Path(__file__).parent.parent / "static", html=True))
