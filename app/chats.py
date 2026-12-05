"""Общий чат группы, отметки о прочтении и список непрочитанного."""
from fastapi import APIRouter, BackgroundTasks
from .deps import DB, ME, notify, rate_limit
from .groups import awake, member_group

router = APIRouter(prefix="/api")

# входящие сообщения пользователя по каналам: параметры (uid, group_id)
INCOMING = {
    "santa": "FROM messages m JOIN pairs p ON p.id=m.pair_id WHERE p.receiver=? AND p.group_id=? AND m.from_santa=1",
    "recipient": "FROM messages m JOIN pairs p ON p.id=m.pair_id WHERE p.giver=? AND p.group_id=? AND m.from_santa=0",
    "group": "FROM group_messages m WHERE m.user_id!=? AND m.group_id=?",
}

def last_read(con, gid, uid, channel):
    row = con.execute("SELECT last_id FROM chat_reads WHERE group_id=? AND user_id=? AND channel=?", (gid, uid, channel)).fetchone()
    return row["last_id"] if row else 0

def mark_read(con, gid, uid, channel, last_id):
    if last_id > last_read(con, gid, uid, channel):
        con.execute("INSERT INTO chat_reads(group_id,user_id,channel,last_id) VALUES(?,?,?,?) "
                    "ON CONFLICT(group_id,user_id,channel) DO UPDATE SET last_id=excluded.last_id", (gid, uid, channel, last_id))

def unread_count(con, gid, uid, channel):
    return con.execute(f"SELECT COUNT(*) c {INCOMING[channel]} AND m.id>?", (uid, gid, last_read(con, gid, uid, channel))).fetchone()["c"]

def unread(con, gid, uid):
    return {channel: unread_count(con, gid, uid, channel) for channel in INCOMING}

@router.get("/notifications")
def notifications(u=ME, con=DB):
    """Непрочитанное по всем группам. Имя Санты и id пар наружу не уходят."""
    out = []
    groups = con.execute("SELECT g.id, g.name, m.archived_at FROM groups g JOIN group_members m ON m.group_id=g.id "
                         "WHERE m.user_id=? AND g.status!='CANCELLED'", (u["id"],)).fetchall()
    for g in groups:
        for channel, count in unread(con, g["id"], u["id"]).items():
            if not count:
                continue
            last = con.execute(f"SELECT m.* {INCOMING[channel]} ORDER BY m.id DESC LIMIT 1", (u["id"], g["id"])).fetchone()
            if channel == "santa":
                title = "Ваш Qūpia Santa"
            else:
                who = last["user_id"] if channel == "group" else con.execute("SELECT receiver FROM pairs WHERE id=?", (last["pair_id"],)).fetchone()["receiver"]
                title = con.execute("SELECT display_name FROM users WHERE id=?", (who,)).fetchone()["display_name"]
            out.append({"group_id": g["id"], "group_name": g["name"], "channel": channel, "count": count,
                        "from": title, "text": last["text"][:120], "at": str(last["at"]), "archived": bool(g["archived_at"])})
    return sorted(out, key=lambda x: x["at"], reverse=True)

def group_rows(con, gid):
    rows = con.execute("SELECT m.id,m.user_id,m.text,m.at,u.display_name name FROM group_messages m JOIN users u ON u.id=m.user_id "
                       "WHERE m.group_id=? ORDER BY m.id DESC LIMIT 200", (gid,)).fetchall()
    return rows[::-1]

def read_group(con, gid, u, seen):
    from .santa import active
    active(con, gid, u)
    rows = group_rows(con, gid)
    if seen and rows:
        mark_read(con, gid, u["id"], "group", rows[-1]["id"])
    others = [r["user_id"] for r in con.execute("SELECT user_id FROM group_members WHERE group_id=? AND user_id!=?", (gid, u["id"])).fetchall()]
    by_all = min((last_read(con, gid, i, "group") for i in others), default=0)  # две галочки, когда прочитали все
    return [{"mine": r["user_id"] == u["id"], "name": r["name"], "text": r["text"], "at": r["at"],
             **({"read": r["id"] <= by_all} if r["user_id"] == u["id"] else {})} for r in rows]

def write_group(con, bg, gid, u, text):
    from .santa import active
    con.lock_group(gid)
    g = active(con, gid, u)
    others = [r["user_id"] for r in con.execute("SELECT user_id FROM group_members WHERE group_id=? AND user_id!=?", (gid, u["id"])).fetchall()]
    quiet = [i for i in others if not unread_count(con, gid, i, "group")]  # одно уведомление, пока чат не прочитан
    con.execute("INSERT INTO group_messages(group_id,user_id,text) VALUES(?,?,?)", (gid, u["id"], text))
    notify(bg, con, awake(con, gid, quiet), "group_message", name=g["name"])
