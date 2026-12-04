# Тайный Санта — Telegram Mini App
FastAPI + SQLite, фронт без сборки.

## Локальный запуск
    pip install -r requirements.txt
    DEV_AUTH=1 uvicorn app.main:app --reload
Откройте http://127.0.0.1:8000/?dev=1 (другие участники: ?dev=2, ?dev=3).

## Тесты
    python -m pytest

## Продакшен
Задайте BOT_TOKEN в переменных окружения. DEV_AUTH не задавайте.
База SQLite должна лежать на постоянном диске (DB_PATH).

## Ещё не сделано
Автожеребьёвка по дате, напоминание о вручении, смена имени и аватара, раскрытие пар, ИИ-подсказка, KZ/EN, деплой.
