import os, sqlite3

def database_url():
    return os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL")
SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, tg_id INTEGER UNIQUE NOT NULL, name TEXT NOT NULL, avatar TEXT);
CREATE TABLE IF NOT EXISTS groups(id INTEGER PRIMARY KEY, code TEXT UNIQUE NOT NULL, name TEXT NOT NULL, budget INTEGER NOT NULL,
  draw_date TEXT NOT NULL, gift_date TEXT NOT NULL, owner_id INTEGER REFERENCES users(id) ON DELETE SET NULL, drawn INTEGER NOT NULL DEFAULT 0, revealed INTEGER NOT NULL DEFAULT 0, draw_error TEXT);
CREATE TABLE IF NOT EXISTS members(group_id INTEGER REFERENCES groups(id) ON DELETE CASCADE, user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
  stoplist TEXT NOT NULL DEFAULT '', sizes TEXT NOT NULL DEFAULT '', PRIMARY KEY(group_id,user_id));
CREATE TABLE IF NOT EXISTS wishes(id INTEGER PRIMARY KEY, group_id INTEGER, user_id INTEGER, title TEXT NOT NULL, note TEXT, link TEXT,
  FOREIGN KEY(group_id,user_id) REFERENCES members(group_id,user_id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS exclusions(group_id INTEGER REFERENCES groups(id) ON DELETE CASCADE, a INTEGER REFERENCES users(id) ON DELETE CASCADE,
  b INTEGER REFERENCES users(id) ON DELETE CASCADE, PRIMARY KEY(group_id,a,b));
CREATE TABLE IF NOT EXISTS pairs(id INTEGER PRIMARY KEY AUTOINCREMENT, group_id INTEGER REFERENCES groups(id) ON DELETE CASCADE,
  giver INTEGER REFERENCES users(id) ON DELETE CASCADE, receiver INTEGER REFERENCES users(id) ON DELETE CASCADE,
  bought INTEGER NOT NULL DEFAULT 0, received INTEGER NOT NULL DEFAULT 0, UNIQUE(group_id,giver), UNIQUE(group_id,receiver));
CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, pair_id INTEGER REFERENCES pairs(id) ON DELETE CASCADE, from_santa INTEGER NOT NULL,
  text TEXT NOT NULL, at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS votes(group_id INTEGER REFERENCES groups(id) ON DELETE CASCADE, user_id INTEGER REFERENCES users(id) ON DELETE CASCADE, PRIMARY KEY(group_id,user_id));
CREATE TABLE IF NOT EXISTS reminders(group_id INTEGER REFERENCES groups(id) ON DELETE CASCADE, days INTEGER, PRIMARY KEY(group_id,days));
"""
class Postgres:
    """Тонкая обёртка, чтобы один и тот же SQL работал в SQLite и Postgres."""
    def __init__(self, url):
        import psycopg
        from psycopg.rows import dict_row
        self.raw = psycopg.connect(url, row_factory=dict_row, prepare_threshold=None)
    def execute(self, sql, params=()):
        return self.raw.execute(sql.replace("?", "%s"), params)
    def lock_group(self, gid):
        self.execute("SELECT id FROM groups WHERE id=? FOR UPDATE", (gid,))
    def commit(self): self.raw.commit()
    def rollback(self): self.raw.rollback()
    def close(self): self.raw.close()

class Sqlite(sqlite3.Connection):
    def lock_group(self, gid):
        if not self.in_transaction:
            self.execute("BEGIN IMMEDIATE")

_ready = set()

def connect():
    url = database_url()
    if url:
        con = Postgres(url)
        if url not in _ready:
            schema = SCHEMA.replace("tg_id INTEGER", "tg_id BIGINT").replace("id INTEGER PRIMARY KEY AUTOINCREMENT", "id SERIAL PRIMARY KEY").replace("id INTEGER PRIMARY KEY", "id SERIAL PRIMARY KEY")
            con.execute("SELECT pg_advisory_xact_lock(7001)")
            con.raw.execute(schema)
            con.commit()
            _ready.add(url)
        return con
    if os.getenv("VERCEL"):
        raise RuntimeError("Подключите Postgres: нужна переменная DATABASE_URL")
    con = sqlite3.connect(os.getenv("DB_PATH", "santa.db"), check_same_thread=False, factory=Sqlite)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.executescript(SCHEMA)
    return con
