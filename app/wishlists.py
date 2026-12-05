"""API вишлистов: только разбор запроса, правила лежат в wishlist_service."""
from typing import Annotated
from urllib.parse import urlsplit
from uuid import UUID
from fastapi import APIRouter, HTTPException
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints
from . import wishlist_service as service
from .db import utcnow
from .deps import DB, ME
from .groups import member_group

router = APIRouter(prefix="/api/groups/{gid}/wishlist")

def web_url(value: str) -> str:
    if value:
        parts = urlsplit(value)
        if parts.scheme not in ("http", "https") or not parts.hostname or any(c.isspace() or ord(c) < 32 for c in value):
            raise ValueError("only http and https")
    return value

def text(limit, minimum=0):
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=minimum, max_length=limit)]

Title = text(150, 1)
Comment = text(500)
Url = Annotated[text(2000), AfterValidator(web_url)]
Extra = Annotated[list[Annotated[text(2000, 1), AfterValidator(web_url)]], Field(max_length=2)]
Photo = Annotated[str, Field(max_length=160_000, pattern=r"^data:image/jpeg;base64,[A-Za-z0-9+/=]+$")]

class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")

class ItemIn(Strict):
    title: Title
    comment: Comment = ""
    url: Url = ""
    extra_links: Extra = []
    photo: Photo | None = None

class ItemPatch(Strict):
    title: Title | None = None
    comment: Comment | None = None
    url: Url | None = None
    extra_links: Extra | None = None
    photo: Photo | None = None

class ListPatch(Strict):
    dont_gift: text(1000) | None = None
    sizes: text(100) | None = None

class AddressIn(Strict):
    address: text(300)

class OrderIn(Strict):
    ids: list[UUID] = Field(max_length=service.MAX_ITEMS)

def mine_view(con, group, uid):
    return {"group_id": group["id"], "group_name": group["name"], "editable": service.editable(group), **service.content(con, group["id"], uid)}

@router.get("/me")
def mine(gid: UUID, u=ME, con=DB):
    group = member_group(con, str(gid), u)
    service.ensure(con, group["id"], u["id"])
    return mine_view(con, group, u["id"])

@router.patch("/me")
def update(gid: UUID, body: ListPatch, u=ME, con=DB):
    group = service.for_writing(con, str(gid), u)
    w = service.ensure(con, group["id"], u["id"])
    changes = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    if changes:
        columns = ",".join(f"{k}=?" for k in changes)
        con.execute(f"UPDATE wishlists SET {columns}, updated_at=? WHERE id=?", (*changes.values(), utcnow(), w["id"]))
    return mine_view(con, group, u["id"])

# адрес можно изменить или стереть в любой момент, даже когда письмо уже только для чтения
@router.put("/me/address")
def address(gid: UUID, body: AddressIn, u=ME, con=DB):
    group = member_group(con, str(gid), u)
    w = service.ensure(con, group["id"], u["id"])
    con.execute("UPDATE wishlists SET address=?, updated_at=? WHERE id=?", (body.address, utcnow(), w["id"]))
    return {"address": body.address}

@router.post("/me/items", status_code=201)
def add(gid: UUID, body: ItemIn, u=ME, con=DB):
    group = service.for_writing(con, str(gid), u)
    return service.add_item(con, group["id"], u["id"], body.model_dump())

@router.put("/me/order")
def order(gid: UUID, body: OrderIn, u=ME, con=DB):
    group = service.for_writing(con, str(gid), u)
    service.reorder(con, group["id"], u["id"], [str(i) for i in body.ids])
    return {"ok": True}

@router.patch("/me/items/{item_id}")
def edit(gid: UUID, item_id: UUID, body: ItemPatch, u=ME, con=DB):
    group = service.for_writing(con, str(gid), u)
    return service.edit_item(con, group["id"], u["id"], str(item_id), body.model_dump(exclude_unset=True))

@router.delete("/me/items/{item_id}")
def delete(gid: UUID, item_id: UUID, u=ME, con=DB):
    group = service.for_writing(con, str(gid), u)
    service.own_item(con, group["id"], u["id"], str(item_id))
    con.execute("DELETE FROM wishlist_items WHERE id=?", (str(item_id),))
    return {"ok": True}

@router.get("/recipient")
def recipient(gid: UUID, u=ME, con=DB):
    group = member_group(con, str(gid), u)
    if group["status"] not in service.DRAWN:
        raise HTTPException(409, "Вишлист получателя откроется после жеребьёвки")
    target = service.assigned_recipient(con, group, u["id"])  # никаких id от клиента
    if not target:
        raise HTTPException(404, "У вас пока нет получателя")
    name = con.execute("SELECT display_name FROM users WHERE id=?", (target,)).fetchone()["display_name"]
    return {"recipient_name": name, "group_name": group["name"], **service.content(con, group["id"], target)}

@router.get("/items/{item_id}/photo")
def photo(gid: UUID, item_id: UUID, u=ME, con=DB):
    group = member_group(con, str(gid), u)
    row = con.execute("SELECT i.photo, w.user_id FROM wishlist_items i JOIN wishlists w ON w.id=i.wishlist_id WHERE i.id=? AND w.group_id=?",
                      (str(item_id), group["id"])).fetchone()
    if not row or not row["photo"] or not service.can_view(con, group, u["id"], row["user_id"]):
        raise HTTPException(404, "Фото не найдено")
    return {"photo": row["photo"]}
