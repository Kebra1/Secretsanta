"""Детали группы, вишлисты, жеребьёвка, анонимный чат, статусы и раскрытие пар."""
from typing import Annotated
from uuid import UUID
from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel, ConfigDict, Field
from .deps import DB, ME, notify
from .draw import DrawImpossible
from .groups import member_group, require_owner, require_open, summary
from .jobs import perform_draw, today

router = APIRouter(prefix="/api")
AVATAR = "COALESCE(u.custom_avatar,u.photo_url) avatar"

def wishlist(con, gid, uid):
    m = con.execute("SELECT stoplist,sizes FROM group_members WHERE group_id=? AND user_id=?", (gid, uid)).fetchone()
    rows = con.execute("SELECT id,title,note,link,more_links,CASE WHEN photo IS NULL THEN 0 ELSE 1 END has_photo "
                       "FROM wishes WHERE group_id=? AND user_id=? ORDER BY id", (gid, uid)).fetchall()
    items = [{"id": r["id"], "title": r["title"], "note": r["note"], "has_photo": bool(r["has_photo"]),
              "links": [x for x in [r["link"], *(r["more_links"] or "").split("\n")] if x]} for r in rows]
    return {"stoplist": m["stoplist"], "sizes": m["sizes"], "items": items}

@router.get("/groups/{gid}")
def details(gid: UUID, u=ME, con=DB):
    gid = str(gid)
    g = member_group(con, gid, u)
    members = [dict(m) for m in con.execute(f"SELECT u.id, u.display_name name, {AVATAR}, m.role FROM users u JOIN group_members m ON m.user_id=u.id "
                                            "WHERE m.group_id=? ORDER BY m.role DESC, u.display_name", (gid,)).fetchall()]
    s = con.execute("SELECT COUNT(*) total, COALESCE(SUM(bought),0) bought, COALESCE(SUM(received),0) received FROM pairs WHERE group_id=?", (gid,)).fetchone()
    mine = con.execute("SELECT p.receiver,p.bought,u.display_name name FROM pairs p JOIN users u ON u.id=p.receiver WHERE group_id=? AND giver=?", (gid, u["id"])).fetchone()
    incoming = con.execute("SELECT received FROM pairs WHERE group_id=? AND receiver=?", (gid, u["id"])).fetchone()
    votes = [r["user_id"] for r in con.execute("SELECT user_id FROM votes WHERE group_id=?", (gid,)).fetchall()]
    out = {**summary(g, len(members)), "role": g["role"], "is_owner": g["owner_id"] == u["id"], "draw_error": g["draw_error"],
           "members": members, "progress": {k: int(s[k]) for k in ("total", "bought", "received")},
           "my_wishlist": wishlist(con, gid, u["id"]), "recipient": None, "received": bool(incoming and incoming["received"]),
           "reveal": {"open": g["status"] != "OPEN" and g["status"] != "CANCELLED" and str(today()) >= g["exchange_date"],
                      "votes": len(votes), "need": len(members) // 2 + 1, "voted": u["id"] in votes, "pairs": None}}
    if mine:
        out["recipient"] = {"name": mine["name"], "bought": bool(mine["bought"]), "wishlist": wishlist(con, gid, mine["receiver"])}
    if g["revealed"]:
        rows = con.execute("SELECT a.display_name giver, b.display_name receiver FROM pairs p JOIN users a ON a.id=p.giver "
                           "JOIN users b ON b.id=p.receiver WHERE p.group_id=? ORDER BY a.display_name", (gid,)).fetchall()
        out["reveal"]["pairs"] = [dict(r) for r in rows]
    if out["is_owner"]:
        out["exclusions"] = [dict(r) for r in con.execute("SELECT a,b FROM exclusions WHERE group_id=?", (gid,)).fetchall()]
    return out

def active(con, gid, u):
    g = member_group(con, gid, u)
    if g["status"] == "CANCELLED":
        raise HTTPException(409, "Группа отменена")
    return g

Link = Annotated[str, Field(max_length=500, pattern=r"^https?://\S+$")]

class WishIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=100, pattern=r"\S")
    note: str = Field("", max_length=300)
    links: list[Link] = Field(default_factory=list, max_length=3)
    photo: str | None = Field(None, max_length=160_000, pattern=r"^data:image/jpeg;base64,[A-Za-z0-9+/=]+$")

class AboutIn(BaseModel):
    stoplist: str = Field("", max_length=300)
    sizes: str = Field("", max_length=100)

class PairIn(BaseModel):
    a: UUID
    b: UUID

class MsgIn(BaseModel):
    text: str = Field(min_length=1, max_length=1000, pattern=r"\S")

@router.post("/groups/{gid}/wishes")
def add_wish(gid: UUID, body: WishIn, u=ME, con=DB):
    active(con, str(gid), u)
    if con.execute("SELECT COUNT(*) c FROM wishes WHERE group_id=? AND user_id=?", (str(gid), u["id"])).fetchone()["c"] >= 20:
        raise HTTPException(409, "В письме может быть не больше 20 желаний")
    links = body.links or [""]
    con.execute("INSERT INTO wishes(group_id,user_id,title,note,link,more_links,photo) VALUES(?,?,?,?,?,?,?)",
                (str(gid), u["id"], body.title.strip(), body.note, links[0], "\n".join(links[1:]), body.photo))
    return {"ok": True}

@router.get("/wishes/{wid}/photo")
def photo(wid: int, u=ME, con=DB):
    # фото видят только автор желания и его Тайный Санта
    row = con.execute("SELECT w.photo FROM wishes w WHERE w.id=? AND (w.user_id=? OR EXISTS("
                      "SELECT 1 FROM pairs p WHERE p.group_id=w.group_id AND p.receiver=w.user_id AND p.giver=?))",
                      (wid, u["id"], u["id"])).fetchone()
    if not row or not row["photo"]:
        raise HTTPException(404, "Фото не найдено")
    return {"photo": row["photo"]}

@router.delete("/wishes/{wid}")
def del_wish(wid: int, u=ME, con=DB):
    con.execute("DELETE FROM wishes WHERE id=? AND user_id=?", (wid, u["id"]))
    return {"ok": True}

@router.put("/groups/{gid}/about")
def about(gid: UUID, body: AboutIn, u=ME, con=DB):
    active(con, str(gid), u)
    con.execute("UPDATE group_members SET stoplist=?,sizes=? WHERE group_id=? AND user_id=?", (body.stoplist, body.sizes, str(gid), u["id"]))
    return {"ok": True}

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

@router.post("/groups/{gid}/draw")
def run_draw(gid: UUID, bg: BackgroundTasks, u=ME, con=DB):
    require_owner(member_group(con, str(gid), u), u)
    try:
        ids = perform_draw(con, str(gid))
    except DrawImpossible as e:
        raise HTTPException(422, str(e))
    if ids is None:
        raise HTTPException(409, "Жеребьёвка уже проведена или группа отменена")
    notify(bg, con, ids, "🎄 Жеребьёвка прошла! Откройте приложение и узнайте, кому дарите подарок.")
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

@router.get("/groups/{gid}/chat/{side}")
def chat(gid: UUID, side: str, u=ME, con=DB):
    p = pair_for(con, str(gid), u, side)
    rows = con.execute("SELECT from_santa,text,at FROM messages WHERE pair_id=? ORDER BY id", (p["id"],)).fetchall()
    # наружу не уходят ни id пары, ни id собеседника
    return [{"mine": bool(r["from_santa"]) == (side == "recipient"), "text": r["text"], "at": r["at"]} for r in rows]

@router.post("/groups/{gid}/chat/{side}")
def post_msg(gid: UUID, side: str, body: MsgIn, bg: BackgroundTasks, u=ME, con=DB):
    p = pair_for(con, str(gid), u, side)
    santa = side == "recipient"
    con.execute("INSERT INTO messages(pair_id,from_santa,text) VALUES(?,?,?)", (p["id"], int(santa), body.text))
    notify(bg, con, [p["receiver"] if santa else p["giver"]], "✉️ Новое письмо от Тайного Санты" if santa else "✉️ Ваш получатель ответил Санте")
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
