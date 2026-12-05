"""Unit and integration tests for the NewsLens BD Cloudflare Worker backend."""

from __future__ import annotations

import pathlib
import sqlite3
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.main import app, run_refresh_pipeline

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


def make_mock_fetcher(disallow_ajker: bool = True):
    responses = {
        "https://www.thedailystar.net/top-news/rss.xml": (200, SAMPLE_RSS_DAILY_STAR),
        "https://www.dhakatribune.com/feed/bangladesh": (200, SAMPLE_RSS_DHAKA_TRIBUNE),
        "https://www.prothomalo.com/feed": (200, SAMPLE_RSS_PROTHOM_ALO_BN),
        "https://www.ajkerpatrika.com/robots.txt": (
            200,
            "User-agent: *\nDisallow: /\n" if disallow_ajker else "User-agent: *\nAllow: /\n",
        ),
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
        REFRESH_TOKEN="super-secret-test-token",
    )
    app.state.env = env
    app.state.fetcher = make_mock_fetcher()
    yield env
    app.state.env = None
    if hasattr(app.state, "fetcher"):
        delattr(app.state, "fetcher")


def test_root_and_sources_and_initial_health(fake_env):
    client = TestClient(app)

    root_resp = client.get("/")
    assert root_resp.status_code == 200
    assert root_resp.json()["service"] == "NewsLens BD API"

    sources_resp = client.get("/api/sources")
    assert sources_resp.status_code == 200
    sources_data = sources_resp.json()
    assert sources_data["count"] >= 8
    assert any(s["language"] == "bn" for s in sources_data["sources"])
    assert any(s["language"] == "en" for s in sources_data["sources"])

    health_resp = client.get("/api/health")
    assert health_resp.status_code == 200
    assert health_resp.json()["status"] == "ok"
    assert health_resp.json()["article_count"] == 0


def test_manual_refresh_auth_and_event_clustering(fake_env):
    client = TestClient(app)

    # Missing or wrong token should be rejected when REFRESH_TOKEN is set
    unauth = client.post("/api/refresh")
    assert unauth.status_code == 401

    bad_token = client.post("/api/refresh", headers={"x-refresh-token": "wrong"})
    assert bad_token.status_code == 401

    # Valid token triggers refresh
    ok_resp = client.post("/api/refresh", headers={"x-refresh-token": "super-secret-test-token"})
    assert ok_resp.status_code == 200
    refresh_body = ok_resp.json()
    assert refresh_body["articles_fetched"] == 4
    assert refresh_body["articles_upserted"] == 4
    assert any("ajker_patrika: blocked by robots.txt" in err for err in refresh_body["errors"])

    # Health reflects stored articles and latest refresh run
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
    assert "DMTCL" in metro_event["summary"] or "Commuters" in metro_event["summary"]
    assert metro_event["image_url"] == "https://www.thedailystar.net/images/metro.jpg"

    # Language filter works for Bangla
    bn_resp = client.get("/api/events?language=bn").json()
    assert bn_resp["count"] == 1
    assert bn_resp["events"][0]["languages"] == ["bn"]

    # Search filter works
    port_resp = client.get("/api/events?q=Chattogram").json()
    assert port_resp["count"] == 1
    assert "Chattogram" in port_resp["events"][0]["title"]


@pytest.mark.asyncio
async def test_workers_ai_summary_and_fallback(fake_env):
    await run_refresh_pipeline(fake_env, trigger_type="cron", fetcher=make_mock_fetcher(), enrich_pages=False)

    class WorkingAI:
        async def run(self, model: str, payload: dict[str, Any]) -> dict[str, Any]:
            return {"response": "Dhaka Metro Rail is extending evening schedules to reduce commuter congestion."}

    fake_env.USE_AI_SUMMARIES = "true"
    fake_env.AI = WorkingAI()

    client = TestClient(app)
    ai_events = client.get("/api/events?q=Metro").json()["events"]
    assert ai_events[0]["summary_mode"] == "workers_ai"
    assert "commuter congestion" in ai_events[0]["summary"]

    class BrokenAI:
        async def run(self, model: str, payload: dict[str, Any]) -> dict[str, Any]:
            raise RuntimeError("AI quota exceeded")

    fake_env.AI = BrokenAI()
    fallback_events = client.get("/api/events?q=Metro").json()["events"]
    assert fallback_events[0]["summary_mode"] == "extractive"
    assert len(fallback_events[0]["summary"]) > 20
