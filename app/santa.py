"""Детали группы, жеребьёвка, анонимный чат, статусы и раскрытие пар."""
from uuid import UUID
from fastapi import APIRouter, HTTPException, BackgroundTasks
from .chats import last_read, mark_read, read_group, unread, write_group
from pydantic import BaseModel, ConfigDict, Field
from .deps import DB, ME, notify, rate_limit
from .draw import DrawImpossible
from .groups import deletable, member_group, require_owner, require_open, summary
from .jobs import perform_draw, today

router = APIRouter(prefix="/api")
AVATAR = "COALESCE(u.custom_avatar,u.photo_url) avatar"

@router.get("/groups/{gid}")
def details(gid: UUID, u=ME, con=DB):
    gid = str(gid)
    g = member_group(con, gid, u)
    members = [dict(m) for m in con.execute(f"SELECT u.id, u.display_name name, {AVATAR}, m.role FROM users u JOIN group_members m ON m.user_id=u.id "
                                            "WHERE m.group_id=? ORDER BY m.role DESC, u.display_name", (gid,)).fetchall()]
    s = con.execute("SELECT COUNT(*) total, COALESCE(SUM(bought),0) bought, COALESCE(SUM(received),0) received FROM pairs WHERE group_id=?", (gid,)).fetchone()
    mine = con.execute("SELECT p.bought,u.display_name name FROM pairs p JOIN users u ON u.id=p.receiver WHERE group_id=? AND giver=?", (gid, u["id"])).fetchone()
    incoming = con.execute("SELECT received FROM pairs WHERE group_id=? AND receiver=?", (gid, u["id"])).fetchone()
    votes = [r["user_id"] for r in con.execute("SELECT user_id FROM votes WHERE group_id=?", (gid,)).fetchall()]
    out = {**summary(g, len(members)), "role": g["role"], "is_owner": g["owner_id"] == u["id"], "draw_error": g["draw_error"],
           "can_delete": g["owner_id"] == u["id"] and deletable(g),
           "members": members, "unread": unread(con, gid, u["id"]), "progress": {k: int(s[k]) for k in ("total", "bought", "received")},
           "recipient": None, "received": bool(incoming and incoming["received"]),
           "reveal": {"open": g["status"] != "OPEN" and g["status"] != "CANCELLED" and str(today()) >= g["exchange_date"],
                      "votes": len(votes), "need": len(members) // 2 + 1, "voted": u["id"] in votes, "pairs": None}}
    if mine:
        out["recipient"] = {"name": mine["name"], "bought": bool(mine["bought"])}
    if g["revealed"]:
        rows = con.execute("SELECT a.display_name giver, b.display_name receiver FROM pairs p JOIN users a ON a.id=p.giver "
                           "JOIN users b ON b.id=p.receiver WHERE p.group_id=? ORDER BY a.display_name", (gid,)).fetchall()
        out["reveal"]["pairs"] = [dict(r) for r in rows]
    out["my_exclusions"] = [r["other_id"] for r in con.execute("SELECT other_id FROM personal_exclusions WHERE group_id=? AND user_id=?", (gid, u["id"])).fetchall()]
    if out["is_owner"]:
        out["exclusions"] = [dict(r) for r in con.execute("SELECT a,b FROM exclusions WHERE group_id=?", (gid,)).fetchall()]
    return out

def active(con, gid, u):
    g = member_group(con, gid, u)
    if g["status"] == "CANCELLED":
        raise HTTPException(409, "Группа отменена")
    return g

class PairIn(BaseModel):
    a: UUID
    b: UUID

class MsgIn(BaseModel):
    text: str = Field(min_length=1, max_length=1000, pattern=r"\S")

def editable_exclusions(con, gid, u):
    con.lock_group(gid)
    g = member_group(con, gid, u)
    require_owner(g, u)
    require_open(g)

@router.post("/groups/{gid}/exclusions")
def exclude(gid: UUID, body: PairIn, u=ME, con=DB):
    gid, a, b = str(gid), str(body.a), str(body.b)
    editable_exclusions(con, gid, u)
    ids = {r["user_id"] for r in con.execute("SELECT user_id FROM group_members WHERE group_id=?", (gid,)).fetchall()}
    if a == b or not {a, b} <= ids:
        raise HTTPException(422, "Выберите двух разных участников")
    con.execute("INSERT INTO exclusions(group_id,a,b) VALUES(?,?,?) ON CONFLICT DO NOTHING", (gid, min(a, b), max(a, b)))
    return {"ok": True}

@router.delete("/groups/{gid}/exclusions/{a}/{b}")
def unexclude(gid: UUID, a: UUID, b: UUID, u=ME, con=DB):
    editable_exclusions(con, str(gid), u)
    con.execute("DELETE FROM exclusions WHERE group_id=? AND a=? AND b=?", (str(gid), str(a), str(b)))
    return {"ok": True}

@router.post("/groups/{gid}/draw", dependencies=[rate_limit("draw", 10)])
def run_draw(gid: UUID, bg: BackgroundTasks, u=ME, con=DB):
    require_owner(member_group(con, str(gid), u), u)
    try:
        ids = perform_draw(con, str(gid), u["id"])
    except DrawImpossible as e:
        raise HTTPException(422, str(e))
    if ids is None:
        raise HTTPException(409, "Жеребьёвка уже проведена или группа отменена")
    name = member_group(con, str(gid), u)["name"]
    notify(bg, con, ids, f"🎄 «{name}»: жеребьёвка прошла! Откройте приложение и узнайте, кому дарите подарок.")
    return {"ok": True}

MAX_PERSONAL = 2  # чтобы жеребьёвка оставалась возможной

class PersonalIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: UUID

def own_exclusions(con, gid, u):
    con.lock_group(gid)
    require_open(member_group(con, gid, u))

@router.post("/groups/{gid}/my-exclusions")
def add_personal(gid: UUID, body: PersonalIn, u=ME, con=DB):
    gid, other = str(gid), str(body.user_id)
    own_exclusions(con, gid, u)
    if other == u["id"] or not con.execute("SELECT 1 FROM group_members WHERE group_id=? AND user_id=?", (gid, other)).fetchone():
        raise HTTPException(422, "Выберите другого участника группы")
    mine = {r["other_id"] for r in con.execute("SELECT other_id FROM personal_exclusions WHERE group_id=? AND user_id=?", (gid, u["id"])).fetchall()}
    if other not in mine and len(mine) >= MAX_PERSONAL:
        raise HTTPException(409, f"Можно выбрать не больше {MAX_PERSONAL} участников")
    con.execute("INSERT INTO personal_exclusions(group_id,user_id,other_id) VALUES(?,?,?) ON CONFLICT DO NOTHING", (gid, u["id"], other))
    return {"ok": True}

@router.delete("/groups/{gid}/my-exclusions/{other}")
def remove_personal(gid: UUID, other: UUID, u=ME, con=DB):
    own_exclusions(con, str(gid), u)
    con.execute("DELETE FROM personal_exclusions WHERE group_id=? AND user_id=? AND other_id=?", (str(gid), u["id"], str(other)))
    return {"ok": True}

def pair_for(con, gid, u, side):
    col = {"recipient": "giver", "santa": "receiver"}.get(side)
    if not col:
        raise HTTPException(404, "Нет такого чата")
    active(con, gid, u)
    p = con.execute(f"SELECT * FROM pairs WHERE group_id=? AND {col}=?", (gid, u["id"])).fetchone()
    if not p:
        raise HTTPException(409, "Жеребьёвка ещё не проведена")
    return p

# общий чат объявлен раньше, чем /chat/{side}, иначе «group» принялось бы за сторону пары
@router.get("/groups/{gid}/chat/group")
def group_chat(gid: UUID, seen: bool = False, u=ME, con=DB):
    return read_group(con, str(gid), u, seen)

@router.post("/groups/{gid}/chat/group", dependencies=[rate_limit("group-chat", 30)])
def post_group(gid: UUID, body: MsgIn, bg: BackgroundTasks, u=ME, con=DB):
    write_group(con, bg, str(gid), u, body.text)
    return {"ok": True}

@router.get("/groups/{gid}/chat/{side}")
def chat(gid: UUID, side: str, seen: bool = False, u=ME, con=DB):
    p = pair_for(con, str(gid), u, side)
    rows = con.execute("SELECT id,from_santa,text,at FROM messages WHERE pair_id=? ORDER BY id", (p["id"],)).fetchall()
    incoming = [r["id"] for r in rows if bool(r["from_santa"]) == (side == "santa")]
    if seen and incoming:
        mark_read(con, str(gid), u["id"], side, incoming[-1])
    # наружу не уходят ни id пары, ни id собеседника
    # докуда прочитал собеседник; сам он наружу не называется
    other, theirs = (p["giver"], "recipient") if side == "santa" else (p["receiver"], "santa")
    seen_by_them = last_read(con, str(gid), other, theirs)
    out = []
    for r in rows:
        mine = bool(r["from_santa"]) == (side == "recipient")
        out.append({"mine": mine, "text": r["text"], "at": r["at"], **({"read": r["id"] <= seen_by_them} if mine else {})})
    return out

@router.post("/groups/{gid}/chat/{side}")
def post_msg(gid: UUID, side: str, body: MsgIn, bg: BackgroundTasks, u=ME, con=DB):
    p = pair_for(con, str(gid), u, side)
    santa = side == "recipient"
    con.execute("INSERT INTO messages(pair_id,from_santa,text) VALUES(?,?,?)", (p["id"], int(santa), body.text))
    name = con.execute("SELECT name FROM groups WHERE id=?", (str(gid),)).fetchone()["name"]
    notify(bg, con, [p["receiver"] if santa else p["giver"]], f"✉️ «{name}»: новое письмо от Qūpia Santa" if santa else f"✉️ «{name}»: ваш получатель ответил Санте")
    return {"ok": True}

@router.post("/groups/{gid}/bought")
def bought(gid: UUID, u=ME, con=DB):
    p = pair_for(con, str(gid), u, "recipient")
    con.execute("UPDATE pairs SET bought=1 WHERE id=?", (p["id"],))
    return {"ok": True}

@router.post("/groups/{gid}/received")
def received(gid: UUID, u=ME, con=DB):
    p = pair_for(con, str(gid), u, "santa")
    con.execute("UPDATE pairs SET received=1 WHERE id=?", (p["id"],))
    return {"ok": True}

@router.post("/groups/{gid}/reveal")
def vote_reveal(gid: UUID, bg: BackgroundTasks, u=ME, con=DB):
    gid = str(gid)
    con.lock_group(gid)
    g = active(con, gid, u)
    if g["status"] == "OPEN" or str(today()) < g["exchange_date"]:
        raise HTTPException(409, "Раскрыть пары можно только в день вручения")
    con.execute("INSERT INTO votes(group_id,user_id) VALUES(?,?) ON CONFLICT DO NOTHING", (gid, u["id"]))
    ids = [r["user_id"] for r in con.execute("SELECT user_id FROM group_members WHERE group_id=?", (gid,)).fetchall()]
    count = con.execute("SELECT COUNT(*) c FROM votes WHERE group_id=?", (gid,)).fetchone()["c"]
    if count > len(ids) // 2 and not g["revealed"]:
        con.execute("UPDATE groups SET revealed=1, status='COMPLETED' WHERE id=?", (gid,))
        notify(bg, con, ids, "🎁 Секреты раскрыты! Посмотрите, кто кому дарил.")
    return {"ok": True}
