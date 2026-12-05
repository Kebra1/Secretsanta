from concurrent.futures import ThreadPoolExecutor
import pytest
from conftest import body, day, group, sql
from app.db import connect, new_id

def test_create(user):
    gid, token = group(user, 1, name="  Семья   🤠 ")
    g = user(1)("GET", f"/groups/{gid}").json()
    assert (g["name"], g["status"], g["role"], g["participants"], g["budget_min"]) == ("Семья 🤠", "OPEN", "OWNER", 1, "5000")
    row = sql("SELECT * FROM group_invitations")[0]
    assert token not in str(row) and gid not in token and len(token) >= 40

@pytest.mark.parametrize("bad", [{"name": "   "}, {"name": "x" * 101}, {"budget_min": "0"}, {"budget_min": "10", "budget_max": "5"},
                                 {"currency": "RUB"}, {"draw_date": "2020-01-01"}, {"exchange_date": "2020-01-01"}, {"owner_id": "x"}])
def test_create_invalid(user, bad):
    assert user(1)("POST", "/groups", json=body(**bad)).status_code == 422
    assert sql("SELECT * FROM groups") == []

def test_create_rolls_back(user, monkeypatch):
    def boom(*a):
        raise RuntimeError("x")
    monkeypatch.setattr("app.groups.create_invitation", boom)
    assert user(1)("POST", "/groups", json=body()).status_code == 503
    assert sql("SELECT * FROM groups") == [] and sql("SELECT * FROM group_members") == []

def test_listing_is_private(user):
    a, _ = group(user, 3, name="A")
    user(1)("POST", "/groups", json=body(name="B"))
    user(9)("POST", "/groups", json=body(name="Чужая"))
    mine = {g["name"]: g for g in user(1)("GET", "/groups").json()}
    assert set(mine) == {"A", "B"} and mine["A"]["participants"] == 3 and mine["B"]["status"] == "OPEN"
    assert [g["name"] for g in user(2)("GET", "/groups").json()] == ["A"]
    assert user(9)("GET", f"/groups/{a}").status_code == 404
    assert user(1)("GET", "/groups/not-a-uuid").status_code == 422

def test_invitation_preview_join_idempotent(user):
    gid, token = group(user, 2)
    p = user(3)("GET", f"/invitations/{token}").json()
    assert p["group"]["participants"] == 2 and "members" not in p["group"] and "id" not in p["group"]
    assert user(3)("POST", f"/invitations/{token}/join", json={"user_id": user(4).id}).json()["group_id"] == gid
    assert user(3)("POST", f"/invitations/{token}/join").json()["already_member"]
    assert user(3)("GET", f"/invitations/{token}").json() == {"already_member": True, "group_id": gid}
    assert user(4)("GET", f"/groups/{gid}").status_code == 404
    assert user(3)("GET", "/invitations/wrong").status_code == 404

def test_revoke_regenerate_expire(user, monkeypatch):
    gid, old = group(user, 2)
    assert user(1)("GET", f"/groups/{gid}/invitations/current").json()["url"].endswith(old)
    for method, path in (("GET", "/invitations/current"), ("POST", "/invitations"), ("DELETE", "/invitations/current")):
        assert user(9)(method, f"/groups/{gid}{path}").status_code == 404
    new = user(1)("POST", f"/groups/{gid}/invitations").json()["url"].split("invite_")[1]
    assert user(3)("POST", f"/invitations/{old}/join").status_code == 410
    assert user(3)("GET", f"/invitations/{new}").status_code == 200
    sql("UPDATE group_invitations SET expires_at=1 WHERE revoked_at IS NULL")
    assert user(3)("POST", f"/invitations/{new}/join").status_code == 410
    user(1)("DELETE", f"/groups/{gid}/invitations/current")
    assert user(1)("GET", f"/groups/{gid}/invitations/current").json()["url"] is None

def test_link_format(user, monkeypatch):
    monkeypatch.setenv("BOT_USERNAME", "some_bot")
    gid, _ = group(user, 1)
    url = lambda: user(1)("POST", f"/groups/{gid}/invitations").json()["url"]
    assert url().startswith("https://t.me/some_bot?start=invite_")
    monkeypatch.setenv("TELEGRAM_APP_NAME", "app")
    assert url().startswith("https://t.me/some_bot/app?startapp=invite_")

def test_cancel(user):
    gid, token = group(user, 2)
    assert user(2)("POST", f"/groups/{gid}/cancel").status_code == 403
    assert user(1)("POST", f"/groups/{gid}/cancel").status_code == 200
    assert user(3)("POST", f"/invitations/{token}/join").status_code in (409, 410)
    assert user(1)("POST", f"/groups/{gid}/invitations").status_code == 409
    assert user(1)("PATCH", f"/groups/{gid}", json={"name": "n"}).status_code == 409
    assert user(1)("POST", f"/groups/{gid}/draw").status_code == 409
    assert user(2)("GET", "/groups").json()[0]["status"] == "CANCELLED"

def test_permissions_before_draw(user):
    gid, token = group(user, 3)
    assert user(2)("PATCH", f"/groups/{gid}", json={"name": "x"}).status_code == 403
    assert user(1)("PATCH", f"/groups/{gid}", json={"name": "Новое", "budget_max": "20000"}).status_code == 200
    assert user(1)("PATCH", f"/groups/{gid}", json={"budget_min": "99999"}).status_code == 422
    assert user(2)("DELETE", f"/groups/{gid}/members/{user(3).id}").status_code == 403
    assert user(1)("DELETE", f"/groups/{gid}/members/{user(1).id}").status_code == 409
    assert user(1)("DELETE", f"/groups/{gid}/membership/me").status_code == 409
    assert user(2)("DELETE", f"/groups/{gid}/membership/me").status_code == 200
    assert user(2)("GET", "/groups").json() == []
    assert user(1)("DELETE", f"/groups/{gid}/members/{user(3).id}").status_code == 200
    assert user(3)("GET", f"/groups/{gid}").status_code == 404
    assert user(1)("GET", f"/groups/{gid}").json()["participants"] == 1

def test_locked_after_draw(user):
    gid, token = group(user, 4)
    assert user(1)("POST", f"/groups/{gid}/draw").status_code == 200
    assert user(5)("POST", f"/invitations/{token}/join").status_code == 409
    assert user(2)("DELETE", f"/groups/{gid}/membership/me").status_code == 409
    assert user(1)("DELETE", f"/groups/{gid}/members/{user(2).id}").status_code == 409
    for change in ({"budget_max": "1000000"}, {"currency": "USD"}, {"draw_date": day(6)}):
        assert user(1)("PATCH", f"/groups/{gid}", json=change).status_code == 409
    # форма присылает и неизменённые поля
    assert user(1)("PATCH", f"/groups/{gid}", json={"name": "Z", "budget_min": "5000", "exchange_date": day(30)}).status_code == 200

def test_unauthenticated(client):
    for method, path in (("GET", "/groups"), ("POST", "/groups"), ("GET", "/invitations/x"), ("POST", "/invitations/x/join")):
        assert client.request(method, "/api" + path, json=body()).status_code == 401

def test_concurrent_join(user):
    gid, token = group(user, 1)
    u = user(2)
    with ThreadPoolExecutor(6) as pool:
        codes = list(pool.map(lambda _: u("POST", f"/invitations/{token}/join").status_code, range(8)))
    assert set(codes) == {200}
    assert len(sql("SELECT * FROM group_members")) == 2

def test_database_constraints(user):
    gid, _ = group(user, 1)
    insert = "INSERT INTO group_members(id,group_id,user_id,role,joined_at) VALUES(?,?,?,'MEMBER','2026-01-01')"
    with pytest.raises(Exception):
        sql(insert, (new_id(), gid, user(1).id))
    with pytest.raises(Exception):
        sql(insert, (new_id(), new_id(), user(1).id))

@pytest.mark.parametrize("cancel", [False, True])
def test_delete_group(user, cancel):
    gid, token = group(user, 3)
    user(2)("POST", f"/groups/{gid}/wishlist/me/items", json={"title": "x"})
    if cancel:
        user(1)("POST", f"/groups/{gid}/cancel")
    assert user(2)("DELETE", f"/groups/{gid}").status_code == 403
    assert user(9)("DELETE", f"/groups/{gid}").status_code == 404
    assert user(1)("DELETE", f"/groups/{gid}").status_code == 200
    assert user(2)("GET", "/groups").json() == []
    assert user(4)("GET", f"/invitations/{token}").status_code == 404
    for t in ("groups", "group_members", "group_invitations", "wishlists", "wishlist_items"):
        assert sql(f"SELECT * FROM {t}") == []

def test_owner_deletes_after_draw_and_everyone_is_told(user, monkeypatch):
    gid, _ = group(user, 3)
    user(1)("POST", f"/groups/{gid}/draw")
    user(1)("POST", f"/groups/{gid}/chat/recipient", json={"text": "хо"})
    assert user(1)("GET", f"/groups/{gid}").json()["can_delete"] is True
    assert user(2)("GET", f"/groups/{gid}").json()["can_delete"] is False
    sent = []
    monkeypatch.setenv("BOT_TOKEN", "123456:TEST-ONLY-token-not-a-real-bot-xxxxxxx")
    monkeypatch.setattr("app.deps.send", lambda token, chat, text: sent.append(text))
    assert user(2)("DELETE", f"/groups/{gid}").status_code == 403
    assert user(1)("DELETE", f"/groups/{gid}").status_code == 200
    assert sql("SELECT * FROM pairs") == [] and sql("SELECT * FROM messages") == []
    assert len(sent) == 2 and all("«Офис»" in t for t in sent)

def test_archive_is_personal_and_mutes_chat_pings(user, monkeypatch):
    gid, _ = group(user, 3)
    assert user(2)("POST", f"/groups/{gid}/archive", json={"archived": True}).json()["archived"] is True
    assert user(2)("GET", "/groups").json()[0]["archived"] is True
    assert user(1)("GET", "/groups").json()[0]["archived"] is False   # у других без изменений
    assert user(2)("GET", f"/groups/{gid}").json()["archived"] is True
    assert user(9)("POST", f"/groups/{gid}/archive", json={"archived": True}).status_code == 404
    sent = []
    monkeypatch.setenv("BOT_TOKEN", "123456:TEST-ONLY-token-not-a-real-bot-xxxxxxx")
    monkeypatch.setattr("app.deps.send", lambda token, chat, text: sent.append(chat))
    user(1)("POST", f"/groups/{gid}/chat/group", json={"text": "привет"})
    assert sent == [3]                                                   # участник 2 в архиве: без уведомления
    news = user(2)("GET", "/notifications").json()
    assert news and news[0]["archived"] is True
    user(2)("POST", f"/groups/{gid}/archive", json={"archived": False})
    assert user(2)("GET", "/groups").json()[0]["archived"] is False

def test_language_choice_drives_bot_messages(user, monkeypatch):
    gid, _ = group(user, 3)
    assert user(2)("GET", "/auth/me").json()["user"]["lang"] == "ru"
    assert user(2)("PUT", "/me/lang", json={"lang": "kk"}).status_code == 200
    assert user(3)("PUT", "/me/lang", json={"lang": "en"}).status_code == 200
    assert user(3)("PUT", "/me/lang", json={"lang": "de"}).status_code == 422
    me = user(2)("GET", "/auth/me").json()["user"]
    assert me["lang"] == "kk" and me["lang_chosen"] is True
    sent = {}
    monkeypatch.setenv("BOT_TOKEN", "123456:TEST-ONLY-token-not-a-real-bot-xxxxxxx")
    monkeypatch.setattr("app.deps.send", lambda token, chat, text: sent.setdefault(chat, text))
    user(1)("POST", f"/groups/{gid}/draw")
    assert "жеребе тартылды" in sent[2] and "the draw is done" in sent[3] and "жеребьёвка прошла" in sent[1]
