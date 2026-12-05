"""Подключение к базе (SQLite локально, Postgres в проде) и миграции."""
import os, sqlite3, threading, time, uuid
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
    """Тонкая обёртка, чтобы один и тот же SQL работал в SQLite и Postgres.
    close() не рвёт соединение, а откатывает незавершённое и возвращает его в пул: новое TLS-соединение
    с облачной базой стоит 100–300 мс, а у каждого запроса приложения оно своё."""
    def __init__(self, url):
        import psycopg
        from psycopg.rows import dict_row
        from psycopg.types.string import TextLoader
        self.url, self.used = url, time.monotonic()
        self.raw = psycopg.connect(url, row_factory=dict_row, prepare_threshold=None, connect_timeout=10)
        for kind in ("uuid", "date", "timestamptz", "numeric"):
            self.raw.adapters.register_loader(kind, TextLoader)
    def execute(self, sql, params=()):
        return self.raw.execute(sql.replace("?", "%s"), params)
    def lock_group(self, gid):
        self.execute("SELECT id FROM groups WHERE id=? FOR UPDATE", (gid,))
    def commit(self): self.raw.commit()
    def rollback(self): self.raw.rollback()
    def alive(self) -> bool:
        if self.raw.closed or self.raw.broken:
            return False
        if time.monotonic() - self.used < PING_AFTER:
            return True
        try:  # база могла закрыть простаивавшее соединение (Neon засыпает через несколько минут)
            self.raw.execute("SELECT 1")
            self.raw.rollback()
            return True
        except Exception:
            return False
    def close(self):
        try:
            if not (self.raw.closed or self.raw.broken):
                self.raw.rollback()
                with _pool_lock:
                    if len(_pool) < POOL_SIZE:
                        self.used = time.monotonic()
                        _pool.append(self)
                        return
        except Exception:
            pass
        try:
            self.raw.close()
        except Exception:
            pass

POOL_SIZE, PING_AFTER = 5, 30
_pool: list = []
_pool_lock = threading.Lock()

def _pg(url):
    while True:
        with _pool_lock:
            con = next((c for c in reversed(_pool) if c.url == url), None)
            if con:
                _pool.remove(con)
        if not con:
            return Postgres(url)
        if con.alive():
            return con
        try:
            con.raw.close()
        except Exception:
            pass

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

def _move_wishes(con):
    """Переносит желания и «не дарить» из прежних таблиц; старую таблицу откладывает, не удаляя."""
    now, lists = utcnow(), {}
    def wishlist(gid, uid, dont="", sizes=""):
        if (gid, uid) not in lists:
            lists[gid, uid] = new_id()
            con.execute("INSERT INTO wishlists(id,group_id,user_id,dont_gift,sizes,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                        (lists[gid, uid], gid, uid, dont, sizes, now, now))
        return lists[gid, uid]
    for m in con.execute("SELECT group_id,user_id,stoplist,sizes FROM group_members WHERE stoplist!='' OR sizes!=''").fetchall():
        wishlist(str(m["group_id"]), str(m["user_id"]), m["stoplist"], m["sizes"])
    for position, w in enumerate(con.execute("SELECT * FROM wishes ORDER BY id").fetchall()):
        con.execute("INSERT INTO wishlist_items(id,wishlist_id,title,comment,url,extra_links,photo,position,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (new_id(), wishlist(str(w["group_id"]), str(w["user_id"])), w["title"], w["note"] or "", w["link"] or "",
                     w["more_links"] or "", w["photo"], position, now, now))
    con.execute("ALTER TABLE wishes RENAME TO archived_wishes")

AFTER = {"004_wishlists.sql": _move_wishes}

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
            if path.name in AFTER:
                AFTER[path.name](con)
            con.execute("INSERT INTO schema_migrations(name) VALUES(?)", (path.name,))
    con.commit()

_ready = set()

def connect():
    url = database_url()
    if url:
        con, key = _pg(url), url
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
