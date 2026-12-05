import httpx, pytest
from fastapi import HTTPException
from app import ai

class Reply:
    def __init__(self, status, text=""):
        self.status_code, self.text = status, text
    def raise_for_status(self):
        pass
    def json(self):
        return {"candidates": [{"content": {"parts": [{"text": self.text}]}}]}

def fake(monkeypatch, *replies):
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    queue, models = list(replies), []
    def post(url, **_):
        models.append(url.split("/models/")[1].split(":")[0])
        reply = queue.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply
    monkeypatch.setattr(ai.httpx, "post", post)
    return models

def test_timeout_falls_back_to_second_model(monkeypatch):
    models = fake(monkeypatch, httpx.ReadTimeout("slow"), Reply(200, "ответ"))
    assert ai.ask_gemini("x") == "ответ"
    assert models == list(ai.MODELS)

def test_error_when_every_model_fails(monkeypatch):
    fake(monkeypatch, Reply(429), Reply(429))
    with pytest.raises(HTTPException) as e:
        ai.ask_gemini("x")
    assert e.value.status_code == 429
