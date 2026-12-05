-- NewsLens BD AI Newsroom schema
-- Stores AI Journalist + AI Editor verified Bangla news stories and editorial audit logs.

CREATE TABLE IF NOT EXISTS published_stories (
    id TEXT PRIMARY KEY,
    event_key TEXT NOT NULL UNIQUE,
    scope TEXT NOT NULL DEFAULT 'national',
    category TEXT NOT NULL DEFAULT 'জাতীয়',
    priority_tier TEXT NOT NULL DEFAULT 'brief',
    importance_score INTEGER NOT NULL DEFAULT 60,
    headline_bn TEXT NOT NULL,
    lead_bn TEXT NOT NULL DEFAULT '',
    body_bn TEXT NOT NULL DEFAULT '',
    key_points_json TEXT NOT NULL DEFAULT '[]',
    source_analysis_bn TEXT NOT NULL DEFAULT '',
    editor_verdict TEXT NOT NULL DEFAULT 'published',
    editor_notes_bn TEXT NOT NULL DEFAULT '',
    generation_mode TEXT NOT NULL DEFAULT 'workers_ai',
    journalist_model TEXT NOT NULL DEFAULT '',
    editor_model TEXT NOT NULL DEFAULT '',
    source_count INTEGER NOT NULL DEFAULT 1,
    sources_hash TEXT NOT NULL DEFAULT '',
    source_articles_json TEXT NOT NULL DEFAULT '[]',
    image_url TEXT,
    published_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_published_stories_rank
    ON published_stories (importance_score DESC, published_at DESC);
CREATE INDEX IF NOT EXISTS idx_published_stories_scope
    ON published_stories (scope, published_at DESC);
CREATE INDEX IF NOT EXISTS idx_published_stories_updated
    ON published_stories (updated_at DESC);

CREATE TABLE IF NOT EXISTS editorial_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_key TEXT NOT NULL,
    candidate_title TEXT NOT NULL,
    scope TEXT NOT NULL DEFAULT 'low_priority',
    importance_score INTEGER NOT NULL DEFAULT 0,
    source_count INTEGER NOT NULL DEFAULT 1,
    decision TEXT NOT NULL,
    reason_bn TEXT NOT NULL DEFAULT '',
    story_id TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_editorial_logs_created ON editorial_logs (created_at DESC);
