CREATE TABLE wishlists(
  id UUID PRIMARY KEY, group_id UUID NOT NULL, user_id UUID NOT NULL,
  dont_gift TEXT NOT NULL DEFAULT '' CHECK (length(dont_gift) <= 1000), sizes VARCHAR(100) NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL, updated_at TIMESTAMPTZ NOT NULL, UNIQUE(group_id, user_id),
  FOREIGN KEY(group_id, user_id) REFERENCES group_members(group_id, user_id) ON DELETE CASCADE);
CREATE INDEX wishlists_user ON wishlists(user_id);
CREATE TABLE wishlist_items(
  id UUID PRIMARY KEY, wishlist_id UUID NOT NULL REFERENCES wishlists(id) ON DELETE CASCADE,
  title VARCHAR(150) NOT NULL, comment VARCHAR(500) NOT NULL DEFAULT '', url TEXT NOT NULL DEFAULT '', extra_links TEXT NOT NULL DEFAULT '',
  photo TEXT, position INTEGER NOT NULL CHECK (position >= 0), created_at TIMESTAMPTZ NOT NULL, updated_at TIMESTAMPTZ NOT NULL);
CREATE INDEX wishlist_items_list ON wishlist_items(wishlist_id, position)
