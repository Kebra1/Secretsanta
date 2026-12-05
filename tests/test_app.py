import random, pytest
from conftest import day, group, sql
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

def test_full_cycle_and_anonymity(user):
    gid, _ = group(user)
    assert user(2)("POST", f"/groups/{gid}/draw").status_code == 403
    assert user(1)("POST", f"/groups/{gid}/draw").status_code == 200
    assert user(1)("POST", f"/groups/{gid}/draw").status_code == 409
    view = user(1)("GET", f"/groups/{gid}").json()
    assert view["status"] == "DRAWN" and "pairs" not in view and view["recipient"]["name"]
    assert user(99)("GET", f"/groups/{gid}").status_code == 404
    assert user(1)("POST", f"/groups/{gid}/chat/recipient", json={"text": "хо-хо"}).status_code == 200
    seen = [m for n in range(2, 5) for m in user(n)("GET", f"/groups/{gid}/chat/santa").json()]
    assert len(seen) == 1 and set(seen[0]) == {"mine", "text", "at"}
    user(1)("POST", f"/groups/{gid}/bought")
    assert user(1)("GET", f"/groups/{gid}").json()["progress"] == {"total": 4, "bought": 1, "received": 0}

def test_impossible_draw(user):
    gid, _ = group(user, 3)
    r = user(1)("POST", f"/groups/{gid}/exclusions", json={"a": user(1).id, "b": user(2).id})
    assert r.status_code == 409 and "невозможной" in r.json()["detail"]  # втроём с исключением невозможно: говорим сразу
    a, b = sorted((user(1).id, user(2).id))
    sql("INSERT INTO exclusions(group_id,a,b) VALUES(?,?,?)", (gid, a, b))  # запрет, оставшийся от прежних правил
    r = user(1)("POST", f"/groups/{gid}/draw")
    assert r.status_code == 422 and "невозможна" in r.json()["detail"]
    assert user(1)("DELETE", f"/groups/{gid}/exclusions/{a}/{b}").status_code == 200
    assert user(1)("POST", f"/groups/{gid}/draw").status_code == 200

@pytest.mark.parametrize("who", [1, 3])
def test_delete_after_draw(user, who):
    gid, _ = group(user, 5)
    user(1)("POST", f"/groups/{gid}/draw")
    assert user(who)("DELETE", "/me").status_code == 200
    v = user(2)("GET", f"/groups/{gid}").json()
    assert v["progress"]["total"] == 4 and v["recipient"] and sum(m["role"] == "OWNER" for m in v["members"]) == 1

def test_auto_draw_and_reveal(user):
    from datetime import date
    from app.jobs import tick
    gid, _ = group(user, 3)
    path = f"/groups/{gid}"
    assert user(1)("POST", path + "/reveal/choice", json={"reveal": True}).status_code == 409
    tick(date.fromisoformat(day(5)))
    assert user(2)("GET", path).json()["recipient"]
    assert user(1)("POST", path + "/reveal/choice", json={"reveal": True}).status_code == 409  # рано
    sql("UPDATE groups SET draw_date='2020-01-01', exchange_date='2020-01-02'")
    for n in (1, 2, 3):
        assert user(n)("POST", path + "/reveal/choice", json={"reveal": True}).status_code == 200
    assert len(user(3)("GET", path + "/reveal/pairs").json()) == 3
    assert user(3)("GET", path).json()["status"] == "COMPLETED"
    assert user(1)("PATCH", path, json={"name": "x"}).status_code == 409

def test_profile(user):
    assert user(1)("PUT", "/me", json={"name": "Новое"}).status_code == 200
    assert user(1)("GET", "/auth/me").json()["user"]["display_name"] == "Новое"
    assert user(1)("PUT", "/me", json={"name": "x", "avatar": "javascript:alert(1)"}).status_code == 422

def test_auto_draw_waits_for_evening():
    from app.jobs import draw_due
    from datetime import date, datetime
    assert draw_due(datetime(2026, 12, 10, 19, 59)) == date(2026, 12, 9)
    assert draw_due(datetime(2026, 12, 10, 20, 0)) == date(2026, 12, 10)

def test_service_endpoints_are_closed(client):
    assert client.get("/api/cron").status_code == 403
    assert client.post("/api/tg", json={}).status_code == 403

def test_bad_token_does_not_crash(monkeypatch):
    from app.bot import api
    monkeypatch.setenv("BOT_TOKEN", "bad\ntoken")
    assert api("getMe", {}) is None
