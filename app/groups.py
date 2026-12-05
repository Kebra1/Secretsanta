"""Группы: список, создание, детали, изменение, отмена, участники."""
from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, HTTPException, BackgroundTasks, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from .audit import record, rebalance
from .db import new_id, utcnow
from .deps import DB, ME, notify
from .invitations import create_invitation, invite_url, revoke_own
from .jobs import today

router = APIRouter(prefix="/api/groups")
Money = Decimal
Currency = Literal["KZT", "USD", "EUR"]

def money(value) -> str:
    text = f"{Decimal(str(value)):.2f}"
    return text[:-3] if text.endswith(".00") else text

class GroupFields(BaseModel):
    model_config = ConfigDict(extra="forbid")
    @field_validator("name", check_fields=False)
    @classmethod
    def tidy(cls, v):
        if v is not None:
            v = " ".join(v.split())
            if not v:
                raise ValueError("empty name")
        return v

class GroupIn(GroupFields):
    name: str = Field(max_length=100)
    budget_min: Money = Field(gt=0, max_digits=12, decimal_places=2)
    budget_max: Money = Field(gt=0, max_digits=12, decimal_places=2)
    currency: Currency
    draw_date: date
    exchange_date: date

class GroupPatch(GroupFields):
    name: str | None = Field(None, max_length=100)
    budget_min: Money | None = Field(None, gt=0, max_digits=12, decimal_places=2)
    budget_max: Money | None = Field(None, gt=0, max_digits=12, decimal_places=2)
    currency: Currency | None = None
    draw_date: date | None = None
    exchange_date: date | None = None

def check_rules(budget_min, budget_max, draw_date: date, exchange_date: date, draw_changed=True):
    if Decimal(str(budget_max)) < Decimal(str(budget_min)):
        raise HTTPException(422, "Максимальный бюджет меньше минимального")
    if draw_changed and draw_date < today():
        raise HTTPException(422, "Дата жеребьёвки уже прошла")
    if exchange_date < draw_date:
        raise HTTPException(422, "Вручение не может быть раньше жеребьёвки")

def member_group(con, gid, u):
    g = con.execute("SELECT g.*, m.role, m.archived_at FROM groups g JOIN group_members m ON m.group_id=g.id WHERE g.id=? AND m.user_id=?",
                    (gid, u["id"])).fetchone()
    if not g:
        raise HTTPException(404, "Группа не найдена")
    return g

def require_owner(g, u):
    if g["owner_id"] != u["id"]:
        raise HTTPException(403, "Это может только организатор")

def summary(g, count):
    keys = g.keys()
    return {"id": g["id"], "name": g["name"], "status": g["status"], "budget_min": money(g["budget_min"]),
            "budget_max": money(g["budget_max"]), "currency": g["currency"], "draw_date": g["draw_date"],
            "exchange_date": g["exchange_date"], "participants": count,
            "archived": bool(g["archived_at"]) if "archived_at" in keys else False}

@router.get("")
def list_groups(u=ME, con=DB):
    rows = con.execute("SELECT g.*, m.archived_at, (SELECT COUNT(*) FROM group_members x WHERE x.group_id=g.id) participants FROM groups g "
                       "JOIN group_members m ON m.group_id=g.id WHERE m.user_id=? ORDER BY g.created_at DESC", (u["id"],)).fetchall()
    return [summary(g, g["participants"]) for g in rows]

def awake(con, gid, user_ids):
    """Кто не убрал группу в архив: архив работает как «без звука» для сообщений чатов."""
    if not user_ids:
        return []
    marks = ",".join("?" * len(user_ids))
    quiet = {r["user_id"] for r in con.execute(f"SELECT user_id FROM group_members WHERE group_id=? AND archived_at IS NOT NULL AND user_id IN ({marks})",
                                               (gid, *user_ids)).fetchall()}
    return [i for i in user_ids if i not in quiet]

class ArchiveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    archived: bool

@router.post("/{gid}/archive")
def archive(gid: UUID, body: ArchiveIn, u=ME, con=DB):
    """Архив личный: группа убирается из списка только у того, кто нажал. Остальные участники ничего не замечают."""
    gid = str(gid)
    member_group(con, gid, u)
    con.execute("UPDATE group_members SET archived_at=? WHERE group_id=? AND user_id=?",
                (utcnow() if body.archived else None, gid, u["id"]))
    return {"ok": True, "archived": body.archived}

@router.post("", status_code=201)
def create(body: GroupIn, request: Request, u=ME, con=DB):
    check_rules(body.budget_min, body.budget_max, body.draw_date, body.exchange_date)
    gid, now = new_id(), utcnow()
    # одна транзакция: группа, организатор и первое приглашение
    con.execute("INSERT INTO groups(id,name,owner_id,budget_min,budget_max,currency,draw_date,exchange_date,status,created_at,updated_at) "
                "VALUES(?,?,?,?,?,?,?,?,'OPEN',?,?)", (gid, body.name, u["id"], str(body.budget_min), str(body.budget_max), body.currency,
                                                     str(body.draw_date), str(body.exchange_date), now, now))
    con.execute("INSERT INTO group_members(id,group_id,user_id,role,joined_at) VALUES(?,?,?,'OWNER',?)", (new_id(), gid, u["id"], now))
    record(con, "group_created", gid, u["id"])
    token = create_invitation(con, gid, u["id"])
    return {"id": gid, "status": "OPEN", "invite_url": invite_url(request, token)}

@router.patch("/{gid}")
def update(gid: UUID, body: GroupPatch, u=ME, con=DB):
    gid = str(gid)
    con.lock_group(gid)
    g = member_group(con, gid, u)
    require_owner(g, u)
    changes = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    current = {k: g[k] for k in ("name", "currency", "draw_date", "exchange_date")}
    current.update(budget_min=Decimal(str(g["budget_min"])), budget_max=Decimal(str(g["budget_max"])),
                   draw_date=date.fromisoformat(g["draw_date"]), exchange_date=date.fromisoformat(g["exchange_date"]))
    changes = {k: v for k, v in changes.items() if v != current[k]}
    if g["status"] in ("CANCELLED", "COMPLETED"):
        raise HTTPException(409, "Эту группу уже нельзя изменить")
    if g["status"] != "OPEN" and set(changes) - {"name", "exchange_date"}:
        raise HTTPException(409, "После жеребьёвки можно менять только название и дату вручения")
    new = {**current, **changes}
    if changes:
        check_rules(new["budget_min"], new["budget_max"], new["draw_date"], new["exchange_date"], "draw_date" in changes)
        if "exchange_date" in changes and new["exchange_date"] < today():
            raise HTTPException(422, "Дата вручения уже прошла")
        columns = ",".join(f"{k}=?" for k in changes)  # имена полей только из модели
        con.execute(f"UPDATE groups SET {columns}, draw_error=NULL, updated_at=? WHERE id=?", (*[str(v) for v in changes.values()], utcnow(), gid))
        if {"budget_min", "budget_max", "currency"} & set(changes):
            record(con, "budget_changed", gid, u["id"])
        if "exchange_date" in changes:
            con.execute("DELETE FROM reminders WHERE group_id=?", (gid,))
            con.execute("DELETE FROM votes WHERE group_id=?", (gid,))
    return {"ok": True}

def deletable(g) -> bool:
    """Организатор может удалить группу на любом этапе. После жеребьёвки участники получают уведомление,
    а приложение заранее предупреждает, что пары и переписка пропадут у всех."""
    return True

@router.delete("/{gid}")
def delete_group(gid: UUID, bg: BackgroundTasks, u=ME, con=DB):
    gid = str(gid)
    con.lock_group(gid)
    g = member_group(con, gid, u)
    require_owner(g, u)
    others = [r["user_id"] for r in con.execute("SELECT user_id FROM group_members WHERE group_id=? AND user_id!=?", (gid, u["id"])).fetchall()]
    record(con, "group_deleted", gid, u["id"])
    con.execute("DELETE FROM groups WHERE id=?", (gid,))  # участники, письма, приглашения и чат удаляются каскадом
    if g["status"] in ("DRAWN", "GIFT_EXCHANGE"):
        notify(bg, con, others, "deleted_drawn", name=g["name"])
    elif g["status"] == "OPEN":
        notify(bg, con, others, "deleted", name=g["name"])
    return {"ok": True}

@router.post("/{gid}/cancel")
def cancel(gid: UUID, bg: BackgroundTasks, u=ME, con=DB):
    gid = str(gid)
    con.lock_group(gid)
    g = member_group(con, gid, u)
    require_owner(g, u)
    if g["status"] == "CANCELLED":
        return {"ok": True}
    if g["status"] != "OPEN":
        raise HTTPException(409, "Отменить группу можно только до жеребьёвки")
    con.execute("UPDATE groups SET status='CANCELLED', updated_at=? WHERE id=?", (utcnow(), gid))
    record(con, "group_cancelled", gid, u["id"])
    con.execute("UPDATE group_invitations SET revoked_at=? WHERE group_id=? AND revoked_at IS NULL", (utcnow(), gid))
    others = [r["user_id"] for r in con.execute("SELECT user_id FROM group_members WHERE group_id=? AND user_id!=?", (gid, u["id"])).fetchall()]
    notify(bg, con, others, "cancelled", name=g["name"])
    return {"ok": True}

def drop_member(con, gid, uid):
    revoke_own(con, gid, uid)
    con.execute("DELETE FROM personal_exclusions WHERE group_id=? AND (user_id=? OR other_id=?)", (gid, uid, uid))
    con.execute("DELETE FROM exclusions WHERE group_id=? AND (a=? OR b=?)", (gid, uid, uid))
    con.execute("DELETE FROM votes WHERE group_id=? AND user_id=?", (gid, uid))
    con.execute("DELETE FROM group_members WHERE group_id=? AND user_id=?", (gid, uid))

def require_open(g):
    if g["status"] != "OPEN":
        raise HTTPException(409, "Состав участников уже закреплён")

@router.delete("/{gid}/membership/me")
def leave(gid: UUID, bg: BackgroundTasks, u=ME, con=DB):
    gid = str(gid)
    con.lock_group(gid)
    g = member_group(con, gid, u)
    if g["owner_id"] == u["id"]:
        raise HTTPException(409, "Организатор не может выйти: можно отменить группу")
    require_open(g)
    drop_member(con, gid, u["id"])
    record(con, "member_left", gid, u["id"])
    notify(bg, con, rebalance(con, gid), "rebalanced", name=g["name"])
    return {"ok": True}

@router.delete("/{gid}/members/{user_id}")
def remove(gid: UUID, user_id: UUID, bg: BackgroundTasks, u=ME, con=DB):
    gid, user_id = str(gid), str(user_id)
    con.lock_group(gid)
    g = member_group(con, gid, u)
    require_owner(g, u)
    if user_id == u["id"]:
        raise HTTPException(409, "Организатора нельзя удалить")
    require_open(g)
    if not con.execute("SELECT 1 FROM group_members WHERE group_id=? AND user_id=?", (gid, user_id)).fetchone():
        raise HTTPException(404, "Участник не найден")
    drop_member(con, gid, user_id)
    record(con, "member_removed", gid, u["id"])
    notify(bg, con, rebalance(con, gid), "rebalanced", name=g["name"])
    notify(bg, con, [user_id], "removed", name=g["name"])
    return {"ok": True}
