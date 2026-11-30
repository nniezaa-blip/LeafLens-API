-- Device push tokens registered by the mobile app.
CREATE TABLE IF NOT EXISTS user_push_tokens (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id TEXT NOT NULL,
  token TEXT NOT NULL UNIQUE,
  platform TEXT NOT NULL DEFAULT 'android',
  enabled INTEGER NOT NULL DEFAULT 1,
  created_at INTEGER NOT NULL DEFAULT (unixepoch()),
  updated_at INTEGER NOT NULL DEFAULT (unixepoch())
);
CREATE INDEX IF NOT EXISTS idx_user_push_tokens_user ON user_push_tokens(user_id);

-- Last alert sent per user and problem, used for the cooldown.
CREATE TABLE IF NOT EXISTS notification_state (
  user_id TEXT PRIMARY KEY,
  problem TEXT NOT NULL,
  last_sent_at INTEGER NOT NULL
);
