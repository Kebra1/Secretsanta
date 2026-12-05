import mimetypes
import asyncio, os, secrets, time
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from . import ai, assignments, groups, invitations, santa, users, wishlists, chats
from .bot import poll, handle, set_webhook, webhook_secret
from .jobs import tick

MAX_BODY = 200_000

@asynccontextmanager
async def lifespan(_):
    async def scheduler():
        while True:
            try:
                await asyncio.to_thread(tick)
            except Exception as e:
                print("scheduler:", type(e).__name__)
            await asyncio.sleep(60)
    tasks = []
    if os.getenv("VERCEL"):
        await asyncio.to_thread(set_webhook)
    else:
        tasks.append(asyncio.create_task(scheduler()))
        if os.getenv("BOT_TOKEN"):
            tasks.append(asyncio.create_task(poll()))
    yield
    for t in tasks:
        t.cancel()

mimetypes.add_type("image/webp", ".webp")  # не везде известен системе
app = FastAPI(title="Qūpia Santa", lifespan=lifespan)

origins = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip() and o.strip() != "*"]
if origins:  # без списка кросс-доменные запросы запрещены
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["Authorization", "Content-Type"])

@app.middleware("http")
async def guard(request: Request, call_next):
    length = request.headers.get("content-length", "0")
    if not length.isdigit() or int(length) > MAX_BODY:
        return JSONResponse({"detail": "Слишком большой запрос"}, 413)
    try:
        response = await call_next(request)
    except Exception as e:
        print("error:", request.method, type(e).__name__)  # без URL и данных: в них бывают токены
        return JSONResponse({"detail": "Сервис временно недоступен, попробуйте ещё раз"}, 503)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    else:  # Telegram не должен держать старую версию приложения после обновления
        response.headers["Cache-Control"] = "no-cache"
    return response

@app.exception_handler(RequestValidationError)
async def invalid(_, __):
    return JSONResponse({"detail": "Проверьте заполненные поля"}, 422)  # без повтора присланных данных

_last_tick = 0.0

def lazy_tick():
    global _last_tick
    if time.monotonic() - _last_tick > 60:
        _last_tick = time.monotonic()
        tick()

@app.post("/api/tg")
def telegram_webhook(update: dict, x_telegram_bot_api_secret_token: str = Header("")):
    if not os.getenv("BOT_TOKEN") or not secrets.compare_digest(x_telegram_bot_api_secret_token.encode(), webhook_secret().encode()):
        raise HTTPException(403, "Нет доступа")
    handle(update)
    return {"ok": True}

@app.get("/api/cron")
def cron(authorization: str = Header("")):
    secret = os.getenv("CRON_SECRET", "")
    if not secret or not secrets.compare_digest(authorization.encode(), f"Bearer {secret}".encode()):
        raise HTTPException(403, "Нет доступа")
    tick()
    return {"ok": True}

@app.get("/api/ping")
def ping():
    lazy_tick()  # подстраховка: на бесплатном Vercel cron запускается раз в день
    return {"ok": True}

for module in (users, invitations, groups, santa, chats, ai, wishlists, assignments):
    app.include_router(module.router)

app.mount("/", StaticFiles(directory=Path(__file__).parent.parent / "static", html=True))
