-- NewsLens BD dynamic news sources table
-- Allows adding, enabling, disabling, and removing Bangladeshi newspapers via API/UI
-- without redeploying the Worker, and supports rotating Cron refreshes within Workers limits.

CREATE TABLE IF NOT EXISTS sources (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    native_name TEXT NOT NULL DEFAULT '',
    language TEXT NOT NULL DEFAULT 'bn',
    category TEXT NOT NULL DEFAULT 'National',
    homepage_url TEXT NOT NULL,
    feed_url TEXT NOT NULL UNIQUE,
    enabled INTEGER NOT NULL DEFAULT 1,
    is_custom INTEGER NOT NULL DEFAULT 0,
    deleted INTEGER NOT NULL DEFAULT 0,
    last_checked_at TEXT,
    last_status TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_sources_enabled_checked ON sources (enabled, deleted, last_checked_at ASC);
CREATE INDEX IF NOT EXISTS idx_sources_language ON sources (language);
