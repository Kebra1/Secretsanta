from concurrent.futures import ThreadPoolExecutor
import pytest
from conftest import day, group, sql

def path(gid, tail="/me"):
    return f"/groups/{gid}/wishlist{tail}"

def add(user, n, gid, **kw):
    return user(n)("POST", path(gid, "/me/items"), json={"title": "Наушники", **kw})

def test_separate_per_group_and_single(user):
    a, _ = group(user, 2, name="Семья")
    b, _ = group(user, 2, name="Футбол")
    assert user(2)("GET", path(a)).json()["items"] == []
    user(2)("GET", path(a))
    assert add(user, 2, a).status_code == 201
    assert user(2)("GET", path(b)).json()["items"] == []
    assert len(sql("SELECT * FROM wishlists WHERE group_id=?", (a,))) == 1

def test_item_crud_order_and_dont_gift(user):
    gid, _ = group(user, 2)
    first = add(user, 2, gid, title="  Кружка  ", comment=" белая ", url="https://a.kz/x").json()
    second = add(user, 2, gid, title="Книга").json()
    assert (first["title"], first["comment"], first["position"], second["position"]) == ("Кружка", "белая", 0, 1)
    changed = user(2)("PATCH", path(gid, f"/me/items/{first['id']}"), json={"title": "Термокружка", "url": ""}).json()
    assert changed["title"] == "Термокружка" and changed["url"] == "" and changed["comment"] == "белая"
    assert user(2)("PUT", path(gid, "/me/order"), json={"ids": [second["id"], first["id"]]}).status_code == 200
    assert [i["title"] for i in user(2)("GET", path(gid)).json()["items"]] == ["Книга", "Термокружка"]
    assert user(2)("PUT", path(gid, "/me/order"), json={"ids": [first["id"]]}).status_code == 409
    assert user(2)("PATCH", path(gid), json={"dont_gift": "  духи\nсвечи  "}).json()["dont_gift"] == "духи\nсвечи"
    assert user(2)("PATCH", path(gid), json={"dont_gift": ""}).json()["dont_gift"] == ""
    assert user(2)("PATCH", path(gid), json={"dont_gift": "x" * 1001}).status_code == 422
    assert user(2)("DELETE", path(gid, f"/me/items/{first['id']}")).status_code == 200
    assert user(2)("DELETE", path(gid, f"/me/items/{first['id']}")).status_code == 404

@pytest.mark.parametrize("bad", [{"title": "   "}, {"title": "x" * 151}, {"comment": "x" * 501}, {"url": "javascript:alert(1)"},
                                 {"url": "data:text/html,x"}, {"url": "file:///etc/passwd"}, {"url": "https://"}, {"url": "a.kz"},
                                 {"extra_links": ["ftp://a"]}, {"user_id": "x"}])
def test_validation(user, bad):
    gid, _ = group(user, 1)
    assert add(user, 1, gid, **bad).status_code == 422

def test_limit_and_duplicates_under_concurrency(user):
    gid, _ = group(user, 1)
    u = user(1)
    with ThreadPoolExecutor(6) as pool:
        same = list(pool.map(lambda _: add(user, 1, gid).status_code, range(6)))
        assert sorted(same) == [201] + [409] * 5
        codes = list(pool.map(lambda n: add(user, 1, gid, title=f"t{n}").status_code, range(30)))
    assert codes.count(201) == 19 and len(u("GET", path(gid)).json()["items"]) == 20

def test_privacy_before_and_after_draw(user):
    gid, _ = group(user, 4)
    ids = {n: add(user, n, gid, title=f"секрет-{n}", photo="data:image/jpeg;base64,AAAA").json()["id"] for n in (1, 2, 3, 4)}
    photo = lambda who, owner: user(who)("GET", path(gid, f"/items/{ids[owner]}/photo")).status_code
    for who in (1, 3):  # и организатор, и участник
        assert user(who)("GET", path(gid, "/recipient")).status_code == 409
        assert user(who)("GET", path(gid, f"/{user(2).id}")).status_code == 404
        assert user(who)("PATCH", path(gid, f"/me/items/{ids[2]}"), json={"title": "взлом"}).status_code == 404
        assert user(who)("DELETE", path(gid, f"/me/items/{ids[2]}")).status_code == 404
        assert photo(who, 2) == 404
    assert "секрет" not in user(1)("GET", f"/groups/{gid}").text + user(1)("GET", "/groups").text
    assert user(1)("POST", f"/groups/{gid}/draw").status_code == 200
    seen = {}
    for n in (1, 2, 3, 4):
        r = user(n)("GET", path(gid, f"/recipient?recipient_user_id={user(n).id}"))
        assert set(r.json()) == {"recipient_name", "group_name", "items", "dont_gift", "sizes", "address"}
        seen[n] = int(r.json()["items"][0]["title"].split("-")[1])
        assert seen[n] != n and "секрет" not in user(n)("GET", f"/groups/{gid}").text
    assert sorted(seen.values()) == [1, 2, 3, 4]
    for who in (1, 2, 3, 4):
        for owner in (1, 2, 3, 4):
            assert photo(who, owner) == (200 if owner in (who, seen[who]) else 404)
    # Санта видит последнюю версию
    owner = seen[1]
    assert user(owner)("PATCH", path(gid, f"/me/items/{ids[owner]}"), json={"title": "новое"}).status_code == 200
    assert user(1)("GET", path(gid, "/recipient")).json()["items"][0]["title"] == "новое"

@pytest.mark.parametrize("change", ["UPDATE groups SET exchange_date=?", "UPDATE groups SET status='COMPLETED', exchange_date=?",
                                    "UPDATE groups SET status='CANCELLED', exchange_date=?"])
def test_read_only(user, change):
    gid, _ = group(user, 3)
    item = add(user, 1, gid).json()["id"]
    sql(change, (day(0) if "status" not in change else day(9),))
    assert add(user, 1, gid, title="ещё").status_code == 409
    assert user(1)("PATCH", path(gid), json={"dont_gift": "x"}).status_code == 409
    assert user(1)("PATCH", path(gid, f"/me/items/{item}"), json={"title": "x"}).status_code == 409
    assert user(1)("DELETE", path(gid, f"/me/items/{item}")).status_code == 409
    w = user(1)("GET", path(gid)).json()
    assert w["editable"] is False and len(w["items"]) == 1

def test_day_before_exchange_is_editable(user):
    gid, _ = group(user, 3)
    user(1)("POST", f"/groups/{gid}/draw")
    sql("UPDATE groups SET exchange_date=?", (day(1),))
    assert add(user, 1, gid).status_code == 201

def test_access_errors(user, client):
    gid, _ = group(user, 2)
    assert client.get(f"/api/groups/{gid}/wishlist/me").status_code == 401
    for tail in ("/me", "/recipient"):
        assert user(9)("GET", path(gid, tail)).status_code == 404
    assert add(user, 9, gid).status_code == 404
    assert user(1)("GET", path("bad-id")).status_code == 422
    assert user(1)("DELETE", path(gid, "/me/items/bad")).status_code == 422
    item = add(user, 2, gid).json()["id"]
    user(2)("DELETE", f"/groups/{gid}/membership/me")
    assert user(2)("GET", path(gid)).status_code == 404 and sql("SELECT * FROM wishlist_items") == []

def test_old_wishes_are_migrated(user, monkeypatch, tmp_path):
    from app import db
    real = db.MIGRATIONS
    old = tmp_path / "m"; old.mkdir()
    for f in sorted(real.glob("00[1235]*.sql")):
        (old / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(db, "MIGRATIONS", old)
    gid, _ = group(user, 2)
    uid = user(2).id
    sql("UPDATE group_members SET stoplist='духи' WHERE user_id=?", (uid,))
    sql("INSERT INTO wishes(group_id,user_id,title,note,link,more_links) VALUES(?,?,'Плед','тёплый','https://a.kz','https://b.kz')", (gid, uid))
    monkeypatch.setattr(db, "MIGRATIONS", real)
    db._ready.clear()
    w = user(2)("GET", path(gid)).json()
    assert w["dont_gift"] == "духи" and w["items"][0]["title"] == "Плед" and w["items"][0]["extra_links"] == ["https://b.kz"]
