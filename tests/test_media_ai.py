import httpx
from conftest import group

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
        user(n)("POST", f"/groups/{gid}/wishlist/me/items", json={"title": f"желание-{n}"})
    user(1)("POST", f"/groups/{gid}/draw")
    assert ask(1, "gift").json()["answer"] == "1. Чай"
    url, kw = seen[-1]
    prompt = kw["json"]["contents"][0]["parts"][0]["text"]
    recipient = user(1)("GET", f"/groups/{gid}/wishlist/recipient").json()
    assert recipient["items"][0]["title"] in prompt and "желание-1" not in prompt
    assert recipient["recipient_name"] not in prompt and "test-key" not in url
    assert ask(9, "wish").status_code == 404

def test_ai_failure_is_safe(user, monkeypatch):
    gid, _ = group(user, 1)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    def boom(url, **kw):
        raise httpx.ConnectError("secret test-key")
    monkeypatch.setattr("app.ai.httpx.post", boom)
    r = user(1)("POST", f"/groups/{gid}/ai", json={"mode": "wish"})
    assert r.status_code == 502 and "test-key" not in r.text

def test_ai_ideas_are_structured_and_trimmed(user, monkeypatch):
    import json
    gid, _ = group(user, 1)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    seen = {}
    reply = json.dumps([{"title": "Термокружка", "price": "6000 KZT", "why": "кофе", "url": "https://evil.test"}] * 9 + [{"title": ""}])
    def fake(url, **kw):
        seen.update(kw["json"])
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": reply}]}}]}, request=httpx.Request("POST", url))
    monkeypatch.setattr("app.ai.httpx.post", fake)
    r = user(1)("POST", f"/groups/{gid}/ai", json={"mode": "wish", "avoid": ["Книга"]}).json()
    assert len(r["ideas"]) == 5 and set(r["ideas"][0]) == {"title", "price", "why"} and r["answer"] == ""
    assert "Книга" in seen["contents"][0]["parts"][0]["text"] and seen["generationConfig"]["responseMimeType"] == "application/json"
    assert user(1)("POST", f"/groups/{gid}/ai", json={"mode": "wish", "avoid": ["x"] * 21}).status_code == 422
