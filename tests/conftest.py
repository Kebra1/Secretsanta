import pytest

@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for k in ("DATABASE_URL", "POSTGRES_URL", "VERCEL", "BOT_TOKEN", "CRON_SECRET"):
        if k != "DATABASE_URL" or not __import__("os").getenv("TEST_PG"):
            monkeypatch.delenv(k, raising=False)
    url = __import__("os").getenv("TEST_PG")
    if url:
        import psycopg
        with psycopg.connect(url, autocommit=True) as c:
            c.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public")
        monkeypatch.setenv("DATABASE_URL", url)
        from app import db
        db._ready.clear()
