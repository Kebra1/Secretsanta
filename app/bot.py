"""Минимальный бот: отвечает на /start кнопкой Mini App и шлёт уведомления."""
import asyncio, os
from urllib.parse import quote
import httpx

def send(token, chat_id, text, markup=None):
    try:
        body = {"chat_id": chat_id, "text": text, **({"reply_markup": markup} if markup else {})}
        httpx.post(f"https://api.telegram.org/bot{token}/sendMessage", json=body, timeout=10)
    except httpx.HTTPError:
        pass  # уведомление не должно ломать основной сценарий

async def poll():
    token, url, offset = os.environ["BOT_TOKEN"], os.getenv("WEBAPP_URL", ""), 0
    async with httpx.AsyncClient(timeout=40) as c:
        while True:
            try:
                r = (await c.get(f"https://api.telegram.org/bot{token}/getUpdates", params={"offset": offset, "timeout": 30})).json()
                if not r.get("ok"):
                    await asyncio.sleep(5)
                for up in r.get("result", []):
                    offset = up["update_id"] + 1
                    msg = up.get("message") or {}
                    parts = msg.get("text", "").split(maxsplit=1)
                    if parts and parts[0] == "/start" and url:
                        link = url + (f"?join={quote(parts[1])}" if len(parts) > 1 else "")
                        markup = {"inline_keyboard": [[{"text": "🎄 Открыть Тайного Санту", "web_app": {"url": link}}]]}
                        await asyncio.to_thread(send, token, msg["chat"]["id"], "Хо-хо-хо! Готовы к обмену подарками?", markup)
            except (httpx.HTTPError, ValueError):
                await asyncio.sleep(5)
