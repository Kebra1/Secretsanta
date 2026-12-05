"""Обязательные сценарии безопасности из задания 4 (номера в именах тестов)."""
from concurrent.futures import ThreadPoolExecutor
import pytest
from fastapi.testclient import TestClient
from conftest import TOKEN, day, group, sign, sql

def drawn(user, n=4):
    gid, token = group(user, n)
    assert user(1)("POST", f"/groups/{gid}/draw").status_code == 200
    return gid, token

def mine(user, n, gid, extra=""):
    return user(n)("GET", f"/v1/assignments/me?groupId={gid}{extra}")

def test_01_02_03_only_own_assignment(user):
    gid, _ = drawn(user)
    for url in (f"/v1/assignments?groupId={gid}", f"/groups/{gid}/assignments", f"/groups/{gid}/pairs"):
        assert user(1)("GET", url).status_code in (404, 405)
    for who in (1, 2):
        own = mine(user, who, gid).json()
        tricked = mine(user, who, gid, f"&userId={user(3).id}&user_id={user(3).id}").json()
        assert tricked == own and own["recipient"]["display_name"]
        assert user(who)("GET", f"/v1/assignments/{user(3).id}?groupId={gid}").status_code == 404
    pairs = {(r["giver"], r["receiver"]) for r in sql("SELECT giver,receiver FROM pairs")}
    for who in (1, 2, 3, 4):
        details = user(who)("GET", f"/groups/{gid}").text
        assert "pairs\":[" not in details and '"giver"' not in details and "receiver" not in details
    assert len(pairs) == 4

def test_04_16_outsider_and_manipulated_ids(user):
    gid, _ = drawn(user)
    other, _ = group(user, 1, name="Другая")
    for url in (f"/groups/{gid}", f"/v1/assignments/me?groupId={gid}", f"/groups/{gid}/wishlist/me", f"/groups/{gid}/wishlist/recipient",
                f"/groups/{gid}/chat/santa", f"/groups/{gid}/invitations"):
        assert user(9)("GET", url).status_code == 404, url
    item = user(2)("POST", f"/groups/{gid}/wishlist/me/items", json={"title": "x"}).json()["id"]
    assert user(1)("DELETE", f"/groups/{other}/wishlist/me/items/{item}").status_code == 404
    assert user(1)("DELETE", f"/groups/{other}/members/{user(2).id}").status_code == 404
    assert mine(user, 1, "bad").status_code == 422
    assert mine(user, 1, other).status_code == 404  # жеребьёвки ещё нет

def test_05_06_07_participant_limits(user):
    gid, _ = group(user, 4)
    item = user(2)("POST", f"/groups/{gid}/wishlist/me/items", json={"title": "x"}).json()["id"]
    assert user(3)("PATCH", f"/groups/{gid}/wishlist/me/items/{item}", json={"title": "y"}).status_code == 404
    assert user(3)("PATCH", f"/groups/{gid}", json={"budget_max": "999999"}).status_code == 403
    assert user(3)("DELETE", f"/groups/{gid}/members/{user(2).id}").status_code == 403
    assert user(3)("POST", f"/groups/{gid}/draw").status_code == 403

def test_08_09_10_locked_after_draw(user):
    gid, token = drawn(user)
    before = sql("SELECT giver,receiver FROM pairs ORDER BY giver")
    assert user(5)("POST", f"/invitations/{token}/join").status_code == 409
    assert user(2)("DELETE", f"/groups/{gid}/membership/me").status_code == 409
    assert user(1)("POST", f"/groups/{gid}/draw").status_code == 409
    assert user(1)("PATCH", f"/groups/{gid}", json={"budget_max": "999999"}).status_code == 409
    assert user(1)("POST", f"/groups/{gid}/exclusions", json={"a": user(2).id, "b": user(3).id}).status_code == 409
    assert user(2)("POST", f"/groups/{gid}/my-exclusions", json={"user_id": user(3).id}).status_code == 409
    assert sql("SELECT giver,receiver FROM pairs ORDER BY giver") == before

def test_11_13_concurrent_draw_and_no_duplicates(user):
    gid, _ = group(user, 4)
    u = user(1)
    with ThreadPoolExecutor(4) as pool:
        codes = sorted(pool.map(lambda _: u("POST", f"/groups/{gid}/draw").status_code, range(4)))
    assert codes == [200, 409, 409, 409]
    rows = sql("SELECT giver,receiver FROM pairs")
    assert len(rows) == 4 == len({r["giver"] for r in rows}) == len({r["receiver"] for r in rows})
    for giver, receiver in ((rows[0]["giver"], rows[1]["receiver"]), (rows[1]["giver"], rows[0]["receiver"])):
        with pytest.raises(Exception):
            sql("INSERT INTO pairs(group_id,giver,receiver) VALUES(?,?,?)", (gid, giver, receiver))

def test_12_impossible_with_personal_exclusions(user):
    gid, _ = group(user, 3)
    assert user(2)("POST", f"/groups/{gid}/my-exclusions", json={"user_id": user(3).id}).status_code == 409  # втроём нельзя
    sql("INSERT INTO personal_exclusions(group_id,user_id,other_id) VALUES(?,?,?)", (gid, user(2).id, user(3).id))
    assert user(1)("POST", f"/groups/{gid}/draw").status_code == 422
    assert sql("SELECT * FROM pairs") == []

def test_14_15_forged_and_expired(monkeypatch):
    monkeypatch.setenv("BOT_TOKEN", TOKEN)
    from app.main import app
    c = TestClient(app)
    for data in (sign(token="1:forged"), sign(age=5000)):
        assert c.post("/api/auth/telegram", json={"init_data": data}).status_code == 401

def test_personal_exclusions_private_and_limited(user):
    gid, _ = group(user, 6)
    add = lambda who, other: user(who)("POST", f"/groups/{gid}/my-exclusions", json={"user_id": user(other).id}).status_code
    assert (add(2, 3), add(2, 4), add(2, 5), add(2, 2), add(2, 9)) == (200, 200, 409, 422, 422)
    assert user(2)("GET", f"/groups/{gid}").json()["my_exclusions"]
    owner = user(1)("GET", f"/groups/{gid}").json()
    assert owner["my_exclusions"] == [] and owner["exclusions"] == []
    user(3)("DELETE", f"/groups/{gid}/my-exclusions/{user(3).id}")
    assert len(sql("SELECT * FROM personal_exclusions")) == 2
    assert user(1)("POST", f"/groups/{gid}/draw").status_code == 200
    got = mine(user, 2, gid).json()["recipient"]["display_name"]
    banned = {m["name"] for m in owner["members"] if m["id"] in (user(3).id, user(4).id)}
    assert got not in banned

def test_participant_invitations(user):
    gid, organizer_token = group(user, 3)
    link = lambda n, **b: user(n)("POST", f"/groups/{gid}/invitations", json=b).json()["url"].split("invite_")[1]
    two, three = link(2), link(3, single_use=True)
    assert user(4)("GET", f"/invitations/{organizer_token}").status_code == 200  # чужая ссылка не отозвалась
    everything = user(1)("GET", f"/groups/{gid}/invitations").json()
    assert len(everything) == 3 and two not in str(everything)
    own = user(2)("GET", f"/groups/{gid}/invitations").json()
    assert len(own) == 1
    foreign = next(x["id"] for x in everything if x["mine"])
    assert user(2)("DELETE", f"/groups/{gid}/invitations/{foreign}").status_code == 404
    assert user(4)("POST", f"/invitations/{three}/join").status_code == 200
    assert user(5)("POST", f"/invitations/{three}/join").status_code == 410
    assert user(1)("DELETE", f"/groups/{gid}/invitations/{own[0]['id']}").status_code == 200
    assert user(5)("GET", f"/invitations/{two}").status_code == 410
    again = link(2)
    user(2)("DELETE", f"/groups/{gid}/membership/me")
    assert user(5)("GET", f"/invitations/{again}").status_code == 410

def test_audit_has_events_without_secrets(user):
    gid, token = group(user, 3)
    user(1)("PATCH", f"/groups/{gid}", json={"budget_max": "20000"})
    user(3)("DELETE", f"/groups/{gid}/membership/me")
    user(4)("POST", f"/invitations/{token}/join")
    user(1)("POST", f"/groups/{gid}/draw")
    rows = sql("SELECT * FROM audit_log")
    assert {"group_created", "member_joined", "member_left", "invitation_created", "budget_changed", "draw_executed"} <= {r["action"] for r in rows}
    assert token not in str(rows) and set(rows[0]) == {"id", "at", "action", "actor_id", "group_id"}
    uid = user(4).id
    user(4)("DELETE", "/me")
    assert uid not in str(sql("SELECT * FROM audit_log"))

def test_exclusion_limit_follows_group_size(user):
    gid, token = group(user, 4)
    add = lambda who, other: user(who)("POST", f"/groups/{gid}/my-exclusions", json={"user_id": user(other).id}).status_code
    assert user(2)("GET", f"/groups/{gid}").json()["exclusion_limit"] == 1
    assert (add(2, 3), add(2, 4)) == (200, 409)
    user(4)("DELETE", f"/groups/{gid}/membership/me")  # втроём настройка снимается, жеребьёвка не блокируется
    assert sql("SELECT * FROM personal_exclusions") == []
    assert user(1)("POST", f"/groups/{gid}/draw").status_code == 200

def test_exclusions_never_block_the_draw(user):
    gid, _ = group(user, 4)
    add = lambda who, other: user(who)("POST", f"/groups/{gid}/my-exclusions", json={"user_id": user(other).id}).status_code
    codes = [add(a, b) for a, b in ((1, 2), (3, 4), (1, 3), (2, 3), (4, 1))]
    assert codes[:2] == [200, 200] and 409 in codes
    assert user(1)("POST", f"/groups/{gid}/draw").status_code == 200
