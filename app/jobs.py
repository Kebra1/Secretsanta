"""Работа по расписанию: автожеребьёвка в назначенную дату и напоминания о вручении."""
import os
from datetime import date, datetime, timedelta, timezone
from .audit import exclusion_pairs, record
from .bot import send
from .db import connect
from .draw import draw, DrawImpossible

def today() -> date:
    return datetime.now(timezone(timedelta(hours=5))).date()  # Казахстан, UTC+5

DRAW_HOUR = 20  # автожеребьёвка вечером, чтобы все успели вступить

def draw_due(moment: datetime | None = None) -> date:
    """Последняя дата жеребьёвки, для которой уже пора запускаться."""
    moment = moment or datetime.now(timezone(timedelta(hours=5)))
    return (moment - timedelta(hours=DRAW_HOUR)).date()

def perform_draw(con, gid, actor_id=None):
    """Возвращает id участников или None, если группа уже не принимает жеребьёвку."""
    con.lock_group(gid)
    if con.execute("SELECT status FROM groups WHERE id=?", (gid,)).fetchone()["status"] != "OPEN":
        return None
    ids = [r["user_id"] for r in con.execute("SELECT user_id FROM group_members WHERE group_id=?", (gid,)).fetchall()]
    ex = exclusion_pairs(con, gid)
    for giver, receiver in draw(ids, ex).items():
        con.execute("INSERT INTO pairs(group_id,giver,receiver) VALUES(?,?,?)", (gid, giver, receiver))
    con.execute("UPDATE groups SET status='DRAWN', draw_error=NULL WHERE id=?", (gid,))
    record(con, "draw_executed", gid, actor_id)
    return ids

def _notify(con, ids, text):
    token = os.getenv("BOT_TOKEN")
    for uid in ids if token else []:
        row = con.execute("SELECT telegram_id FROM users WHERE id=?", (uid,)).fetchone()
        if row:
            send(token, row["telegram_id"], text)

def tick(now: date | None = None):
    due_date = now or draw_due()
    now = now or today()
    con = connect()
    try:
        due = con.execute("SELECT id,name,owner_id,draw_error FROM groups WHERE status='OPEN' AND draw_date<=?", (str(due_date),)).fetchall()
        for g in due:
            try:
                ids = perform_draw(con, g["id"])
                con.commit()
                _notify(con, ids or [], f"🎄 «{g['name']}»: жеребьёвка прошла! Откройте приложение и узнайте, кому дарите.")
            except DrawImpossible as e:
                con.rollback()
                con.execute("UPDATE groups SET draw_error=? WHERE id=?", (str(e), g["id"]))
                con.commit()
                if g["draw_error"] != str(e):
                    _notify(con, [g["owner_id"]], f"«{g['name']}»: автожеребьёвка не прошла. {e}")
        for g in con.execute("SELECT id,name,exchange_date FROM groups WHERE status='DRAWN'").fetchall():
            days = (date.fromisoformat(g["exchange_date"]) - now).days
            if days in (0, 1, 3) and con.execute("INSERT INTO reminders(group_id,days) VALUES(?,?) ON CONFLICT DO NOTHING", (g["id"], days)).rowcount:
                con.commit()
                ids = [r["user_id"] for r in con.execute("SELECT user_id FROM group_members WHERE group_id=?", (g["id"],))]
                when = {0: "сегодня", 1: "завтра", 3: "через 3 дня"}[days]
                _notify(con, ids, f"⏰ «{g['name']}»: вручение подарков {when}!")
        con.commit()
    finally:
        con.close()
