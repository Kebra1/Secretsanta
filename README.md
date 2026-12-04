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
GET/POST /api/groups, GET/PATCH/DELETE /api/groups/{id}, POST /api/groups/{id}/cancel,
DELETE /api/groups/{id}/membership/me, DELETE /api/groups/{id}/members/{user_id},
GET/DELETE /api/groups/{id}/invitations/current, POST /api/groups/{id}/invitations,
GET /api/invitations/{token}, POST /api/invitations/{token}/join.

Миграции лежат в app/migrations. Таблицы первой версии прототипа не удаляются, а переименовываются в legacy_*.

## Вишлист («Письмо Санте»)
У каждого участника отдельный вишлист в каждой группе: до 20 желаний (название, комментарий, ссылка, ещё 2 ссылки и фото),
поле «не дарить» (1000 знаков) и размеры. С даты вручения (UTC+5), а также в отменённых и завершённых группах только чтение.

API (все под /api/groups/{id}/wishlist): GET и PATCH /me, POST /me/items, PATCH и DELETE /me/items/{item_id},
PUT /me/order, GET /recipient, GET /items/{item_id}/photo.

Приватность (app/wishlist_service.py): чужой вишлист читает только назначенный даритель после жеребьёвки.
Организатор привилегий не имеет. В ответах про группы содержимого вишлистов нет.

Контракт с жеребьёвкой: таблица pairs(group_id, giver, receiver), не больше одной строки на дарителя и получателя,
группа в статусе DRAWN, GIFT_EXCHANGE или COMPLETED. Получателя сервер определяет только по `assigned_recipient()`.

## Безопасность жеребьёвки и права
- Своё назначение: GET /api/v1/assignments/me?groupId=… Адреса, отдающего чужие назначения, нет. Единственное исключение по ТЗ
  хакатона: раскрытие всех пар в день вручения после голоса большинства.
- Приглашения создают все участники (по одной активной ссылке на человека, можно одноразовую); организатор может отозвать любую:
  GET /api/groups/{id}/invitations, DELETE /api/groups/{id}/invitations/{invitation_id}.
- Исключения: организатор для любых пар; участник до 2 личных (POST/DELETE /api/groups/{id}/my-exclusions), их видит только он.
- Журнал событий в таблице audit_log, наружу не отдаётся.
- Названия ролей и статусов в коде: OWNER = организатор, MEMBER = участник, OPEN = WAITING.

### Известные ограничения
- Пары хранятся в базе открытым текстом: администратор базы может их увидеть. Анонимность обеспечивается приложением.
  Для защиты от администратора понадобится шифрование ключами участников: назначение читается только через
  `assigned_recipient()`, там его и можно добавить.
- Удаление аккаунта после жеребьёвки (требование ТЗ) меняет пары: цепочка склеивается или распределяется заново,
  затронутые участники получают уведомление.

## ИИ-помощник
Работает на Gemini: добавьте GEMINI_API_KEY в переменные окружения. В модель уходят желания, «не дарить», размеры, бюджет
и текст запроса, без имён и id. На бесплатном тарифе Google может использовать запросы для улучшения своих продуктов.
POST /api/groups/{id}/ai {mode: gift|wish, text}

## Ещё не сделано
KZ/EN, фото-благодарность дарителю.
