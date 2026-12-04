"""Журнал важных событий. Только кто, что и в какой группе: без пар, токенов и содержимого. Наружу не отдаётся."""
from .db import utcnow

def record(con, action, group_id=None, actor_id=None):
    con.execute("INSERT INTO audit_log(at,action,actor_id,group_id) VALUES(?,?,?,?)", (utcnow(), action, actor_id, group_id))

def exclusion_pairs(con, gid):
    """Все запреты для жеребьёвки: от организатора и личные."""
    rows = con.execute("SELECT a,b FROM exclusions WHERE group_id=? UNION SELECT user_id,other_id FROM personal_exclusions WHERE group_id=?",
                       (gid, gid)).fetchall()
    return [(r["a"], r["b"]) for r in rows]
