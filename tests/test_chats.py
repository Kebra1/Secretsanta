"""Общий чат группы и непрочитанные сообщения."""
from conftest import group, sql

def news(user, n):
    return user(n)("GET", "/notifications").json()

def test_group_chat_members_only(user):
    gid, _ = group(user, 3)  # чат работает и до жеребьёвки
    assert user(2)("POST", f"/groups/{gid}/chat/group", json={"text": "Всем привет"}).status_code == 200
    seen = user(3)("GET", f"/groups/{gid}/chat/group").json()
    assert [(m["text"], m["mine"]) for m in seen] == [("Всем привет", False)] and seen[0]["name"]
    assert "user_id" not in seen[0]
    assert user(9)("GET", f"/groups/{gid}/chat/group").status_code == 404
    assert user(9)("POST", f"/groups/{gid}/chat/group", json={"text": "x"}).status_code == 404
    assert user(2)("POST", f"/groups/{gid}/chat/group", json={"text": "   "}).status_code == 422
    assert news(user, 9) == []

def test_unread_cleared_only_when_seen(user):
    gid, _ = group(user, 3)
    user(2)("POST", f"/groups/{gid}/chat/group", json={"text": "раз"})
    assert news(user, 2) == []
    item = news(user, 1)[0]
    assert (item["group_id"], item["channel"], item["count"], item["group_name"]) == (gid, "group", 1, "Офис")
    user(1)("GET", f"/groups/{gid}/chat/group")  # предзагрузка не считается прочтением
    assert user(1)("GET", f"/groups/{gid}").json()["unread"]["group"] == 1
    user(1)("GET", f"/groups/{gid}/chat/group?seen=1")
    assert news(user, 1) == [] and news(user, 3)[0]["count"] == 1

def test_santa_stays_anonymous_in_notifications(user):
    gid, _ = group(user, 3)
    user(1)("POST", f"/groups/{gid}/draw")
    assert user(1)("POST", f"/groups/{gid}/chat/recipient", json={"text": "какой размер?"}).status_code == 200
    receiver = next(n for n in (2, 3) if news(user, n))
    items = news(user, receiver)
    assert items[0]["channel"] == "santa" and items[0]["from"] == "Ваш Qūpia Santa"
    assert user(1).id not in str(items)
    assert news(user, 5 - receiver) == []
    user(receiver)("GET", f"/groups/{gid}/chat/santa?seen=1")
    assert news(user, receiver) == []
    user(receiver)("POST", f"/groups/{gid}/chat/santa", json={"text": "M"})
    assert news(user, 1)[0]["channel"] == "recipient"

def test_leaving_and_deleting_removes_group_messages(user):
    gid, _ = group(user, 3)
    user(2)("POST", f"/groups/{gid}/chat/group", json={"text": "пока"})
    user(1)("GET", f"/groups/{gid}/chat/group?seen=1")
    assert user(2)("DELETE", f"/groups/{gid}/membership/me").status_code == 200
    assert sql("SELECT * FROM group_messages") == []
    assert user(1)("DELETE", f"/groups/{gid}").status_code == 200
    assert sql("SELECT * FROM chat_reads") == []

def test_one_telegram_push_until_read_and_names_group(user, monkeypatch):
    gid, _ = group(user, 2)
    sent = []
    monkeypatch.setenv("BOT_TOKEN", "123456:TEST-ONLY-token-not-a-real-bot-xxxxxxx")
    monkeypatch.setattr("app.deps.send", lambda token, chat, text: sent.append(text))
    for text in ("a", "b"):
        user(2)("POST", f"/groups/{gid}/chat/group", json={"text": text})
    assert len(sent) == 1 and "«Офис»" in sent[0]

def test_read_ticks(user):
    gid, _ = group(user, 3)
    user(1)("POST", f"/groups/{gid}/draw")
    user(1)("POST", f"/groups/{gid}/chat/recipient", json={"text": "привет"})
    mine = lambda: user(1)("GET", f"/groups/{gid}/chat/recipient").json()[0]["read"]
    assert mine() is False
    receiver = next(n for n in (2, 3) if news(user, n))
    user(receiver)("GET", f"/groups/{gid}/chat/santa")  # предзагрузка не ставит вторую галочку
    assert mine() is False
    got = user(receiver)("GET", f"/groups/{gid}/chat/santa?seen=1").json()
    assert mine() is True and "read" not in got[0]

def test_group_ticks_need_everyone(user):
    gid, _ = group(user, 3)
    user(1)("POST", f"/groups/{gid}/chat/group", json={"text": "всем"})
    mine = lambda: user(1)("GET", f"/groups/{gid}/chat/group").json()[0]["read"]
    user(2)("GET", f"/groups/{gid}/chat/group?seen=1")
    assert mine() is False
    user(3)("GET", f"/groups/{gid}/chat/group?seen=1")
    assert mine() is True
