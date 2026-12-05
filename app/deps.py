"""Общие зависимости: база, сессия, ограничение частоты, уведомления."""
import hashlib, os, time
from fastapi import Depends, Header, HTTPException, Request
from .bot import send
from .db import connect
from .i18n import text, user_lang

def db():
    con = connect()
    try:
        yield con
        con.commit()
    finally:
        con.close()  # незакоммиченное откатывается

DB = Depends(db, scope="function")

def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()

def bearer(authorization: str = Header("")) -> str:
    scheme, _, token = authorization.partition(" ")
    return token if scheme.lower() == "bearer" else ""

def current_user(token: str = Depends(bearer), con=DB):
    row = token and con.execute("SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=? AND s.expires_at>?",
                                (digest(token), int(time.time()))).fetchone()
    if not row:
        raise HTTPException(401, "Откройте приложение через Telegram")
    return dict(row)

ME = Depends(current_user)

def rate_limit(name: str, limit: int, window: int = 60):
    """Счётчик в базе: работает и когда на сервере несколько экземпляров."""
    def check(request: Request):
        forwarded = request.headers.get("x-real-ip") or (request.client.host if request.client else "?")
        start = int(time.time()) // window * window
        con = connect()
        try:
            hits = con.execute("INSERT INTO rate_hits(bucket,window_start,hits) VALUES(?,?,1) "
                               "ON CONFLICT(bucket,window_start) DO UPDATE SET hits=rate_hits.hits+1 RETURNING hits",
                               (f"{name}:{digest(forwarded)[:32]}", start)).fetchone()["hits"]
            con.commit()
        finally:
            con.close()
        if hits > limit:
            raise HTTPException(429, "Слишком много запросов, подождите минуту")
    return Depends(check)

def notify(bg, con, user_ids, key, **params):
    """Каждому на его языке. key: ключ из app/i18n.py, params: что подставить."""
    token = os.getenv("BOT_TOKEN")
    if not token:
        return
    for uid in user_ids:
        row = con.execute("SELECT telegram_id,lang,language_code FROM users WHERE id=?", (uid,)).fetchone()
        if row:
            bg.add_task(send, token, row["telegram_id"], text(key, user_lang(row), **params))
