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


async def get_health_stats(db: Any) -> dict[str, Any]:
    """Return article counts, source counts, and latest refresh_run metadata from D1."""
    if db is None:
        return {
            "database": "unconfigured",
            "article_count": 0,
            "active_sources": 0,
            "configured_sources": len(DEFAULT_SOURCES),
            "last_refresh": None,
        }

    await ensure_sources_table(db)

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
