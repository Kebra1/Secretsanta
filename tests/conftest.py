import hashlib, hmac, json, os, time
from datetime import timedelta
from urllib.parse import urlencode
import pytest
from fastapi.testclient import TestClient

TOKEN = "123456:TEST-ONLY-token-not-a-real-bot-xxxxxxx"
PG = os.getenv("TEST_PG")

def sign(user=None, token=TOKEN, age=0, drop=(), **extra):
    data = {"auth_date": str(int(time.time()) - age), "query_id": "q",
            "user": json.dumps(user if user is not None else {"id": 1, "first_name": "Alex"}), **extra}
    for k in drop:
        data.pop(k, None)
    check = "\n".join(f"{k}={data[k]}" for k in sorted(data))
    key = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    data["hash"] = hmac.new(key, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(data)

@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    for k in ("DATABASE_URL", "POSTGRES_URL", "VERCEL", "BOT_TOKEN", "TELEGRAM_BOT_TOKEN", "BOT_USERNAME", "CRON_SECRET",
              "INVITE_SECRET", "INVITE_TTL_DAYS", "DEV_AUTH", "TELEGRAM_AUTH_MAX_AGE", "TELEGRAM_APP_NAME", "GEMINI_API_KEY", "GEMINI_MODEL"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("DB_PATH", str(tmp_path / "t.db"))
    from app import db
    db._ready.clear()
    if PG:
        import psycopg
        with psycopg.connect(PG, autocommit=True) as c:
            c.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public")
        monkeypatch.setenv("DATABASE_URL", PG)

def day(offset=0):
    from app.jobs import today
    return str(today() + timedelta(days=offset))

@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("DEV_AUTH", "1")
    from app.main import app
    return TestClient(app)

class User:
    def __init__(self, client, n):
        self.c = client
        client.headers.pop("authorization", None)
        r = client.post("/api/auth/telegram", json={"init_data": f"dev:{n}"}, headers={"x-real-ip": f"10.0.0.{n}"})
        assert r.status_code == 200, r.text
        self.id, self.token = r.json()["user"]["id"], r.json()["token"]
        self.ip = f"10.0.0.{n}"
    def __call__(self, method, path, **kw):
        return self.c.request(method, "/api" + path, headers={"authorization": "Bearer " + self.token, "x-real-ip": self.ip}, **kw)

@pytest.fixture
def user(client):
    made = {}
    def get(n):
        if n not in made:
            made[n] = User(client, n)
        return made[n]
    return get

def body(**kw):
    return {"name": "Офис", "budget_min": "5000", "budget_max": "10000", "currency": "KZT", "draw_date": day(5), "exchange_date": day(20), **kw}

def group(user, members=4, **kw):
    r = user(1)("POST", "/groups", json=body(**kw))
    assert r.status_code == 201, r.text
    gid, token = r.json()["id"], r.json()["invite_url"].split("invite_")[1]
    for n in range(2, members + 1):
        assert user(n)("POST", f"/invitations/{token}/join").status_code == 200
    return gid, token

def sql(query, params=()):
    from app.db import connect
    con = connect()
    try:
        cur = con.execute(query, params)
        rows = [dict(r) for r in cur.fetchall()] if cur.description else []
        con.commit()
        return rows
    finally:
        con.close()
