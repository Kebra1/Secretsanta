"""Адрес доставки и раскрытие по согласию."""
from conftest import group, sql

def setup(user, n=3):
    gid, _ = group(user, n)
    user(1)("POST", f"/groups/{gid}/draw")
    ids = {user(k).id: k for k in range(1, n + 1)}
    gives = {ids[r["giver"]]: ids[r["receiver"]] for r in sql("SELECT giver,receiver FROM pairs")}
    return gid, gives, {r: g for g, r in gives.items()}

def test_address_only_for_own_santa(user):
    gid, gives, santa = setup(user)
    p = f"/groups/{gid}"
    secret = "Караганда, ул. Тестовая 1"
    assert user(2)("PUT", p + "/wishlist/me/address", json={"address": secret}).status_code == 200
    assert user(2)("GET", p + "/wishlist/me").json()["address"] == secret
    for k in (1, 3):
        seen = user(k)("GET", p + "/wishlist/recipient").json()
        assert (seen["address"] == secret) == (k == santa[2])
        for url in (p, p + "/wishlist/me", "/groups", "/notifications"):
            assert secret not in user(k)("GET", url).text
    assert user(9)("GET", p + "/wishlist/recipient").status_code == 404
    assert user(9)("PUT", p + "/wishlist/me/address", json={"address": "x"}).status_code == 404
    assert user(2)("PUT", p + "/wishlist/me/address", json={"address": "x" * 301}).status_code == 422
    sql("UPDATE groups SET exchange_date='2020-01-02'")  # письмо закрыто, но адрес можно стереть
    assert user(2)("PUT", p + "/wishlist/me/address", json={"address": ""}).status_code == 200
    assert user(santa[2])("GET", p + "/wishlist/recipient").json()["address"] == ""

def test_address_not_sent_to_ai(user):
    from app.ai import AskIn, build_prompt
    from app.db import connect
    gid, gives, _ = setup(user)
    user(gives[1])("PUT", f"/groups/{gid}/wishlist/me/address", json={"address": "СЕКРЕТНЫЙ АДРЕС"})
    con = connect()
    try:
        assert "СЕКРЕТНЫЙ" not in build_prompt(con, gid, {"id": user(1).id}, AskIn(mode="gift"))
    finally:
        con.close()

def test_name_needs_consent_and_request(user):
    gid, gives, santa = setup(user)
    p = f"/groups/{gid}"
    sql("UPDATE groups SET draw_date='2020-01-01', exchange_date='2020-01-02'")
    me, giver = 2, santa[2]
    view = lambda: user(me)("GET", p).json()["reveal"]
    assert view()["santa"] == "pending" and view()["name"] is None
    assert user(me)("POST", p + "/reveal/santa").status_code == 409
    user(giver)("POST", p + "/reveal/choice", json={"reveal": False})
    assert view()["santa"] == "anonymous" and user(me)("POST", p + "/reveal/santa").status_code == 409
    user(giver)("POST", p + "/reveal/choice", json={"reveal": True})
    assert view()["santa"] == "ready" and view()["name"] is None
    name = user(me)("POST", p + "/reveal/santa").json()["name"]
    assert view()["name"] == name
    assert user(giver)("POST", p + "/reveal/choice", json={"reveal": False}).status_code == 409
    assert user(9)("POST", p + "/reveal/santa").status_code == 404

def test_organizer_cannot_force_and_list_needs_everyone(user):
    gid, gives, santa = setup(user)
    p = f"/groups/{gid}"
    sql("UPDATE groups SET draw_date='2020-01-01', exchange_date='2020-01-02'")
    user(1)("POST", p + "/reveal/choice", json={"reveal": True})
    user(2)("POST", p + "/reveal/choice", json={"reveal": True})
    user(3)("POST", p + "/reveal/choice", json={"reveal": False})
    assert user(1)("GET", p + "/reveal/pairs").status_code == 409
    assert user(1)("GET", p).json()["reveal"]["list"] is False
    assert user(gives[3])("GET", p).json()["reveal"]["santa"] == "anonymous"
    assert user(1)("POST", p + "/reveal/choice", json={"reveal": True, "user_id": user(3).id}).status_code == 422
    assert user(gives[3])("POST", p + "/reveal/santa").status_code == 409

def test_reveal_opens_when_everyone_received(user):
    from conftest import group
    gid, _ = group(user, 3)
    path = f"/groups/{gid}"
    user(1)("POST", path + "/draw")
    for n in (1, 2):
        assert user(n)("POST", path + "/received").status_code == 200
    assert not user(1)("GET", path).json()["reveal"]["open"]
    user(3)("POST", path + "/received")
    assert user(1)("GET", path).json()["reveal"]["open"]
    assert user(1)("POST", path + "/reveal/choice", json={"reveal": True}).status_code == 200
