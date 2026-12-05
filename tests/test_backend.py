"""Unit and integration tests for the NewsLens BD Cloudflare Worker backend."""

from __future__ import annotations

import pathlib
import sqlite3
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.main import app, run_refresh_pipeline
from src.sources import DEFAULT_SOURCES

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
MIGRATION_SQL = (REPO_ROOT / "migrations" / "0001_init.sql").read_text(encoding="utf-8")


class FakeD1Statement:
    def __init__(self, conn: sqlite3.Connection, sql: str, params: tuple[Any, ...] = ()) -> None:
        self._conn = conn
        self._sql = sql
        self._params = params

    def bind(self, *params: Any) -> "FakeD1Statement":
        return FakeD1Statement(self._conn, self._sql, params)

    async def run(self) -> dict[str, Any]:
        cur = self._conn.execute(self._sql, self._params)
        self._conn.commit()
        return {"success": True, "meta": {"changes": cur.rowcount}}

    async def all(self) -> dict[str, Any]:
        cur = self._conn.execute(self._sql, self._params)
        rows = [dict(row) for row in cur.fetchall()]
        return {"success": True, "results": rows}

    async def first(self) -> dict[str, Any] | None:
        cur = self._conn.execute(self._sql, self._params)
        row = cur.fetchone()
        return dict(row) if row is not None else None


class FakeD1Database:
    def __init__(self) -> None:
        # Deliberately apply only 0001_init.sql to verify zero-downtime auto-creation of `sources`.
        self.conn = sqlite3.connect(":memory:", check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(MIGRATION_SQL)

    def prepare(self, sql: str) -> FakeD1Statement:
        return FakeD1Statement(self.conn, sql)

    async def batch(self, statements: list[FakeD1Statement]) -> list[dict[str, Any]]:
        results = []
        for stmt in statements:
            results.append(await stmt.run())
        return results


SAMPLE_RSS_DAILY_STAR = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/">
  <channel>
    <title>The Daily Star</title>
    <item>
      <title><a href="/news/dhaka-metro-rail-schedule">Dhaka Metro Rail extends evening train schedule for commuters</a></title>
      <link>https://www.thedailystar.net/news/dhaka-metro-rail-schedule?utm_source=rss</link>
      <pubDate>Fri, 04 Dec 26 14:00:00 +0600</pubDate>
      <category>Transport</category>
      <description><![CDATA[<p>DMTCL announced extended metro rail operating hours across Motijheel to Uttara stations starting next week to ease rush-hour congestion.</p>]]></description>
      <media:thumbnail url="https://www.thedailystar.net/images/metro.jpg" />
    </item>
    <item>
      <title>Chattogram Port sets monthly container handling record</title>
      <link>https://www.thedailystar.net/business/chattogram-port-record</link>
      <pubDate>Fri, 04 Dec 2026 11:30:00 GMT</pubDate>
      <category>Business</category>
      <description><![CDATA[Port officials reported record export container throughput following new gantry crane installations.]]></description>
    </item>
  </channel>
</rss>
"""

SAMPLE_RSS_DHAKA_TRIBUNE = "\ufeff" + """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Dhaka Tribune</title>
    <item>
      <title>Metro Rail extends evening train schedule in Dhaka</title>
      <link>https://www.dhakatribune.com/bangladesh/metro-rail-evening-schedule</link>
      <pubDate>Fri, 04 Dec 2026 14:20:00 GMT</pubDate>
      <category>National</category>
      <description><![CDATA[Commuters welcomed the extended Motijheel-Uttara train frequency, with trains running every eight minutes during peak hours.]]></description>
    </item>
  </channel>
</rss>
"""

SAMPLE_RSS_PROTHOM_ALO_BN = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Prothom Alo</title>
    <item>
      <title>মেট্রোরেলের সন্ধ্যাকালীন চলাচলের সময় বাড়ানো হয়েছে</title>
      <link>https://www.prothomalo.com/bangladesh/metro-rail-time</link>
      <pubDate>Fri, 04 Dec 2026 14:15:00 GMT</pubDate>
      <category>জাতীয়</category>
      <description><![CDATA[যাত্রীদের সুবিধার্থে উত্তরা থেকে মতিঝিল রুটে মেট্রোরেলের সন্ধ্যাকালীন সময়সূচি বাড়িয়েছে কর্তৃপক্ষ।]]></description>
    </item>
  </channel>
</rss>
"""

CUSTOM_HOMEPAGE_HTML = """<!doctype html>
<html>
  <head>
    <title>Rajshahi Daily</title>
    <link rel="alternate" type="application/rss+xml" title="RSS" href="/custom-rss.xml" />
  </head>
  <body><h1>Rajshahi Daily</h1></body>
</html>
"""

CUSTOM_RSS_XML = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Rajshahi Daily</title>
    <item>
      <title>রাজশাহীতে আম চাষিদের নতুন প্রশিক্ষণ কর্মসূচি শুরু</title>
      <link>https://rajshahidaily.example.com/news/mango-training</link>
      <pubDate>Fri, 04 Dec 2026 15:00:00 GMT</pubDate>
      <description><![CDATA[রাজশাহী অঞ্চলের আম চাষিদের রপ্তানি মানোন্নয়নে প্রশিক্ষণ শুরু হয়েছে।]]></description>
    </item>
  </channel>
</rss>
"""


def make_mock_fetcher(disallow_ajker: bool = True):
    responses = {
        "https://www.thedailystar.net/top-news/rss.xml": (200, SAMPLE_RSS_DAILY_STAR),
        "https://www.dhakatribune.com/feed/bangladesh": (200, SAMPLE_RSS_DHAKA_TRIBUNE),
        "https://www.prothomalo.com/feed": (200, SAMPLE_RSS_PROTHOM_ALO_BN),
        "https://www.ajkerpatrika.com/robots.txt": (
            200,
            "User-agent: *\nDisallow: /\n" if disallow_ajker else "User-agent: *\nAllow: /\n",
        ),
        "https://rajshahidaily.example.com": (200, CUSTOM_HOMEPAGE_HTML),
        "https://rajshahidaily.example.com/custom-rss.xml": (200, CUSTOM_RSS_XML),
    }

    async def _fetcher(url: str, headers: dict[str, str]) -> tuple[int, str]:
        if url in responses:
            return responses[url]
        if url.endswith("/robots.txt"):
            return 200, "User-agent: *\nAllow: /\n"
        return 404, ""

    return _fetcher


@pytest.fixture()
def fake_env():
    db = FakeD1Database()
    env = SimpleNamespace(
        DB=db,
        AI=None,
        USE_AI_SUMMARIES="false",
        AI_MODEL="@cf/meta/llama-3.1-8b-instruct",
        MAX_ARTICLES_PER_SOURCE="8",
        MAX_SOURCES_PER_RUN="18",
        REFRESH_TOKEN="super-secret-test-token",
    )
    app.state.env = env
    app.state.fetcher = make_mock_fetcher()
    yield env
    app.state.env = None
    if hasattr(app.state, "fetcher"):
        delattr(app.state, "fetcher")


def test_root_and_sources_auto_seeding_and_initial_health(fake_env):
    client = TestClient(app)

    root_resp = client.get("/")
    assert root_resp.status_code == 200
    assert "NewsLens BD" in root_resp.json()["service"]
    assert "POST /api/sources" in root_resp.json()["endpoints"]

    sources_resp = client.get("/api/sources")
    assert sources_resp.status_code == 200
    sources_data = sources_resp.json()
    assert sources_data["count"] == len(DEFAULT_SOURCES)
    assert sources_data["count"] >= 50
    assert any(s["language"] == "bn" for s in sources_data["sources"])
    assert any(s["language"] == "en" for s in sources_data["sources"])

    # Category filtering works
    regional = client.get("/api/sources?category=Regional").json()
    assert regional["count"] >= 10
    assert all(s["category"] == "Regional" for s in regional["sources"])

    health_resp = client.get("/api/health")
    assert health_resp.status_code == 200
    assert health_resp.json()["status"] == "ok"
    assert health_resp.json()["article_count"] == 0
    assert health_resp.json()["configured_sources"] == len(DEFAULT_SOURCES)


def test_manual_refresh_single_source_and_clustering(fake_env):
    client = TestClient(app)
    headers = {"x-refresh-token": "super-secret-test-token"}

    # Auth enforced when REFRESH_TOKEN is set
    assert client.post("/api/refresh").status_code == 401
    assert client.post("/api/refresh", headers={"x-refresh-token": "wrong"}).status_code == 401

    # Refresh three specific sources + one robots-disallowed source
    for sid in ("daily_star", "dhaka_tribune", "prothom_alo_bn"):
        resp = client.post(f"/api/refresh?source_id={sid}", headers=headers)
        assert resp.status_code == 200
        assert resp.json()["sources_checked"] == 1
        assert resp.json()["articles_upserted"] >= 1

    blocked = client.post("/api/refresh?source_id=ajker_patrika", headers=headers)
    assert blocked.status_code == 200
    assert any("ajker_patrika: blocked by robots.txt" in err for err in blocked.json()["errors"])

    health_resp = client.get("/api/health").json()
    assert health_resp["article_count"] == 4
    assert health_resp["last_refresh"]["trigger_type"] == "manual"

    # Events cluster the two English Dhaka Metro Rail stories together
    events_resp = client.get("/api/events?limit=30")
    assert events_resp.status_code == 200
    payload = events_resp.json()
    assert payload["total_articles"] == 4
    assert payload["count"] == 3

    metro_event = next(e for e in payload["events"] if "Metro Rail" in e["title"])
    assert metro_event["source_count"] == 2
    assert len(metro_event["articles"]) == 2
    assert metro_event["summary_mode"] == "extractive"
    assert metro_event["image_url"] == "https://www.thedailystar.net/images/metro.jpg"

    # Language & search filters
    bn_resp = client.get("/api/events?language=bn").json()
    assert bn_resp["count"] == 1
    port_resp = client.get("/api/events?q=Chattogram").json()
    assert port_resp["count"] == 1


def test_dynamic_source_crud_and_rss_autodiscovery(fake_env):
    client = TestClient(app)
    headers = {"x-refresh-token": "super-secret-test-token"}

    # Auth required for mutating sources
    assert client.post(
        "/api/sources",
        json={"name": "Rajshahi Daily", "homepage_url": "https://rajshahidaily.example.com"},
    ).status_code == 401

    # Reject localhost / SSRF URLs
    bad = client.post(
        "/api/sources",
        headers=headers,
        json={"name": "Local", "homepage_url": "http://127.0.0.1:8080"},
    )
    assert bad.status_code == 400

    # Add new source with automatic RSS feed discovery (no feed_url supplied!)
    created = client.post(
        "/api/sources",
        headers=headers,
        json={
            "name": "Rajshahi Daily",
            "native_name": "রাজশাহী ডেইলি",
            "language": "bn",
            "category": "Regional",
            "homepage_url": "https://rajshahidaily.example.com",
        },
    )
    assert created.status_code == 201
    src = created.json()["source"]
    assert src["id"] == "rajshahi_daily"
    assert src["feed_url"] == "https://rajshahidaily.example.com/custom-rss.xml"
    assert src["is_custom"] is True

    # Refresh newly added source immediately and verify its article appears in /api/events
    ref = client.post("/api/refresh?source_id=rajshahi_daily", headers=headers)
    assert ref.status_code == 200
    assert ref.json()["articles_upserted"] == 1
    events = client.get("/api/events?source=rajshahi_daily").json()
    assert events["count"] == 1
    assert "রাজশাহীতে" in events["events"][0]["title"]

    # Disable source via PATCH
    patched = client.patch(
        "/api/sources/rajshahi_daily",
        headers=headers,
        json={"enabled": False},
    )
    assert patched.status_code == 200
    assert patched.json()["source"]["enabled"] is False
    active_ids = {s["id"] for s in client.get("/api/sources").json()["sources"]}
    all_ids = {s["id"] for s in client.get("/api/sources?include_disabled=true").json()["sources"]}
    assert "rajshahi_daily" not in active_ids
    assert "rajshahi_daily" in all_ids

    # Delete custom source
    deleted = client.delete("/api/sources/rajshahi_daily", headers=headers)
    assert deleted.status_code == 200
    all_ids_after = {s["id"] for s in client.get("/api/sources?include_disabled=true").json()["sources"]}
    assert "rajshahi_daily" not in all_ids_after

    # Delete a built-in source and ensure it stays deleted (not resurrected by auto-seed)
    del_builtin = client.delete("/api/sources/daily_khowai", headers=headers)
    assert del_builtin.status_code == 200
    remaining_ids = {s["id"] for s in client.get("/api/sources?include_disabled=true").json()["sources"]}
    assert "daily_khowai" not in remaining_ids


@pytest.mark.asyncio
async def test_workers_ai_summary_and_fallback_and_rotating_batch(fake_env):
    from src.clustering import cluster_articles_into_events
    from src.storage import list_recent_articles

    # Rotating refresh batch respects MAX_SOURCES_PER_RUN
    run1 = await run_refresh_pipeline(fake_env, trigger_type="cron", fetcher=make_mock_fetcher())
    assert run1["sources_checked"] == 18

    # Ensure daily_star is refreshed for AI test
    await run_refresh_pipeline(
        fake_env,
        trigger_type="cron",
        fetcher=make_mock_fetcher(),
        source_id="daily_star",
    )

    class WorkingAI:
        async def run(self, model: str, payload: dict[str, Any]) -> dict[str, Any]:
            return {"response": "Dhaka Metro Rail is extending evening schedules to reduce commuter congestion."}

    fake_env.USE_AI_SUMMARIES = "true"
    fake_env.AI = WorkingAI()

    raw = await list_recent_articles(fake_env.DB, limit=20)
    ai_events = await cluster_articles_into_events(raw, limit=10, env=fake_env, query="Metro")
    assert ai_events[0]["summary_mode"] == "workers_ai"
    assert "commuter congestion" in ai_events[0]["summary"]

    class BrokenAI:
        async def run(self, model: str, payload: dict[str, Any]) -> dict[str, Any]:
            raise RuntimeError("AI quota exceeded")

    fake_env.AI = BrokenAI()
    fallback_events = await cluster_articles_into_events(raw, limit=10, env=fake_env, query="Metro")
    assert fallback_events[0]["summary_mode"] == "extractive"
    assert len(fallback_events[0]["summary"]) > 20
