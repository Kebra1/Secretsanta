"""Минимальный бот: отвечает на /start кнопкой Mini App и шлёт уведомления."""
import asyncio, hashlib, os, time
from urllib.parse import quote
import httpx
from .db import connect
from .i18n import code_lang, text, user_lang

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

WEBHOOK_TTL = 3600  # раз в час настраиваем заново: если webhook кто-то сбросил, он вернётся сам

def set_webhook():
    """Vercel запускает много копий сервера: Telegram дёргаем не при каждом запуске, а по отметке в базе."""
    url = webapp_url()
    if not (os.getenv("BOT_TOKEN") and url and os.getenv("VERCEL_ENV") == "production"):
        return
    mark = hashlib.sha256(f"{url}|{webhook_secret()}".encode()).hexdigest()
    try:
        con = connect()
        try:
            row = con.execute("SELECT value FROM app_state WHERE key='webhook'").fetchone()
        finally:
            con.close()
        saved, _, at = (row["value"] if row else "").partition(":")
        if saved == mark and time.time() - float(at or 0) < WEBHOOK_TTL:
            return
    except Exception as e:  # без отметки просто настраиваем, как раньше
        print("telegram: webhook state", type(e).__name__)
    r = api("setWebhook", {"url": url.rstrip("/") + "/api/tg", "secret_token": webhook_secret()})
    if r is None:
        return
    print("telegram: setWebhook", r.status_code)
    if r.status_code != 200:
        return
    # постоянная кнопка «Открыть» рядом с полем ввода: запускает мини-апп без /start
    api("setChatMenuButton", {"menu_button": {"type": "web_app", "text": "Qūpia Santa", "web_app": {"url": url}}})
    try:
        con = connect()
        try:
            con.execute("INSERT INTO app_state(key,value) VALUES('webhook',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                        (f"{mark}:{int(time.time())}",))
            con.commit()
        finally:
            con.close()
    except Exception as e:
        print("telegram: webhook state", type(e).__name__)

def handle(update):
    msg = update.get("message") or {}
    parts = msg.get("text", "").split(maxsplit=1)
    url = webapp_url()
    if parts and parts[0] == "/start" and url:
        link = url + (f"?join={quote(parts[1])}" if len(parts) > 1 else "")
        lang = bot_lang(msg.get("from") or {})
        markup = {"inline_keyboard": [[{"text": text("open_app", lang), "web_app": {"url": link}}]]}
        send(os.environ["BOT_TOKEN"], msg["chat"]["id"], text("start", lang), markup)

def bot_lang(sender) -> str:
    """Язык, выбранный в приложении, а если человек ещё не заходил, язык его Telegram."""
    try:
        con = connect()
        try:
            row = con.execute("SELECT lang,language_code FROM users WHERE telegram_id=?", (sender.get("id"),)).fetchone()
        finally:
            con.close()
        if row:
            return user_lang(row)
    except Exception as e:
        print("telegram: lang", type(e).__name__)
    return code_lang(sender.get("language_code"))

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
