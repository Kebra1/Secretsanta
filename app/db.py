import os, sqlite3
SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, tg_id INTEGER UNIQUE NOT NULL, name TEXT NOT NULL, avatar TEXT);
CREATE TABLE IF NOT EXISTS groups(id INTEGER PRIMARY KEY, code TEXT UNIQUE NOT NULL, name TEXT NOT NULL, budget INTEGER NOT NULL,
  draw_date TEXT NOT NULL, gift_date TEXT NOT NULL, owner_id INTEGER REFERENCES users(id) ON DELETE SET NULL, drawn INTEGER NOT NULL DEFAULT 0);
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
"""
def connect():
    con = sqlite3.connect(os.getenv("DB_PATH", "santa.db"), check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.executescript(SCHEMA)
    return con
