"""Минимальный бот: отвечает на /start кнопкой Mini App и шлёт уведомления."""
import asyncio, hashlib, os
from urllib.parse import quote
import httpx

def api(method, body):
    try:
        return httpx.post(f"https://api.telegram.org/bot{os.environ['BOT_TOKEN']}/{method}", json=body, timeout=10)
    except httpx.HTTPError:
        return None  # сбой Telegram не должен ломать основной сценарий

def send(token, chat_id, text, markup=None):
    api("sendMessage", {"chat_id": chat_id, "text": text, **({"reply_markup": markup} if markup else {})})

def webapp_url():
    host = os.getenv("VERCEL_PROJECT_PRODUCTION_URL")
    return os.getenv("WEBAPP_URL") or (f"https://{host}" if host else "")

def webhook_secret():
    return hashlib.sha256(("webhook:" + os.getenv("BOT_TOKEN", "")).encode()).hexdigest()

def set_webhook():
    url = webapp_url()
    if os.getenv("BOT_TOKEN") and url and os.getenv("VERCEL_ENV") == "production":
        api("setWebhook", {"url": url.rstrip("/") + "/api/tg", "secret_token": webhook_secret()})

def handle(update):
    msg = update.get("message") or {}
    parts = msg.get("text", "").split(maxsplit=1)
    url = webapp_url()
    if parts and parts[0] == "/start" and url:
        link = url + (f"?join={quote(parts[1])}" if len(parts) > 1 else "")
        markup = {"inline_keyboard": [[{"text": "🎄 Открыть Тайного Санту", "web_app": {"url": link}}]]}
        send(os.environ["BOT_TOKEN"], msg["chat"]["id"], "Хо-хо-хо! Готовы к обмену подарками?", markup)

async def poll():
    """Для локального запуска и обычного сервера (на Vercel используется webhook)."""
    token, offset = os.environ["BOT_TOKEN"], 0
    await asyncio.to_thread(api, "deleteWebhook", {})
    async with httpx.AsyncClient(timeout=40) as c:
        while True:
            try:
                r = (await c.get(f"https://api.telegram.org/bot{token}/getUpdates", params={"offset": offset, "timeout": 30})).json()
                if not r.get("ok"):
                    await asyncio.sleep(5)
                for up in r.get("result", []):
                    offset = up["update_id"] + 1
                    await asyncio.to_thread(handle, up)
            except (httpx.HTTPError, ValueError):
                await asyncio.sleep(5)
