"""Минимальный бот: отвечает на /start кнопкой Mini App и шлёт уведомления."""
import asyncio, hashlib, os
from urllib.parse import quote
import httpx

def api(method, body):
    try:
        return httpx.post(f"https://api.telegram.org/bot{os.environ['BOT_TOKEN']}/{method}", json=body, timeout=10)
    except Exception as e:  # сбой Telegram не должен ломать приложение
        print("telegram:", method, type(e).__name__)  # без текста: в нём может быть токен
        return None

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
        left, _, right = os.environ["BOT_TOKEN"].partition(":")
        # только форма токена, без самого значения: помогает найти ошибку копирования
        print(f"telegram: token check digits={left.isdigit()} id_len={len(left)} colon={bool(_)} secret_len={len(right)}")
        r = api("setWebhook", {"url": url.rstrip("/") + "/api/tg", "secret_token": webhook_secret()})
        if r is not None:
            print("telegram: setWebhook", r.status_code)
        # постоянная кнопка «Открыть» рядом с полем ввода: запускает мини-апп без /start
        api("setChatMenuButton", {"menu_button": {"type": "web_app", "text": "Открыть", "web_app": {"url": url}}})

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
