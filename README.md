# Тайный Санта — Telegram Mini App
FastAPI, фронт без сборки. Локально SQLite, на Vercel Postgres.

## Локальный запуск
    pip install -r requirements.txt
    DEV_AUTH=1 uvicorn app.main:app --reload
Откройте http://127.0.0.1:8000/?dev=1 (другие участники: ?dev=2, ?dev=3).

## Тесты
    python -m pytest

## Деплой на Vercel
1. Add New → Project → импортировать этот репозиторий.
2. Storage → подключить Postgres (Neon). Появится DATABASE_URL.
3. Settings → Environment Variables: BOT_TOKEN, BOT_USERNAME (без @), CRON_SECRET (любая длинная случайная строка).
4. Redeploy. Webhook бота настраивается сам при запуске в production.

## Ещё не сделано
ИИ-подсказка подарка, KZ/EN, фото-благодарность дарителю.
