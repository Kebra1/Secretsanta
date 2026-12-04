import random, pytest
from fastapi.testclient import TestClient
from app.draw import draw, DrawImpossible

@pytest.mark.parametrize("n", [3, 4, 6, 60])
def test_draw_rules(n):
    ids = list(range(n))
    for seed in range(100):
        r = draw(ids, [(0, 1)] if n > 3 else [], random.Random(seed))
        assert sorted(r) == ids and sorted(r.values()) == ids
        assert all(g != x for g, x in r.items())
        if n > 3:
            assert r[0] != 1 and r[1] != 0

def test_draw_impossible():
    with pytest.raises(DrawImpossible):
        draw([1, 2, 3], [(1, 2)])
    with pytest.raises(DrawImpossible):
        draw([1, 2])

@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "t.db"))
    monkeypatch.setenv("DEV_AUTH", "1")
    monkeypatch.delenv("BOT_TOKEN", raising=False)
    from app.main import app
    c = TestClient(app)
    def call(user, method, path, **kw):
        return c.request(method, "/api" + path, headers={"x-dev-user": str(user)} if user else {}, **kw)
    return call

def make(api, n=4):
    g = api(1, "POST", "/groups", json={"name": "Офис", "budget": 5000, "draw_date": "2026-12-10", "gift_date": "2026-12-25"}).json()
    for u in range(2, n + 1):
        assert api(u, "POST", f"/join/{g['code']}").status_code == 200
    return g["id"]

def test_full_cycle_and_anonymity(api):
    gid = make(api)
    assert api(2, "POST", f"/groups/{gid}/draw").status_code == 403
    assert api(1, "POST", f"/groups/{gid}/draw").status_code == 200
    assert api(1, "POST", f"/groups/{gid}/draw").status_code == 409
    view = api(1, "GET", f"/groups/{gid}").json()
    assert "pairs" not in view and view["recipient"]["name"]
    assert api(99, "GET", f"/groups/{gid}").status_code == 404
    api(1, "POST", f"/groups/{gid}/chat/recipient", json={"text": "хо-хо"})
    seen = [m for u in range(2, 5) for m in api(u, "GET", f"/groups/{gid}/chat/santa").json()]
    assert len(seen) == 1 and set(seen[0]) == {"mine", "text", "at"}
    api(1, "POST", f"/groups/{gid}/bought")
    assert api(1, "GET", f"/groups/{gid}").json()["progress"] == {"total": 4, "bought": 1, "received": 0}

def test_no_auth(api):
    assert api(None, "GET", "/me").status_code == 401

@pytest.mark.parametrize("who", [1, 3])
def test_delete_after_draw(api, who):
    gid = make(api, 5)
    api(1, "POST", f"/groups/{gid}/draw")
    assert api(who, "DELETE", "/me").status_code == 200
    other = 2
    v = api(other, "GET", f"/groups/{gid}").json()
    assert v["progress"]["total"] == 4 and v["recipient"]

def test_auto_draw_and_reveal(api):
    from app.jobs import tick
    from datetime import date
    g = api(1, "POST", "/groups", json={"name": "A", "budget": 1, "draw_date": "2020-01-01", "gift_date": "2020-01-02"}).json()
    for u in (2, 3):
        api(u, "POST", f"/join/{g['code']}")
    tick(date(2020, 1, 1))
    path = f"/groups/{g['id']}"
    assert api(2, "GET", path).json()["recipient"]
    assert api(1, "GET", path).json()["reveal"]["pairs"] is None
    api(1, "POST", path + "/reveal")
    assert api(1, "GET", path).json()["reveal"]["pairs"] is None  # одного голоса мало
    api(2, "POST", path + "/reveal")
    assert len(api(3, "GET", path).json()["reveal"]["pairs"]) == 3

def test_reveal_too_early_and_profile(api):
    gid = make(api, 3)
    api(1, "POST", f"/groups/{gid}/draw")
    far = api(1, "POST", f"/groups/{gid}/reveal")
    assert far.status_code == 409
    assert api(1, "PUT", "/me", json={"name": "Новое"}).status_code == 200
    assert api(1, "GET", "/me").json()["name"] == "Новое"
    assert api(1, "PUT", "/me", json={"name": "x", "avatar": "javascript:alert(1)"}).status_code == 422

def test_auto_draw_waits_for_evening():
    from app.jobs import draw_due
    from datetime import date, datetime
    assert draw_due(datetime(2026, 12, 10, 19, 59)) == date(2026, 12, 9)
    assert draw_due(datetime(2026, 12, 10, 20, 0)) == date(2026, 12, 10)

def test_service_endpoints_are_closed(api):
    assert api(None, "GET", "/cron").status_code == 403
    assert api(None, "POST", "/tg", json={}).status_code == 403

def test_bad_token_does_not_crash(monkeypatch):
    from app.bot import api
    monkeypatch.setenv("BOT_TOKEN", "bad\ntoken")
    assert api("getMe", {}) is None
