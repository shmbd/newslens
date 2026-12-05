"""Cloudflare D1 storage helpers for NewsLens BD."""

from __future__ import annotations

from typing import Any

try:
    from .clustering import compute_event_key
    from .crawler import CrawledArticle
except ImportError:
    from clustering import compute_event_key
    from crawler import CrawledArticle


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


async def upsert_articles(db: Any, articles: list[CrawledArticle]) -> int:
    """Insert or update crawled articles in Cloudflare D1."""
    if db is None or not articles:
        return 0

    sql = """
        INSERT INTO articles (
            id, source_id, source_name, source_language, category,
            title, url, published_at, fetched_at, excerpt, body_text, image_url, event_key
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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

    statements = []
    for article in articles:
        event_key = article.event_key or compute_event_key(article.title)
        statements.append(
            db.prepare(sql).bind(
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

    if hasattr(db, "batch"):
        for idx in range(0, len(statements), 25):
            chunk: Any = statements[idx : idx + 25]
            try:
                from pyodide.ffi import to_js  # type: ignore

                chunk = to_js(chunk)
            except ImportError:
                pass
            await db.batch(chunk)
    else:
        for stmt in statements:
            await stmt.run()

    return len(statements)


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
    """Return article counts and latest refresh_run metadata from D1."""
    if db is None:
        return {
            "database": "unconfigured",
            "article_count": 0,
            "active_sources": 0,
            "last_refresh": None,
        }

    count_row = _to_py(
        await db.prepare(
            "SELECT COUNT(*) AS article_count, COUNT(DISTINCT source_id) AS active_sources FROM articles"
        ).first()
    )
    article_count = int(count_row.get("article_count", 0)) if isinstance(count_row, dict) else 0
    active_sources = int(count_row.get("active_sources", 0)) if isinstance(count_row, dict) else 0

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
