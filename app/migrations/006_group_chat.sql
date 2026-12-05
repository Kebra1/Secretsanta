CREATE TABLE group_messages(
  id BIGSERIAL PRIMARY KEY, group_id UUID NOT NULL, user_id UUID NOT NULL, text VARCHAR(1000) NOT NULL, at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY(group_id, user_id) REFERENCES group_members(group_id, user_id) ON DELETE CASCADE);
CREATE INDEX group_messages_group ON group_messages(group_id, id);
CREATE TABLE chat_reads(
  group_id UUID NOT NULL, user_id UUID NOT NULL, channel VARCHAR(10) NOT NULL, last_id BIGINT NOT NULL,
  PRIMARY KEY(group_id, user_id, channel),
  FOREIGN KEY(group_id, user_id) REFERENCES group_members(group_id, user_id) ON DELETE CASCADE)
