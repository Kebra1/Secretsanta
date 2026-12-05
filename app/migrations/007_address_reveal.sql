ALTER TABLE wishlists ADD COLUMN address VARCHAR(300) NOT NULL DEFAULT '';
ALTER TABLE pairs ADD COLUMN reveal_choice INTEGER;
ALTER TABLE pairs ADD COLUMN santa_seen INTEGER NOT NULL DEFAULT 0;
UPDATE pairs SET reveal_choice=1 WHERE group_id IN (SELECT id FROM groups WHERE revealed=1)
