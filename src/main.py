"""NewsLens BD Cloudflare Python Worker + FastAPI entrypoint (v0.4.0 AI Newsroom)."""

from __future__ import annotations

import asyncio
import hmac
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

try:
    from .clustering import cluster_articles_into_events
    from .crawler import (
        Fetcher,
        RobotsCache,
        crawl_source,
        default_http_fetch,
        discover_feed_url,
        is_safe_public_url,
        normalize_url,
        utc_now_iso,
    )
    from .newsroom.pipeline import run_newsroom_cycle
    from .sources import NewsSource, slugify_source_id
    from .storage import (
        create_source_db,
        delete_source_db,
        get_health_stats,
        get_published_story_by_id,
        get_source_db,
        list_editorial_logs,
        list_published_stories,
        list_recent_articles,
        list_sources_db,
        list_sources_for_refresh,
        mark_sources_checked,
        prune_old_records,
        record_refresh_run,
        update_source_db,
        upsert_articles,
    )
except ImportError:
    from clustering import cluster_articles_into_events
    from crawler import (
        Fetcher,
        RobotsCache,
        crawl_source,
        default_http_fetch,
        discover_feed_url,
        is_safe_public_url,
        normalize_url,
        utc_now_iso,
    )
    from newsroom.pipeline import run_newsroom_cycle
    from sources import NewsSource, slugify_source_id
    from storage import (
        create_source_db,
        delete_source_db,
        get_health_stats,
        get_published_story_by_id,
        get_source_db,
        list_editorial_logs,
        list_published_stories,
        list_recent_articles,
        list_sources_db,
        list_sources_for_refresh,
        mark_sources_checked,
        prune_old_records,
        record_refresh_run,
        update_source_db,
        upsert_articles,
    )

try:
    from workers import WorkerEntrypoint, asgi  # type: ignore
except ImportError:
    asgi = None

    class WorkerEntrypoint:  # type: ignore[no-redef]
        """Local fallback stub when running outside Cloudflare Workers runtime."""

        env: Any = None


APP_VERSION = "0.4.0"

app = FastAPI(
    title="NewsLens BD AI Newsroom API",
    version=APP_VERSION,
    description="Cloudflare Workers + D1 + Workers AI Newsroom (AI Journalist + AI Editor) for NewsLens BD.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


class CreateSourceRequest(BaseModel):
    id: str | None = Field(default=None, max_length=48)
    name: str = Field(..., min_length=2, max_length=100)
    native_name: str = Field(default="", max_length=100)
    language: str = Field(default="bn", pattern="^(en|bn)$")
    category: str = Field(default="National", min_length=2, max_length=40)
    homepage_url: str = Field(..., min_length=8, max_length=300)
    feed_url: str | None = Field(default=None, max_length=400)
    enabled: bool = True


class UpdateSourceRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    native_name: str | None = Field(default=None, max_length=100)
    language: str | None = Field(default=None, pattern="^(en|bn)$")
    category: str | None = Field(default=None, min_length=2, max_length=40)
    homepage_url: str | None = Field(default=None, min_length=8, max_length=300)
    feed_url: str | None = Field(default=None, min_length=8, max_length=400)
    enabled: bool | None = None


def _get_env(request: Request) -> Any:
    scope_env = request.scope.get("env")
    if scope_env is not None:
        return scope_env
    return getattr(app.state, "env", None)


def _get_env_str(env: Any, key: str, default: str = "") -> str:
    if env is None:
        return default
    if isinstance(env, dict):
        val = env.get(key, default)
    else:
        val = getattr(env, key, default)
    return default if val is None else str(val)


def _get_env_int(env: Any, key: str, default: int) -> int:
    raw = _get_env_str(env, key, str(default)).strip()
    try:
        return max(1, int(raw))
    except ValueError:
        return default


def _get_db(env: Any) -> Any:
    if env is None:
        return None
    if isinstance(env, dict):
        return env.get("DB")
    return getattr(env, "DB", None)


def _verify_admin_token(env: Any, x_refresh_token: str | None) -> None:
    expected_token = _get_env_str(env, "REFRESH_TOKEN", "").strip()
    if expected_token:
        provided = (x_refresh_token or "").strip()
        if not provided or not hmac.compare_digest(provided, expected_token):
            raise HTTPException(status_code=401, detail="Invalid or missing x-refresh-token")


async def run_refresh_pipeline(
    env: Any,
    trigger_type: str = "cron",
    fetcher: Fetcher = default_http_fetch,
    enrich_pages: bool = False,
    source_id: str | None = None,
    max_sources_override: int | None = None,
    run_newsroom: bool = False,
) -> dict[str, Any]:
    """Fetch feeds from a rotating batch of enabled publishers, persist to D1, and optionally run AI Newsroom."""
    db = _get_db(env)
    max_per_source = _get_env_int(env, "MAX_ARTICLES_PER_SOURCE", 8)
    max_sources = max_sources_override or _get_env_int(env, "MAX_SOURCES_PER_RUN", 18)
    retention_days = _get_env_int(env, "ARTICLE_RETENTION_DAYS", 14)
    started_at = utc_now_iso()

    sources = await list_sources_for_refresh(db=db, max_sources=max_sources, source_id=source_id)
    robots = RobotsCache(fetcher)

    results = await asyncio.gather(
        *(
            crawl_source(
                source=source,
                max_articles=max_per_source,
                fetcher=fetcher,
                robots=robots,
                enrich_pages=enrich_pages,
            )
            for source in sources
        ),
        return_exceptions=True,
    )

    all_articles = []
    errors: list[str] = []
    checked_statuses: list[tuple[str, str, str]] = []
    checked_at = utc_now_iso()

    for source, outcome in zip(sources, results):
        if isinstance(outcome, Exception):
            err_msg = f"{source.id}: {outcome}"
            errors.append(err_msg)
            checked_statuses.append((source.id, checked_at, f"error: {outcome}"))
            continue
        articles, err = outcome
        all_articles.extend(articles)
        if err:
            errors.append(err)
            checked_statuses.append((source.id, checked_at, err))
        else:
            checked_statuses.append((source.id, checked_at, f"ok: {len(articles)} articles"))

    upserted = 0
    status = "ok"
    try:
        if db is not None and all_articles:
            upserted = await upsert_articles(db, all_articles)
        if db is not None and checked_statuses:
            await mark_sources_checked(db, checked_statuses)
        if errors and all_articles:
            status = "partial"
        elif errors and not all_articles:
            status = "error"
    except Exception as exc:
        status = "error"
        errors.append(f"d1: {exc}")

    finished_at = utc_now_iso()
    error_summary = "; ".join(errors[:8]) if errors else None

    if db is not None:
        try:
            await record_refresh_run(
                db=db,
                trigger_type=trigger_type,
                started_at=started_at,
                finished_at=finished_at,
                status=status,
                sources_checked=len(sources),
                articles_fetched=len(all_articles),
                articles_upserted=upserted,
                error_summary=error_summary,
            )
        except Exception as exc:
            errors.append(f"refresh_runs: {exc}")

        if source_id is None:
            try:
                await prune_old_records(db=db, retention_days=retention_days)
            except Exception as exc:
                errors.append(f"prune: {exc}")

    newsroom_summary: dict[str, Any] | None = None
    if run_newsroom and db is not None:
        try:
            newsroom_summary = await run_newsroom_cycle(env=env, db=db)
        except Exception as exc:
            errors.append(f"newsroom: {exc}")

    return {
        "status": status,
        "trigger": trigger_type,
        "started_at": started_at,
        "finished_at": finished_at,
        "sources_checked": len(sources),
        "articles_fetched": len(all_articles),
        "articles_upserted": upserted,
        "errors": errors,
        "newsroom": newsroom_summary,
    }


@app.get("/")
async def service_info(request: Request) -> dict[str, Any]:
    env = _get_env(request)
    ai_enabled = _get_env_str(env, "AI_NEWSROOM_ENABLED", "true").lower() == "true"
    return {
        "service": "NewsLens BD AI Newsroom API",
        "version": APP_VERSION,
        "status": "ok",
        "output_language": "bn",
        "ai_newsroom_enabled": ai_enabled,
        "endpoints": [
            "GET /",
            "GET /api/health",
            "GET /api/edition",
            "GET /api/edition/{story_id}",
            "POST /api/newsroom/run",
            "GET /api/newsroom/logs",
            "GET /api/sources",
            "POST /api/sources",
            "PATCH /api/sources/{source_id}",
            "DELETE /api/sources/{source_id}",
            "GET /api/events?limit=30",
            "POST /api/refresh",
        ],
    }


@app.get("/api/health")
async def health(request: Request) -> dict[str, Any]:
    env = _get_env(request)
    db = _get_db(env)
    try:
        stats = await get_health_stats(db)
        return {
            "status": "ok" if stats["database"] == "ok" else "degraded",
            "version": APP_VERSION,
            "ai_newsroom_enabled": _get_env_str(env, "AI_NEWSROOM_ENABLED", "true").lower() == "true",
            **stats,
        }
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database health check failed: {exc}") from exc


@app.get("/api/edition")
async def edition_feed(
    request: Request,
    limit: int = Query(default=30, ge=1, le=100),
    scope: str | None = Query(default=None, description="Filter by scope: all, national, global"),
    category: str | None = Query(default=None, description="Filter by Bangla category"),
    q: str | None = Query(default=None, description="Search keyword"),
) -> dict[str, Any]:
    """Return AI Journalist + AI Editor approved Bangla news stories."""
    env = _get_env(request)
    db = _get_db(env)
    scope_filter = None if not scope or scope.lower() == "all" else scope.lower()
    stories = await list_published_stories(
        db=db,
        limit=limit,
        scope=scope_filter,
        category=category,
        query=q,
    )
    return {
        "generated_at": utc_now_iso(),
        "language": "bn",
        "count": len(stories),
        "stories": stories,
    }


@app.get("/api/edition/{story_id}")
async def edition_story_detail(story_id: str, request: Request) -> dict[str, Any]:
    env = _get_env(request)
    db = _get_db(env)
    story = await get_published_story_by_id(db, story_id)
    if story is None:
        raise HTTPException(status_code=404, detail=f"Story '{story_id}' not found")
    return {"story": story}


@app.post("/api/newsroom/run")
async def manual_newsroom_run(
    request: Request,
    max_stories: int = Query(default=4, ge=1, le=8),
    x_refresh_token: str | None = Header(default=None, alias="x-refresh-token"),
) -> dict[str, Any]:
    """Manually trigger the AI Journalist + AI Editor desk to evaluate & publish top Bangla stories."""
    env = _get_env(request)
    _verify_admin_token(env, x_refresh_token)
    db = _get_db(env)
    if db is None:
        raise HTTPException(status_code=503, detail="Database binding DB is not configured")
    return await run_newsroom_cycle(env=env, db=db, max_stories_override=max_stories)


@app.get("/api/newsroom/logs")
async def newsroom_logs(
    request: Request,
    limit: int = Query(default=30, ge=1, le=100),
) -> dict[str, Any]:
    env = _get_env(request)
    db = _get_db(env)
    logs = await list_editorial_logs(db=db, limit=limit)
    return {"count": len(logs), "logs": logs}


@app.get("/api/sources")
async def sources_list(
    request: Request,
    include_disabled: bool = Query(default=False),
    category: str | None = Query(default=None),
    language: str | None = Query(default=None),
) -> dict[str, Any]:
    env = _get_env(request)
    db = _get_db(env)
    sources = await list_sources_db(
        db=db,
        include_disabled=include_disabled,
        category=category,
        language=language,
    )
    return {
        "count": len(sources),
        "sources": [s.to_dict() for s in sources],
    }


@app.post("/api/sources", status_code=201)
async def create_source(
    request: Request,
    payload: CreateSourceRequest,
    x_refresh_token: str | None = Header(default=None, alias="x-refresh-token"),
) -> dict[str, Any]:
    env = _get_env(request)
    _verify_admin_token(env, x_refresh_token)
    db = _get_db(env)
    if db is None:
        raise HTTPException(status_code=503, detail="Database binding DB is not configured")

    homepage = normalize_url(payload.homepage_url)
    if not homepage or not is_safe_public_url(homepage):
        raise HTTPException(status_code=400, detail="homepage_url must be a valid public http(s) URL")

    fetcher = getattr(app.state, "fetcher", default_http_fetch)
    feed_url = (payload.feed_url or "").strip()

    if feed_url:
        feed_url = normalize_url(feed_url)
        if not feed_url or not is_safe_public_url(feed_url):
            raise HTTPException(status_code=400, detail="feed_url must be a valid public http(s) URL")
    else:
        discovered = await discover_feed_url(homepage, fetcher=fetcher)
        if not discovered:
            raise HTTPException(
                status_code=422,
                detail="Could not auto-discover a public RSS/Atom feed from homepage_url; please provide feed_url explicitly.",
            )
        feed_url = discovered

    source_id = slugify_source_id(payload.id or payload.name, homepage)
    if await get_source_db(db, source_id) is not None:
        raise HTTPException(status_code=409, detail=f"Source '{source_id}' already exists")

    new_source = NewsSource(
        id=source_id,
        name=payload.name.strip(),
        native_name=payload.native_name.strip(),
        language=payload.language,
        category=payload.category.strip(),
        homepage_url=homepage,
        feed_url=feed_url,
        enabled=payload.enabled,
        is_custom=True,
    )

    try:
        created = await create_source_db(db, new_source)
    except Exception as exc:
        raise HTTPException(status_code=409, detail=f"Could not save source (duplicate feed_url?): {exc}") from exc

    return {"status": "created", "source": created.to_dict()}


@app.patch("/api/sources/{source_id}")
async def update_source(
    source_id: str,
    request: Request,
    payload: UpdateSourceRequest,
    x_refresh_token: str | None = Header(default=None, alias="x-refresh-token"),
) -> dict[str, Any]:
    env = _get_env(request)
    _verify_admin_token(env, x_refresh_token)
    db = _get_db(env)
    if db is None:
        raise HTTPException(status_code=503, detail="Database binding DB is not configured")

    updates = payload.model_dump(exclude_none=True)
    if "homepage_url" in updates:
        clean = normalize_url(updates["homepage_url"])
        if not clean or not is_safe_public_url(clean):
            raise HTTPException(status_code=400, detail="homepage_url must be a valid public http(s) URL")
        updates["homepage_url"] = clean
    if "feed_url" in updates:
        clean = normalize_url(updates["feed_url"])
        if not clean or not is_safe_public_url(clean):
            raise HTTPException(status_code=400, detail="feed_url must be a valid public http(s) URL")
        updates["feed_url"] = clean

    updated = await update_source_db(db, source_id, updates)
    if updated is None:
        raise HTTPException(status_code=404, detail=f"Source '{source_id}' not found")
    return {"status": "updated", "source": updated.to_dict()}


@app.delete("/api/sources/{source_id}")
async def delete_source(
    source_id: str,
    request: Request,
    x_refresh_token: str | None = Header(default=None, alias="x-refresh-token"),
) -> dict[str, Any]:
    env = _get_env(request)
    _verify_admin_token(env, x_refresh_token)
    db = _get_db(env)
    if db is None:
        raise HTTPException(status_code=503, detail="Database binding DB is not configured")

    deleted = await delete_source_db(db, source_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Source '{source_id}' not found")
    return {"status": "deleted", "id": source_id}


@app.get("/api/events")
async def events_feed(
    request: Request,
    limit: int = Query(default=30, ge=1, le=100),
    language: str | None = Query(default=None, description="Filter by language: en, bn, or all"),
    source: str | None = Query(default=None, description="Filter by source_id"),
    q: str | None = Query(default=None, description="Search keyword"),
) -> dict[str, Any]:
    """Raw wire event feed (extractive clustering across all sources; AI quota reserved for /api/edition)."""
    env = _get_env(request)
    db = _get_db(env)

    lang_filter = None if not language or language.lower() == "all" else language.lower()
    raw_limit = min(max(limit * 4, 120), 400)
    articles = await list_recent_articles(
        db=db,
        limit=raw_limit,
        source_id=source,
        language=lang_filter,
    )
    events = await cluster_articles_into_events(
        articles=articles,
        limit=limit,
        env=None,
        query=q,
    )

    return {
        "generated_at": utc_now_iso(),
        "total_articles": len(articles),
        "count": len(events),
        "events": events,
    }


@app.post("/api/refresh")
async def manual_refresh(
    request: Request,
    source_id: str | None = Query(default=None, description="Optional single source_id to refresh"),
    max_sources: int | None = Query(default=None, ge=1, le=24),
    run_newsroom: bool = Query(default=False, description="Also run AI Newsroom after feed refresh"),
    x_refresh_token: str | None = Header(default=None, alias="x-refresh-token"),
) -> dict[str, Any]:
    env = _get_env(request)
    _verify_admin_token(env, x_refresh_token)
    fetcher = getattr(app.state, "fetcher", default_http_fetch)
    return await run_refresh_pipeline(
        env=env,
        trigger_type="manual",
        fetcher=fetcher,
        source_id=source_id,
        max_sources_override=max_sources,
        run_newsroom=run_newsroom,
    )


class Default(WorkerEntrypoint):
    """Cloudflare Python Worker entrypoint serving HTTP and Cron Triggers."""

    async def fetch(self, request: Any) -> Any:
        if asgi is None:
            raise RuntimeError("Cloudflare workers.asgi runtime is unavailable in this environment.")
        return await asgi.fetch(app, request, self.env)

    async def scheduled(self, controller: Any, env: Any, ctx: Any) -> None:
        await run_refresh_pipeline(env=env or self.env, trigger_type="cron", run_newsroom=True)
