"""Подключение к базе (SQLite локально, Postgres в проде) и миграции."""
import os, sqlite3, uuid
from datetime import datetime, timezone
from pathlib import Path

MIGRATIONS = Path(__file__).parent / "migrations"
LEGACY = ("users", "groups", "members", "wishes", "exclusions", "pairs", "messages", "votes", "reminders")

def database_url():
    return os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL")

def new_id() -> str:
    return str(uuid.uuid4())

def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

class Postgres:
    """Тонкая обёртка, чтобы один и тот же SQL работал в SQLite и Postgres."""
    def __init__(self, url):
        import psycopg
        from psycopg.rows import dict_row
        from psycopg.types.string import TextLoader
        self.raw = psycopg.connect(url, row_factory=dict_row, prepare_threshold=None)
        for kind in ("uuid", "date", "timestamptz", "numeric"):
            self.raw.adapters.register_loader(kind, TextLoader)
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

def _statements(path, sqlite_mode):
    sql = path.read_text(encoding="utf-8")
    if sqlite_mode:
        for old, new in (("BIGSERIAL PRIMARY KEY", "INTEGER PRIMARY KEY AUTOINCREMENT"), ("NUMERIC(12,2)", "TEXT"),
                         ("TIMESTAMPTZ", "TEXT"), ("UUID", "TEXT"), (" DATE ", " TEXT ")):
            sql = sql.replace(old, new)
    return [s for s in sql.split(";") if s.strip()]

def migrate(con):
    sqlite_mode = isinstance(con, sqlite3.Connection)
    if sqlite_mode:
        con.execute("BEGIN IMMEDIATE")
    else:
        con.execute("SELECT pg_advisory_xact_lock(7001)")
    con.execute("CREATE TABLE IF NOT EXISTS schema_migrations(name VARCHAR(100) PRIMARY KEY)")
    done = {r["name"] for r in con.execute("SELECT name FROM schema_migrations").fetchall()}
    if not done:
        # таблицы первой версии прототипа не удаляем, а откладываем в сторону
        if sqlite_mode:
            old = con.execute("SELECT 1 FROM pragma_table_info('users') WHERE name='tg_id'").fetchone()
        else:
            old = con.execute("SELECT 1 FROM information_schema.columns WHERE table_schema=current_schema() AND table_name='users' AND column_name='tg_id'").fetchone()
        if old:
            for t in LEGACY:
                con.execute(f"ALTER TABLE {t} RENAME TO legacy_{t}")
    for path in sorted(MIGRATIONS.glob("*.sql")):
        if path.name not in done:
            for statement in _statements(path, sqlite_mode):
                con.execute(statement)
            con.execute("INSERT INTO schema_migrations(name) VALUES(?)", (path.name,))
    con.commit()

_ready = set()

def connect():
    url = database_url()
    if url:
        con, key = Postgres(url), url
    else:
        if os.getenv("VERCEL"):
            raise RuntimeError("Подключите Postgres: нужна переменная DATABASE_URL")
        key = os.getenv("DB_PATH", "santa.db")
        con = sqlite3.connect(key, check_same_thread=False, factory=Sqlite, timeout=15)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
    if key not in _ready or (not url and not os.path.getsize(key)):
        try:
            migrate(con)
        except BaseException:
            con.close()
            raise
        _ready.add(key)
    return con
