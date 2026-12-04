DROP INDEX invitations_one_active;
CREATE UNIQUE INDEX invitations_one_active_per_user ON group_invitations(group_id, created_by) WHERE revoked_at IS NULL;
ALTER TABLE group_invitations ADD COLUMN single_use INTEGER NOT NULL DEFAULT 0;
CREATE TABLE personal_exclusions(
  group_id UUID NOT NULL, user_id UUID NOT NULL, other_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  PRIMARY KEY(group_id, user_id, other_id),
  FOREIGN KEY(group_id, user_id) REFERENCES group_members(group_id, user_id) ON DELETE CASCADE);
CREATE TABLE audit_log(id BIGSERIAL PRIMARY KEY, at TIMESTAMPTZ NOT NULL, action VARCHAR(40) NOT NULL, actor_id UUID, group_id UUID)
