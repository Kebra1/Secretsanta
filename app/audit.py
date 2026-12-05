"""Журнал важных событий. Только кто, что и в какой группе: без пар, токенов и содержимого. Наружу не отдаётся."""
from .db import utcnow
from .draw import personal_limit, possible

def record(con, action, group_id=None, actor_id=None):
    con.execute("INSERT INTO audit_log(at,action,actor_id,group_id) VALUES(?,?,?,?)", (utcnow(), action, actor_id, group_id))

def exclusion_pairs(con, gid):
    """Все запреты для жеребьёвки: от организатора и личные."""
    rows = con.execute("SELECT a,b FROM exclusions WHERE group_id=? UNION SELECT user_id,other_id FROM personal_exclusions WHERE group_id=?",
                       (gid, gid)).fetchall()
    return [(r["a"], r["b"]) for r in rows]

def member_ids(con, gid):
    return [r["user_id"] for r in con.execute("SELECT user_id FROM group_members WHERE group_id=?", (gid,)).fetchall()]

def rebalance(con, gid):
    """Группа стала меньше: убираем лишние личные запреты, чтобы жеребьёвка оставалась возможной. Возвращает, у кого убрали."""
    ids = member_ids(con, gid)
    if len(ids) < 3:
        limit = 0
    else:
        limit = personal_limit(len(ids))
    changed, kept = set(), {}
    for r in con.execute("SELECT user_id,other_id FROM personal_exclusions WHERE group_id=? ORDER BY user_id,other_id", (gid,)).fetchall():
        kept[r["user_id"]] = kept.get(r["user_id"], 0) + 1
        if kept[r["user_id"]] > limit:
            con.execute("DELETE FROM personal_exclusions WHERE group_id=? AND user_id=? AND other_id=?", (gid, r["user_id"], r["other_id"]))
            changed.add(r["user_id"])
    if len(ids) >= 3 and not possible(ids, exclusion_pairs(con, gid)):
        changed |= {r["user_id"] for r in con.execute("SELECT user_id FROM personal_exclusions WHERE group_id=?", (gid,)).fetchall()}
        con.execute("DELETE FROM personal_exclusions WHERE group_id=?", (gid,))
        if not possible(ids, exclusion_pairs(con, gid)):
            con.execute("DELETE FROM exclusions WHERE group_id=?", (gid,))
    return sorted(changed)
