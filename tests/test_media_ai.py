import httpx
from conftest import group, sql

PHOTO = "data:image/jpeg;base64," + "A" * 120_000

def test_photo_and_links_access(user):
    gid, _ = group(user, 4)
    r = user(2)("POST", f"/groups/{gid}/wishes", json={"title": "Кружка", "photo": PHOTO, "links": ["https://a.kz/1", "https://b.kz/2"]})
    assert r.status_code == 200, r.text
    item = user(2)("GET", f"/groups/{gid}").json()["my_wishlist"]["items"][0]
    assert item["has_photo"] and item["links"] == ["https://a.kz/1", "https://b.kz/2"] and "photo" not in item
    path = f"/wishes/{item['id']}/photo"
    assert user(2)("GET", path).json()["photo"] == PHOTO
    assert all(user(n)("GET", path).status_code == 404 for n in (1, 3, 4, 9))
    user(1)("POST", f"/groups/{gid}/draw")
    codes = [user(n)("GET", path).status_code for n in (1, 3, 4, 9)]
    assert codes.count(200) == 1 and codes[-1] == 404

def test_bad_media(user):
    gid, _ = group(user, 1)
    for bad in ({"photo": "data:image/svg+xml;base64,AAAA"}, {"links": ["javascript:alert(1)"]}, {"links": ["https://a.kz"] * 4},
                {"photo": "data:image/jpeg;base64," + "A" * 170_000}):
        assert user(1)("POST", f"/groups/{gid}/wishes", json={"title": "x", **bad}).status_code == 422

def test_ai(user, monkeypatch):
    gid, _ = group(user, 3)
    ask = lambda n, mode: user(n)("POST", f"/groups/{gid}/ai", json={"mode": mode, "text": "кофе"})
    assert ask(1, "wish").status_code == 503  # ключа нет
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    seen = []
    def fake(url, **kw):
        seen.append((url, kw))
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "**1.** Чай"}]}}]}, request=httpx.Request("POST", url))
    monkeypatch.setattr("app.ai.httpx.post", fake)
    assert ask(1, "gift").status_code == 409
    for n in (1, 2, 3):
        user(n)("POST", f"/groups/{gid}/wishes", json={"title": f"желание-{n}"})
    user(1)("POST", f"/groups/{gid}/draw")
    assert ask(1, "gift").json()["answer"] == "1. Чай"
    url, kw = seen[-1]
    prompt = kw["json"]["contents"][0]["parts"][0]["text"]
    recipient = user(1)("GET", f"/groups/{gid}").json()["recipient"]
    assert recipient["wishlist"]["items"][0]["title"] in prompt and "желание-1" not in prompt
    assert recipient["name"] not in prompt and "test-key" not in url
    assert ask(9, "wish").status_code == 404

def test_ai_failure_is_safe(user, monkeypatch):
    gid, _ = group(user, 1)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    def boom(url, **kw):
        raise httpx.ConnectError("secret test-key")
    monkeypatch.setattr("app.ai.httpx.post", boom)
    r = user(1)("POST", f"/groups/{gid}/ai", json={"mode": "wish"})
    assert r.status_code == 502 and "test-key" not in r.text
