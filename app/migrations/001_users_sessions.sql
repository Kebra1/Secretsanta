CREATE TABLE users(
  id UUID PRIMARY KEY, telegram_id BIGINT NOT NULL UNIQUE,
  first_name VARCHAR(100) NOT NULL, last_name VARCHAR(100), username VARCHAR(100), photo_url TEXT, language_code VARCHAR(20),
  display_name VARCHAR(150) NOT NULL, custom_avatar TEXT,
  created_at TIMESTAMPTZ NOT NULL, updated_at TIMESTAMPTZ NOT NULL, last_login_at TIMESTAMPTZ);
CREATE TABLE sessions(
  token_hash VARCHAR(64) PRIMARY KEY, user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE, expires_at BIGINT NOT NULL);
CREATE INDEX sessions_user ON sessions(user_id);
CREATE TABLE rate_hits(bucket VARCHAR(120) NOT NULL, window_start BIGINT NOT NULL, hits INTEGER NOT NULL, PRIMARY KEY(bucket, window_start));
