from types import SimpleNamespace
from app import bot

def test_webhook_is_set_once_until_it_expires(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("POSTGRES_URL", raising=False)
    monkeypatch.setenv("DB_PATH", str(tmp_path / "w.db"))
    monkeypatch.setenv("BOT_TOKEN", "1:test")
    monkeypatch.setenv("VERCEL_ENV", "production")
    monkeypatch.setenv("WEBAPP_URL", "https://example.test")
    calls, status = [], [429]
    monkeypatch.setattr(bot, "api", lambda method, body: calls.append(method) or SimpleNamespace(status_code=status[0]))
    bot.set_webhook()                       # отказ Telegram не запоминается
    status[0] = 200
    bot.set_webhook()
    bot.set_webhook()                       # отметка свежая: Telegram не трогаем
    assert calls == ["setWebhook", "setWebhook", "setChatMenuButton"]
    monkeypatch.setenv("WEBAPP_URL", "https://other.test")
    bot.set_webhook()                       # адрес сменился
    now = bot.time.time()
    monkeypatch.setattr(bot.time, "time", lambda: now + bot.WEBHOOK_TTL + 1)
    bot.set_webhook()                       # отметка устарела
    assert calls.count("setWebhook") == 4
