import os

# при вставке в панели хостинга в значения часто попадают пробелы и переносы строк
for _key in ("BOT_TOKEN", "BOT_USERNAME", "CRON_SECRET", "WEBAPP_URL", "DATABASE_URL"):
    if _key in os.environ:
        os.environ[_key] = os.environ[_key].strip()
if "BOT_USERNAME" in os.environ:
    os.environ["BOT_USERNAME"] = os.environ["BOT_USERNAME"].lstrip("@")
