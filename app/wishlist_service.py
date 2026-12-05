"""Бизнес-логика вишлистов и все правила доступа к ним.

Контракт с жеребьёвкой: таблица pairs(group_id, giver, receiver), одна строка на дарителя,
группа после жеребьёвки в статусе DRAWN, GIFT_EXCHANGE или COMPLETED."""
from datetime import date
from fastapi import HTTPException
from .db import new_id, utcnow
from .groups import member_group
from .jobs import today

MAX_ITEMS = 20
DRAWN = ("DRAWN", "GIFT_EXCHANGE", "COMPLETED")

# ---------- доступ ----------
def assigned_recipient(con, group, giver_id):
    """Единственный способ узнать, чей чужой вишлист можно читать."""
    if group["status"] not in DRAWN:
        return None
    row = con.execute("SELECT p.receiver FROM pairs p JOIN group_members m ON m.group_id=p.group_id AND m.user_id=p.receiver "
                      "WHERE p.group_id=? AND p.giver=?", (group["id"], giver_id)).fetchone()
    return row and row["receiver"]

def can_view(con, group, viewer_id, owner_id) -> bool:
    return viewer_id == owner_id or assigned_recipient(con, group, viewer_id) == owner_id

def editable(group) -> bool:
    return group["status"] not in ("CANCELLED", "COMPLETED") and today() < date.fromisoformat(group["exchange_date"])

def for_writing(con, gid, user):
    con.lock_group(gid)  # лимит и дубли проверяются без гонок
    group = member_group(con, gid, user)
    if not editable(group):
        reason = {"CANCELLED": "Группа отменена", "COMPLETED": "Группа завершена"}.get(group["status"], "Наступил день вручения")
        raise HTTPException(409, reason + ": список желаний доступен только для чтения")
    return group

# ---------- данные ----------
def ensure(con, gid, uid):
    now = utcnow()
    con.execute("INSERT INTO wishlists(id,group_id,user_id,created_at,updated_at) VALUES(?,?,?,?,?) ON CONFLICT(group_id,user_id) DO NOTHING",
                (new_id(), gid, uid, now, now))
    return con.execute("SELECT * FROM wishlists WHERE group_id=? AND user_id=?", (gid, uid)).fetchone()

def item_view(r):
    return {"id": r["id"], "title": r["title"], "comment": r["comment"], "url": r["url"],
            "extra_links": [x for x in r["extra_links"].split("\n") if x], "has_photo": bool(r["has_photo"]), "position": r["position"]}

ITEM = "id,title,comment,url,extra_links,position,CASE WHEN photo IS NULL THEN 0 ELSE 1 END has_photo"

def items(con, wishlist_id):
    return [item_view(r) for r in con.execute(f"SELECT {ITEM} FROM wishlist_items WHERE wishlist_id=? ORDER BY position,created_at", (wishlist_id,)).fetchall()]

def content(con, gid, uid):
    w = con.execute("SELECT * FROM wishlists WHERE group_id=? AND user_id=?", (gid, uid)).fetchone()
    return {"address": w["address"] if w else "", "dont_gift": w["dont_gift"] if w else "", "sizes": w["sizes"] if w else "", "items": items(con, w["id"]) if w else []}

def own_item(con, gid, uid, item_id):
    row = con.execute("SELECT i.* FROM wishlist_items i JOIN wishlists w ON w.id=i.wishlist_id WHERE i.id=? AND w.group_id=? AND w.user_id=?",
                      (item_id, gid, uid)).fetchone()
    if not row:
        raise HTTPException(404, "Желание не найдено")
    return row

def get_item(con, item_id):
    return item_view(con.execute(f"SELECT {ITEM} FROM wishlist_items WHERE id=?", (item_id,)).fetchone())

def reject_duplicate(con, wishlist_id, title, url, skip=""):
    rows = con.execute("SELECT id,title,url FROM wishlist_items WHERE wishlist_id=?", (wishlist_id,)).fetchall()
    if any(r["id"] != skip and r["title"].casefold() == title.casefold() and r["url"] == url for r in rows):
        raise HTTPException(409, "Такое желание уже есть в списке")
    return len(rows)

def add_item(con, gid, uid, data: dict):
    w = ensure(con, gid, uid)
    if reject_duplicate(con, w["id"], data["title"], data["url"]) >= MAX_ITEMS:
        raise HTTPException(409, f"В списке может быть не больше {MAX_ITEMS} желаний")
    position = con.execute("SELECT COALESCE(MAX(position),-1)+1 p FROM wishlist_items WHERE wishlist_id=?", (w["id"],)).fetchone()["p"]
    iid, now = new_id(), utcnow()
    con.execute("INSERT INTO wishlist_items(id,wishlist_id,title,comment,url,extra_links,photo,position,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (iid, w["id"], data["title"], data["comment"], data["url"], "\n".join(data["extra_links"]), data["photo"], position, now, now))
    return get_item(con, iid)

def edit_item(con, gid, uid, item_id, changes: dict):
    row = own_item(con, gid, uid, item_id)
    if "extra_links" in changes:
        changes["extra_links"] = "\n".join(changes["extra_links"] or [])
    for key in ("comment", "url"):
        if key in changes:
            changes[key] = changes[key] or ""
    if "title" in changes and changes["title"] is None:
        raise HTTPException(422, "Введите название")
    reject_duplicate(con, row["wishlist_id"], changes.get("title", row["title"]), changes.get("url", row["url"]), item_id)
    if changes:
        columns = ",".join(f"{k}=?" for k in changes)  # имена полей только из модели
        con.execute(f"UPDATE wishlist_items SET {columns}, updated_at=? WHERE id=?", (*changes.values(), utcnow(), item_id))
    return get_item(con, item_id)

def reorder(con, gid, uid, ids):
    w = ensure(con, gid, uid)
    have = [i["id"] for i in items(con, w["id"])]
    if sorted(have) != sorted(ids):
        raise HTTPException(409, "Список изменился: обновите страницу")
    for position, item_id in enumerate(ids):
        con.execute("UPDATE wishlist_items SET position=? WHERE id=? AND wishlist_id=?", (position, item_id, w["id"]))
