"""NewsLens BD Cloudflare Python Worker + FastAPI entrypoint."""

from __future__ import annotations

import asyncio
import hmac
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware

try:
    from .clustering import cluster_articles_into_events
    from .crawler import Fetcher, RobotsCache, crawl_source, default_http_fetch, utc_now_iso
    from .sources import get_sources
    from .storage import get_health_stats, list_recent_articles, record_refresh_run, upsert_articles
except ImportError:
    from clustering import cluster_articles_into_events
    from crawler import Fetcher, RobotsCache, crawl_source, default_http_fetch, utc_now_iso
    from sources import get_sources
    from storage import get_health_stats, list_recent_articles, record_refresh_run, upsert_articles

try:
    from workers import WorkerEntrypoint, asgi  # type: ignore
except ImportError:
    asgi = None

    class WorkerEntrypoint:  # type: ignore[no-redef]
        """Local fallback stub when running outside Cloudflare Workers runtime."""

        env: Any = None


APP_VERSION = "0.2.0"

app = FastAPI(
    title="NewsLens BD API",
    version=APP_VERSION,
    description="Cloudflare Workers + D1 multi-source news aggregation API for NewsLens BD.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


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


async def run_refresh_pipeline(
    env: Any,
    trigger_type: str = "cron",
    fetcher: Fetcher = default_http_fetch,
    enrich_pages: bool = False,
) -> dict[str, Any]:
    """Fetch feeds from all enabled Bangladeshi publishers and persist to D1."""
    db = _get_db(env)
    max_per_source = _get_env_int(env, "MAX_ARTICLES_PER_SOURCE", 8)
    started_at = utc_now_iso()
    sources = get_sources(enabled_only=True)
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

    for source, outcome in zip(sources, results):
        if isinstance(outcome, Exception):
            errors.append(f"{source.id}: {outcome}")
            continue
        articles, err = outcome
        all_articles.extend(articles)
        if err:
            errors.append(err)

    upserted = 0
    status = "ok"
    try:
        if db is not None and all_articles:
            upserted = await upsert_articles(db, all_articles)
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

    return {
        "status": status,
        "trigger": trigger_type,
        "started_at": started_at,
        "finished_at": finished_at,
        "sources_checked": len(sources),
        "articles_fetched": len(all_articles),
        "articles_upserted": upserted,
        "errors": errors,
    }


@app.get("/")
async def service_info(request: Request) -> dict[str, Any]:
    env = _get_env(request)
    ai_enabled = _get_env_str(env, "USE_AI_SUMMARIES", "false").lower() == "true"
    return {
        "service": "NewsLens BD API",
        "version": APP_VERSION,
        "status": "ok",
        "ai_summaries_enabled": ai_enabled,
        "endpoints": [
            "GET /",
            "GET /api/health",
            "GET /api/sources",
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
            **stats,
        }
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database health check failed: {exc}") from exc


@app.get("/api/sources")
async def sources_list() -> dict[str, Any]:
    sources = [s.to_dict() for s in get_sources(enabled_only=True)]
    return {
        "count": len(sources),
        "sources": sources,
    }


@app.get("/api/events")
async def events_feed(
    request: Request,
    limit: int = Query(default=30, ge=1, le=100),
    language: str | None = Query(default=None, description="Filter by language: en, bn, or all"),
    source: str | None = Query(default=None, description="Filter by source_id"),
    q: str | None = Query(default=None, description="Search keyword"),
) -> dict[str, Any]:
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
        env=env,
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
    x_refresh_token: str | None = Header(default=None, alias="x-refresh-token"),
) -> dict[str, Any]:
    env = _get_env(request)
    expected_token = _get_env_str(env, "REFRESH_TOKEN", "").strip()

    if expected_token:
        provided = (x_refresh_token or "").strip()
        if not provided or not hmac.compare_digest(provided, expected_token):
            raise HTTPException(status_code=401, detail="Invalid or missing x-refresh-token")

    fetcher = getattr(app.state, "fetcher", default_http_fetch)
    return await run_refresh_pipeline(env=env, trigger_type="manual", fetcher=fetcher)


class Default(WorkerEntrypoint):
    """Cloudflare Python Worker entrypoint serving HTTP and Cron Triggers."""

    async def fetch(self, request: Any) -> Any:
        if asgi is None:
            raise RuntimeError("Cloudflare workers.asgi runtime is unavailable in this environment.")
        return await asgi.fetch(app, request, self.env)

    async def scheduled(self, controller: Any, env: Any, ctx: Any) -> None:
        await run_refresh_pipeline(env=env or self.env, trigger_type="cron")
