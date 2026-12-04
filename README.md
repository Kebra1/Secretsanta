# Тайный Санта — Telegram Mini App
FastAPI, фронт на обычном JS без сборки. Локально SQLite, на Vercel Postgres.

## Локальный запуск
    pip install -r requirements.txt
    DEV_AUTH=1 uvicorn app.main:app --reload
Откройте http://127.0.0.1:8000/?dev=1 (другие участники: ?dev=2, ?dev=3). Режим разработки на Vercel не работает.

## Тесты
    python -m pytest
    TEST_PG=postgresql://user@host/testdb python -m pytest   # на Postgres, схема public будет очищена
Настоящий токен бота в тестах не используется.

## Настройка бота
1. @BotFather → /newbot, токен положить только в переменную окружения BOT_TOKEN.
2. Bot Settings → Configure Mini App → Enable, указать адрес приложения. Тогда приглашения имеют вид
   `t.me/бот?startapp=invite_…` и открывают приложение сразу. Без этого используется `?start=` (бот пришлёт кнопку).
3. Проверка: напишите боту /start и откройте приложение.

## Деплой на Vercel
1. Add New → Project → импортировать репозиторий.
2. Storage → Postgres (Neon), появится DATABASE_URL.
3. Settings → Environment Variables: BOT_TOKEN, BOT_USERNAME (без @), CRON_SECRET.
4. Redeploy. Webhook бота настраивается сам, миграции применяются при первом запросе.

## Вход и безопасность
- Сервер проверяет подпись `initData` (app/telegram_auth.py) и срок (по умолчанию 900 с).
- Выдаётся токен сессии: в базе только его хеш, на клиенте он живёт в памяти (не в localStorage и не в cookie:
  cookie ненадёжны во встроенном окне web.telegram.org).
- API: POST /api/auth/telegram, GET /api/auth/me, POST /api/auth/logout.
- Лимит частоты на вход и приглашения, лимит размера запроса, CORS закрыт по умолчанию.

## Группы и приглашения
GET/POST /api/groups, GET/PATCH /api/groups/{id}, POST /api/groups/{id}/cancel,
DELETE /api/groups/{id}/membership/me, DELETE /api/groups/{id}/members/{user_id},
GET/DELETE /api/groups/{id}/invitations/current, POST /api/groups/{id}/invitations,
GET /api/invitations/{token}, POST /api/invitations/{token}/join.

Миграции лежат в app/migrations. Таблицы первой версии прототипа не удаляются, а переименовываются в legacy_*.

## Письмо Санте и ИИ-помощник
- К желанию можно приложить фото (сжимается в браузере, хранится в базе) и до 3 ссылок. Фото видят только автор и его Санта.
- ИИ-помощник работает на Gemini: добавьте GEMINI_API_KEY в переменные окружения. В модель уходят желания, «не дарить»,
  размеры, бюджет и текст запроса, без имён и id. На бесплатном тарифе Google может использовать запросы для улучшения своих продуктов.
- POST /api/groups/{id}/ai {mode: gift|wish, text}, GET /api/wishes/{id}/photo

## Ещё не сделано
KZ/EN, фото-благодарность дарителю.
