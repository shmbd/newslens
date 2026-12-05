"""Cloudflare D1 storage helpers for NewsLens BD (articles, refresh_runs, dynamic sources)."""

from __future__ import annotations

from typing import Any

try:
    from .clustering import compute_event_key
    from .crawler import CrawledArticle, utc_now_iso
    from .sources import DEFAULT_SOURCES, NewsSource
except ImportError:
    from clustering import compute_event_key
    from crawler import CrawledArticle, utc_now_iso
    from sources import DEFAULT_SOURCES, NewsSource


CREATE_SOURCES_TABLE_SQL = """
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
)
"""

CREATE_SOURCES_IDX_1 = (
    "CREATE INDEX IF NOT EXISTS idx_sources_enabled_checked "
    "ON sources (enabled, deleted, last_checked_at ASC)"
)
CREATE_SOURCES_IDX_2 = "CREATE INDEX IF NOT EXISTS idx_sources_language ON sources (language)"


def _to_py(value: Any) -> Any:
    if value is None:
        return None
    if hasattr(value, "to_py"):
        return value.to_py()
    return value


def _extract_rows(result: Any) -> list[dict[str, Any]]:
    data = _to_py(result)
    if isinstance(data, dict):
        rows = data.get("results") or []
    elif hasattr(result, "results"):
        rows = _to_py(result.results) or []
    else:
        rows = data or []
    return [dict(row) for row in rows if isinstance(row, dict)]


async def ensure_sources_table(db: Any) -> None:
    """Ensure the D1 `sources` table exists and contains the default Bangladeshi catalog.

    Uses plain multi-row `prepare().bind().run()` calls (no `db.batch` / Pyodide proxy
    lists) so seeding works reliably in Cloudflare Python Workers.
    """
    if db is None:
        return

    needs_seed = False
    try:
        row = _to_py(await db.prepare("SELECT COUNT(*) AS cnt FROM sources WHERE is_custom = 0").first())
        existing_builtins = int(row.get("cnt", 0)) if isinstance(row, dict) else 0
        if existing_builtins < len(DEFAULT_SOURCES):
            needs_seed = True
    except Exception:
        await db.prepare(CREATE_SOURCES_TABLE_SQL).run()
        await db.prepare(CREATE_SOURCES_IDX_1).run()
        await db.prepare(CREATE_SOURCES_IDX_2).run()
        needs_seed = True

    if not needs_seed:
        return

    now_iso = utc_now_iso()
    # 9 bound params per row -> 10 rows per query = 90 params (safely under D1's 100-param limit)
    chunk_size = 10
    for idx in range(0, len(DEFAULT_SOURCES), chunk_size):
        batch = DEFAULT_SOURCES[idx : idx + chunk_size]
        placeholders = ", ".join("(?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?)" for _ in batch)
        sql = f"""
            INSERT OR IGNORE INTO sources (
                id, name, native_name, language, category,
                homepage_url, feed_url, enabled, is_custom, deleted, created_at
            ) VALUES {placeholders}
        """
        params: list[Any] = []
        for s in batch:
            params.extend(
                (
                    s.id,
                    s.name,
                    s.native_name,
                    s.language,
                    s.category,
                    s.homepage_url,
                    s.feed_url,
                    1 if s.enabled else 0,
                    now_iso,
                )
            )
        await db.prepare(sql).bind(*params).run()


async def list_sources_db(
    db: Any,
    include_disabled: bool = False,
    category: str | None = None,
    language: str | None = None,
) -> list[NewsSource]:
    if db is None:
        items = list(DEFAULT_SOURCES)
        if not include_disabled:
            items = [s for s in items if s.enabled]
        if category:
            items = [s for s in items if s.category.lower() == category.strip().lower()]
        if language and language.lower() in ("en", "bn"):
            items = [s for s in items if s.language == language.lower()]
        return items

    await ensure_sources_table(db)

    clauses = ["deleted = 0"]
    params: list[Any] = []
    if not include_disabled:
        clauses.append("enabled = 1")
    if category and category.strip():
        clauses.append("LOWER(category) = LOWER(?)")
        params.append(category.strip())
    if language and language.strip().lower() in ("en", "bn"):
        clauses.append("language = ?")
        params.append(language.strip().lower())

    sql = f"""
        SELECT id, name, native_name, language, category,
               homepage_url, feed_url, enabled, is_custom, last_checked_at, last_status
        FROM sources
        WHERE {' AND '.join(clauses)}
        ORDER BY is_custom DESC, enabled DESC, category ASC, name ASC
    """
    stmt = db.prepare(sql)
    if params:
        stmt = stmt.bind(*params)
    rows = _extract_rows(await stmt.all())
    return [NewsSource.from_row(row) for row in rows]


async def get_source_db(db: Any, source_id: str) -> NewsSource | None:
    if db is None:
        return next((s for s in DEFAULT_SOURCES if s.id == source_id), None)

    await ensure_sources_table(db)
    row = _to_py(
        await db.prepare(
            """
            SELECT id, name, native_name, language, category,
                   homepage_url, feed_url, enabled, is_custom, last_checked_at, last_status
            FROM sources
            WHERE id = ? AND deleted = 0
            LIMIT 1
            """
        )
        .bind(source_id)
        .first()
    )
    return NewsSource.from_row(dict(row)) if isinstance(row, dict) else None


async def list_sources_for_refresh(
    db: Any,
    max_sources: int = 18,
    source_id: str | None = None,
) -> list[NewsSource]:
    """Select either one specific source or the least-recently-checked batch of enabled sources."""
    if db is None:
        if source_id:
            found = next((s for s in DEFAULT_SOURCES if s.id == source_id), None)
            return [found] if found else []
        return list(DEFAULT_SOURCES)[:max_sources]

    await ensure_sources_table(db)

    if source_id:
        source = await get_source_db(db, source_id)
        return [source] if source else []

    rows = _extract_rows(
        await db.prepare(
            """
            SELECT id, name, native_name, language, category,
                   homepage_url, feed_url, enabled, is_custom, last_checked_at, last_status
            FROM sources
            WHERE deleted = 0 AND enabled = 1
            ORDER BY COALESCE(last_checked_at, '') ASC, is_custom DESC, id ASC
            LIMIT ?
            """
        )
        .bind(max(1, min(int(max_sources), 24)))
        .all()
    )
    return [NewsSource.from_row(row) for row in rows]


async def create_source_db(db: Any, source: NewsSource) -> NewsSource:
    if db is None:
        return source

    await ensure_sources_table(db)
    now_iso = utc_now_iso()
    await db.prepare(
        """
        INSERT INTO sources (
            id, name, native_name, language, category,
            homepage_url, feed_url, enabled, is_custom, deleted, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, 0, ?)
        ON CONFLICT(id) DO UPDATE SET
            name = excluded.name,
            native_name = excluded.native_name,
            language = excluded.language,
            category = excluded.category,
            homepage_url = excluded.homepage_url,
            feed_url = excluded.feed_url,
            enabled = excluded.enabled,
            deleted = 0
        """
    ).bind(
        source.id,
        source.name,
        source.native_name,
        source.language,
        source.category,
        source.homepage_url,
        source.feed_url,
        1 if source.enabled else 0,
        now_iso,
    ).run()
    created = await get_source_db(db, source.id)
    return created or source


async def update_source_db(db: Any, source_id: str, updates: dict[str, Any]) -> NewsSource | None:
    if db is None:
        return None

    await ensure_sources_table(db)
    existing = await get_source_db(db, source_id)
    if existing is None:
        return None

    allowed_fields = ("name", "native_name", "language", "category", "homepage_url", "feed_url", "enabled")
    set_clauses: list[str] = []
    params: list[Any] = []
    for field in allowed_fields:
        if field in updates and updates[field] is not None:
            set_clauses.append(f"{field} = ?")
            val = updates[field]
            if field == "enabled":
                val = 1 if bool(val) else 0
            params.append(val)

    if set_clauses:
        params.append(source_id)
        await db.prepare(
            f"UPDATE sources SET {', '.join(set_clauses)} WHERE id = ? AND deleted = 0"
        ).bind(*params).run()

    return await get_source_db(db, source_id)


async def delete_source_db(db: Any, source_id: str) -> bool:
    if db is None:
        return False

    await ensure_sources_table(db)
    existing = await get_source_db(db, source_id)
    if existing is None:
        return False

    if existing.is_custom:
        await db.prepare("DELETE FROM sources WHERE id = ?").bind(source_id).run()
    else:
        await db.prepare(
            "UPDATE sources SET deleted = 1, enabled = 0 WHERE id = ?"
        ).bind(source_id).run()
    return True


async def mark_sources_checked(db: Any, statuses: list[tuple[str, str, str]]) -> None:
    """Update (source_id, checked_at, status_text) in D1."""
    if db is None or not statuses:
        return
    sql = "UPDATE sources SET last_checked_at = ?, last_status = ? WHERE id = ?"
    for source_id, checked_at, status_text in statuses:
        await db.prepare(sql).bind(checked_at, status_text[:180], source_id).run()


async def upsert_articles(db: Any, articles: list[CrawledArticle]) -> int:
    """Insert or update crawled articles in Cloudflare D1 using multi-row SQL upserts."""
    if db is None or not articles:
        return 0

    # 13 bound params per article -> 7 rows per query = 91 params (under D1's 100-param limit)
    chunk_size = 7
    for idx in range(0, len(articles), chunk_size):
        batch = articles[idx : idx + chunk_size]
        placeholders = ", ".join("(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)" for _ in batch)
        sql = f"""
            INSERT INTO articles (
                id, source_id, source_name, source_language, category,
                title, url, published_at, fetched_at, excerpt, body_text, image_url, event_key
            ) VALUES {placeholders}
            ON CONFLICT(url) DO UPDATE SET
                source_name = excluded.source_name,
                category = excluded.category,
                title = excluded.title,
                published_at = COALESCE(excluded.published_at, articles.published_at),
                fetched_at = excluded.fetched_at,
                excerpt = CASE WHEN length(excluded.excerpt) > length(articles.excerpt) THEN excluded.excerpt ELSE articles.excerpt END,
                body_text = CASE WHEN length(excluded.body_text) > length(articles.body_text) THEN excluded.body_text ELSE articles.body_text END,
                image_url = COALESCE(excluded.image_url, articles.image_url),
                event_key = excluded.event_key
        """
        params: list[Any] = []
        for article in batch:
            event_key = article.event_key or compute_event_key(article.title)
            params.extend(
                (
                    article.id,
                    article.source_id,
                    article.source_name,
                    article.source_language,
                    article.category,
                    article.title,
                    article.url,
                    article.published_at,
                    article.fetched_at,
                    article.excerpt,
                    article.body_text,
                    article.image_url,
                    event_key,
                )
            )
        await db.prepare(sql).bind(*params).run()

    return len(articles)


async def list_recent_articles(
    db: Any,
    limit: int = 180,
    source_id: str | None = None,
    language: str | None = None,
) -> list[dict[str, Any]]:
    """Fetch recent articles from D1 with optional source/language filters."""
    if db is None:
        return []

    clauses: list[str] = []
    params: list[Any] = []

    if source_id and source_id.strip():
        clauses.append("source_id = ?")
        params.append(source_id.strip())

    if language and language.strip().lower() in ("en", "bn"):
        clauses.append("source_language = ?")
        params.append(language.strip().lower())

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"""
        SELECT id, source_id, source_name, source_language, category,
               title, url, published_at, fetched_at, excerpt, body_text, image_url, event_key
        FROM articles
        {where_sql}
        ORDER BY COALESCE(published_at, fetched_at) DESC
        LIMIT ?
    """
    params.append(max(1, min(int(limit), 500)))

    result = await db.prepare(sql).bind(*params).all()
    return _extract_rows(result)


CREATE_PUBLISHED_STORIES_SQL = """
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
)
"""

CREATE_PUBLISHED_IDX_1 = (
    "CREATE INDEX IF NOT EXISTS idx_published_stories_rank "
    "ON published_stories (importance_score DESC, published_at DESC)"
)
CREATE_PUBLISHED_IDX_2 = (
    "CREATE INDEX IF NOT EXISTS idx_published_stories_scope "
    "ON published_stories (scope, published_at DESC)"
)

CREATE_EDITORIAL_LOGS_SQL = """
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
)
"""

CREATE_EDITORIAL_LOGS_IDX = (
    "CREATE INDEX IF NOT EXISTS idx_editorial_logs_created ON editorial_logs (created_at DESC)"
)


async def ensure_newsroom_tables(db: Any) -> None:
    """Ensure published_stories and editorial_logs tables exist in D1 (zero manual SQL)."""
    if db is None:
        return
    try:
        await db.prepare("SELECT 1 FROM published_stories LIMIT 1").first()
        await db.prepare("SELECT 1 FROM editorial_logs LIMIT 1").first()
        return
    except Exception:
        pass
    await db.prepare(CREATE_PUBLISHED_STORIES_SQL).run()
    await db.prepare(CREATE_PUBLISHED_IDX_1).run()
    await db.prepare(CREATE_PUBLISHED_IDX_2).run()
    await db.prepare(CREATE_EDITORIAL_LOGS_SQL).run()
    await db.prepare(CREATE_EDITORIAL_LOGS_IDX).run()


def _deserialize_story(row: dict[str, Any]) -> dict[str, Any]:
    import json

    key_points: list[str] = []
    source_articles: list[dict[str, Any]] = []
    try:
        parsed_kp = json.loads(str(row.get("key_points_json") or "[]"))
        if isinstance(parsed_kp, list):
            key_points = [str(x) for x in parsed_kp]
    except Exception:
        pass
    try:
        parsed_arts = json.loads(str(row.get("source_articles_json") or "[]"))
        if isinstance(parsed_arts, list):
            source_articles = [dict(x) for x in parsed_arts if isinstance(x, dict)]
    except Exception:
        pass

    return {
        "id": str(row.get("id") or ""),
        "event_key": str(row.get("event_key") or ""),
        "scope": str(row.get("scope") or "national"),
        "category": str(row.get("category") or "জাতীয়"),
        "priority_tier": str(row.get("priority_tier") or "brief"),
        "importance_score": int(row.get("importance_score") or 0),
        "headline_bn": str(row.get("headline_bn") or ""),
        "lead_bn": str(row.get("lead_bn") or ""),
        "body_bn": str(row.get("body_bn") or ""),
        "key_points_bn": key_points,
        "source_analysis_bn": str(row.get("source_analysis_bn") or ""),
        "editor_verdict": str(row.get("editor_verdict") or "published"),
        "editor_notes_bn": str(row.get("editor_notes_bn") or ""),
        "generation_mode": str(row.get("generation_mode") or "workers_ai"),
        "journalist_model": str(row.get("journalist_model") or ""),
        "editor_model": str(row.get("editor_model") or ""),
        "source_count": int(row.get("source_count") or 1),
        "sources_hash": str(row.get("sources_hash") or ""),
        "image_url": row.get("image_url"),
        "published_at": str(row.get("published_at") or ""),
        "updated_at": str(row.get("updated_at") or ""),
        "articles": source_articles,
    }


async def get_published_story_by_event_key(db: Any, event_key: str) -> dict[str, Any] | None:
    if db is None:
        return None
    await ensure_newsroom_tables(db)
    row = _to_py(
        await db.prepare("SELECT * FROM published_stories WHERE event_key = ? LIMIT 1")
        .bind(event_key)
        .first()
    )
    return _deserialize_story(dict(row)) if isinstance(row, dict) else None


async def get_published_story_by_id(db: Any, story_id: str) -> dict[str, Any] | None:
    if db is None:
        return None
    await ensure_newsroom_tables(db)
    row = _to_py(
        await db.prepare("SELECT * FROM published_stories WHERE id = ? LIMIT 1")
        .bind(story_id)
        .first()
    )
    return _deserialize_story(dict(row)) if isinstance(row, dict) else None


async def upsert_published_story(db: Any, story: dict[str, Any]) -> None:
    if db is None:
        return
    await ensure_newsroom_tables(db)
    await db.prepare(
        """
        INSERT INTO published_stories (
            id, event_key, scope, category, priority_tier, importance_score,
            headline_bn, lead_bn, body_bn, key_points_json, source_analysis_bn,
            editor_verdict, editor_notes_bn, generation_mode, journalist_model, editor_model,
            source_count, sources_hash, source_articles_json, image_url, published_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(event_key) DO UPDATE SET
            scope = excluded.scope,
            category = excluded.category,
            priority_tier = excluded.priority_tier,
            importance_score = excluded.importance_score,
            headline_bn = excluded.headline_bn,
            lead_bn = excluded.lead_bn,
            body_bn = excluded.body_bn,
            key_points_json = excluded.key_points_json,
            source_analysis_bn = excluded.source_analysis_bn,
            editor_verdict = excluded.editor_verdict,
            editor_notes_bn = excluded.editor_notes_bn,
            generation_mode = excluded.generation_mode,
            journalist_model = excluded.journalist_model,
            editor_model = excluded.editor_model,
            source_count = excluded.source_count,
            sources_hash = excluded.sources_hash,
            source_articles_json = excluded.source_articles_json,
            image_url = COALESCE(excluded.image_url, published_stories.image_url),
            updated_at = excluded.updated_at
        """
    ).bind(
        story["id"],
        story["event_key"],
        story["scope"],
        story["category"],
        story["priority_tier"],
        int(story["importance_score"]),
        story["headline_bn"],
        story["lead_bn"],
        story["body_bn"],
        story["key_points_json"],
        story["source_analysis_bn"],
        story["editor_verdict"],
        story["editor_notes_bn"],
        story["generation_mode"],
        story["journalist_model"],
        story["editor_model"],
        int(story["source_count"]),
        story["sources_hash"],
        story["source_articles_json"],
        story.get("image_url"),
        story["published_at"],
        story["updated_at"],
    ).run()


async def list_published_stories(
    db: Any,
    limit: int = 30,
    scope: str | None = None,
    category: str | None = None,
    query: str | None = None,
) -> list[dict[str, Any]]:
    if db is None:
        return []
    await ensure_newsroom_tables(db)

    clauses: list[str] = []
    params: list[Any] = []

    if scope and scope.strip().lower() in ("national", "global"):
        clauses.append("scope = ?")
        params.append(scope.strip().lower())
    if category and category.strip() and category.strip() != "সব":
        clauses.append("category = ?")
        params.append(category.strip())
    if query and query.strip():
        like = f"%{query.strip()}%"
        clauses.append("(headline_bn LIKE ? OR lead_bn LIKE ? OR body_bn LIKE ?)")
        params.extend((like, like, like))

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"""
        SELECT * FROM published_stories
        {where_sql}
        ORDER BY substr(published_at, 1, 10) DESC,
                 CASE priority_tier WHEN 'breaking' THEN 3 WHEN 'lead' THEN 2 ELSE 1 END DESC,
                 importance_score DESC,
                 published_at DESC
        LIMIT ?
    """
    params.append(max(1, min(int(limit), 100)))
    rows = _extract_rows(await db.prepare(sql).bind(*params).all())
    return [_deserialize_story(r) for r in rows]


async def record_editorial_log(
    db: Any,
    event_key: str,
    candidate_title: str,
    scope: str,
    importance_score: int,
    source_count: int,
    decision: str,
    reason_bn: str,
    story_id: str | None = None,
) -> None:
    if db is None:
        return
    await ensure_newsroom_tables(db)
    await db.prepare(
        """
        INSERT INTO editorial_logs (
            event_key, candidate_title, scope, importance_score,
            source_count, decision, reason_bn, story_id, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
    ).bind(
        event_key,
        candidate_title[:200],
        scope,
        int(importance_score),
        int(source_count),
        decision,
        reason_bn[:260],
        story_id,
        utc_now_iso(),
    ).run()


async def list_editorial_logs(db: Any, limit: int = 30) -> list[dict[str, Any]]:
    if db is None:
        return []
    await ensure_newsroom_tables(db)
    rows = _extract_rows(
        await db.prepare(
            """
            SELECT id, event_key, candidate_title, scope, importance_score,
                   source_count, decision, reason_bn, story_id, created_at
            FROM editorial_logs
            ORDER BY id DESC
            LIMIT ?
            """
        )
        .bind(max(1, min(int(limit), 100)))
        .all()
    )
    return rows


async def prune_old_records(db: Any, retention_days: int = 14) -> dict[str, int]:
    """Prune stale articles/logs and normalize any historical future-dated article timestamps."""
    if db is None:
        return {"pruned": 0}
    from datetime import datetime, timedelta, timezone

    now_dt = datetime.now(timezone.utc)
    cutoff_articles = (now_dt - timedelta(days=max(3, retention_days))).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    cutoff_stories = (now_dt - timedelta(days=max(14, retention_days * 2))).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    future_limit = (now_dt + timedelta(minutes=10)).replace(microsecond=0).isoformat().replace("+00:00", "Z")

    # Repair any previously stored articles whose published_at was >10 min in the future
    await db.prepare(
        "UPDATE articles SET published_at = fetched_at WHERE published_at > ?"
    ).bind(future_limit).run()

    await db.prepare("DELETE FROM articles WHERE fetched_at < ?").bind(cutoff_articles).run()
    await db.prepare(
        "DELETE FROM refresh_runs WHERE id NOT IN (SELECT id FROM refresh_runs ORDER BY id DESC LIMIT 200)"
    ).run()

    try:
        await ensure_newsroom_tables(db)
        await db.prepare("DELETE FROM published_stories WHERE updated_at < ?").bind(cutoff_stories).run()
        await db.prepare(
            "DELETE FROM editorial_logs WHERE id NOT IN (SELECT id FROM editorial_logs ORDER BY id DESC LIMIT 300)"
        ).run()
    except Exception:
        pass

    return {"retention_days": retention_days}


async def get_health_stats(db: Any) -> dict[str, Any]:
    """Return article counts, source counts, published edition count, and latest refresh_run metadata."""
    if db is None:
        return {
            "database": "unconfigured",
            "article_count": 0,
            "active_sources": 0,
            "configured_sources": len(DEFAULT_SOURCES),
            "published_stories": 0,
            "last_refresh": None,
        }

    await ensure_sources_table(db)
    await ensure_newsroom_tables(db)

    count_row = _to_py(
        await db.prepare(
            "SELECT COUNT(*) AS article_count, COUNT(DISTINCT source_id) AS active_sources FROM articles"
        ).first()
    )
    article_count = int(count_row.get("article_count", 0)) if isinstance(count_row, dict) else 0
    active_sources = int(count_row.get("active_sources", 0)) if isinstance(count_row, dict) else 0

    src_row = _to_py(
        await db.prepare(
            "SELECT COUNT(*) AS configured_sources FROM sources WHERE deleted = 0 AND enabled = 1"
        ).first()
    )
    configured_sources = int(src_row.get("configured_sources", 0)) if isinstance(src_row, dict) else 0

    pub_row = _to_py(
        await db.prepare("SELECT COUNT(*) AS published_stories FROM published_stories").first()
    )
    published_stories = int(pub_row.get("published_stories", 0)) if isinstance(pub_row, dict) else 0

    last_refresh_row = _to_py(
        await db.prepare(
            """
            SELECT id, trigger_type, started_at, finished_at, status,
                   sources_checked, articles_fetched, articles_upserted, error_summary
            FROM refresh_runs
            ORDER BY id DESC
            LIMIT 1
            """
        ).first()
    )

    last_refresh = dict(last_refresh_row) if isinstance(last_refresh_row, dict) else None
    return {
        "database": "ok",
        "article_count": article_count,
        "active_sources": active_sources,
        "configured_sources": configured_sources,
        "published_stories": published_stories,
        "last_refresh": last_refresh,
    }


async def record_refresh_run(
    db: Any,
    trigger_type: str,
    started_at: str,
    finished_at: str,
    status: str,
    sources_checked: int,
    articles_fetched: int,
    articles_upserted: int,
    error_summary: str | None = None,
) -> None:
    if db is None:
        return
    await db.prepare(
        """
        INSERT INTO refresh_runs (
            trigger_type, started_at, finished_at, status,
            sources_checked, articles_fetched, articles_upserted, error_summary
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """
    ).bind(
        trigger_type,
        started_at,
        finished_at,
        status,
        sources_checked,
        articles_fetched,
        articles_upserted,
        error_summary,
    ).run()
