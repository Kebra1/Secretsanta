from concurrent.futures import ThreadPoolExecutor
import pytest
from fastapi.testclient import TestClient
from conftest import TOKEN, sign, sql
from app.db import connect, new_id
from app.telegram_auth import InvalidInitData, verify_init_data
from app.users import upsert_user

def test_valid_and_optional_fields():
    assert verify_init_data(sign(signature="abc"), TOKEN)["id"] == 1

@pytest.mark.parametrize("data", [
    sign()[:-1] + ("0" if sign()[-1] != "0" else "1"),
    sign().replace("Alex", "Evil"),
    sign().split("&hash=")[0],
    sign(drop=["auth_date"]),
    sign(age=1000),
    sign(age=-600),
    sign(auth_date="yesterday"),
    sign(user="not-an-object"),
    sign(user={"first_name": "A"}),
    sign(user={"id": "5", "first_name": "A"}),
    sign(drop=["user"]),
    "%%%&&&", "justtext", "",
    sign() + "&query_id=q",
    sign(token="999:other"),
])
def test_rejected(data):
    with pytest.raises(InvalidInitData):
        verify_init_data(data, TOKEN)

def test_malformed_user_json():
    with pytest.raises(InvalidInitData, match="bad user"):
        import hashlib, hmac, time
        from urllib.parse import urlencode
        d = {"auth_date": str(int(time.time())), "user": "{oops"}
        key = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
        d["hash"] = hmac.new(key, "\n".join(f"{k}={d[k]}" for k in sorted(d)).encode(), hashlib.sha256).hexdigest()
        verify_init_data(urlencode(d), TOKEN)

def test_max_age_configurable(monkeypatch):
    monkeypatch.setenv("TELEGRAM_AUTH_MAX_AGE", "2000")
    assert verify_init_data(sign(age=1000), TOKEN)

@pytest.fixture
def real(monkeypatch):
    monkeypatch.setenv("BOT_TOKEN", TOKEN)
    from app.main import app
    return TestClient(app)

def login(c, data):
    return c.post("/api/auth/telegram", json={"init_data": data})

def test_register_then_recognise_and_sync(real):
    first = login(real, sign({"id": 7000000001, "first_name": "Alex", "last_name": "Smith", "username": "a", "photo_url": "https://t.me/p.jpg", "language_code": "en"}))
    assert first.status_code == 200 and first.json()["authenticated"]
    u = first.json()["user"]
    assert u["telegram_id"] == "7000000001" and u["display_name"] == "Alex Smith"
    again = login(real, sign({"id": 7000000001, "first_name": "Sasha"})).json()["user"]
    assert again["id"] == u["id"] and again["first_name"] == "Sasha" and again["username"] is None and again["photo_url"] is None
    assert again["display_name"] == "Alex Smith"  # имя в приложении не перезаписывается
    assert len(sql("SELECT * FROM users")) == 1

def test_me_logout_and_isolation(real):
    a, b = login(real, sign()).json(), login(real, sign({"id": 2, "first_name": "B"})).json()
    head = {"authorization": "Bearer " + a["token"]}
    assert real.get(f"/api/auth/me?telegram_id=2&user_id={b['user']['id']}", headers=head).json()["user"]["id"] == a["user"]["id"]
    assert real.get("/api/auth/me").status_code == 401
    assert real.get("/api/auth/me", headers={"authorization": "Bearer nope"}).status_code == 401
    assert a["token"] not in str(sql("SELECT * FROM sessions"))
    assert real.post("/api/auth/logout", headers=head).status_code == 200
    assert real.post("/api/auth/logout", headers=head).status_code == 200
    assert real.get("/api/auth/me", headers=head).status_code == 401

def test_expired_session(real):
    t = login(real, sign()).json()["token"]
    sql("UPDATE sessions SET expires_at=1")
    assert real.get("/api/auth/me", headers={"authorization": "Bearer " + t}).status_code == 401

def test_bad_requests(real):
    assert login(real, sign(token="1:x")).status_code == 401
    assert login(real, "dev:1").status_code == 401  # режим разработки выключен
    assert real.post("/api/auth/telegram", json={"init_data": "x", "telegram_id": 5}).status_code == 422
    assert real.post("/api/auth/telegram", content=b"x" * 300_000).status_code == 413
    codes = [login(real, "bad").status_code for _ in range(40)]
    assert 429 in codes

def test_dev_mode_never_in_production(monkeypatch):
    monkeypatch.setenv("DEV_AUTH", "1")
    monkeypatch.setenv("VERCEL", "1")
    from app.users import dev_mode
    assert not dev_mode()

def test_database_failure_is_generic(real, monkeypatch):
    def boom():
        raise RuntimeError("secret dsn")
    monkeypatch.setattr("app.deps.connect", boom)
    r = login(real, sign())
    assert r.status_code == 503 and "secret" not in r.text

def test_concurrent_registration():
    def go(_):
        con = connect()
        try:
            uid = upsert_user(con, {"id": 55, "first_name": "X"})["id"]
            con.commit()
            return uid
        finally:
            con.close()
    connect().close()
    with ThreadPoolExecutor(8) as pool:
        assert len(set(pool.map(go, range(24)))) == 1
    with pytest.raises(Exception):
        sql("INSERT INTO users(id,telegram_id,first_name,display_name,created_at,updated_at) VALUES(?,55,'a','a','2026-01-01','2026-01-01')", (new_id(),))

def test_old_prototype_tables_are_kept(tmp_path, monkeypatch):
    import os, sqlite3
    if os.getenv("TEST_PG"):
        pytest.skip("sqlite")
    c = sqlite3.connect(os.environ["DB_PATH"])
    c.executescript("CREATE TABLE users(id INTEGER PRIMARY KEY, tg_id INTEGER, name TEXT);INSERT INTO users VALUES(1,2,'old');"
                    + "".join(f"CREATE TABLE {t}(x);" for t in ("groups", "members", "wishes", "exclusions", "pairs", "messages", "votes", "reminders")))
    c.commit(); c.close()
    assert sql("SELECT name FROM legacy_users")[0]["name"] == "old"
    assert sql("SELECT * FROM users") == []
