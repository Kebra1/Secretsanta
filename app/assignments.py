"""Единственный адрес назначения: только своё и только после жеребьёвки."""
from uuid import UUID
from fastapi import APIRouter, HTTPException, Query
from .deps import DB, ME, rate_limit
from .groups import member_group
from .wishlist_service import assigned_recipient, content

router = APIRouter(prefix="/api/v1")

@router.get("/assignments/me", dependencies=[rate_limit("assignment", 60)])
def my_assignment(group_id: UUID = Query(alias="groupId"), u=ME, con=DB):
    group = member_group(con, str(group_id), u)
    target = assigned_recipient(con, group, u["id"])
    if not target:
        raise HTTPException(404, "Назначение недоступно")
    r = con.execute("SELECT display_name, COALESCE(custom_avatar,photo_url) avatar FROM users WHERE id=?", (target,)).fetchone()
    return {"group_id": group["id"], "recipient": {"display_name": r["display_name"], "avatar": r["avatar"]},
            "wishlist": content(con, group["id"], target)}
