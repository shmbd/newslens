"""Tests for the AI Newsroom (Triage -> AI Journalist -> AI Editor -> Bangla Edition)."""

from __future__ import annotations

import json
import pathlib
import sqlite3
from types import SimpleNamespace
from typing import Any

from fastapi.testclient import TestClient

from src.crawler import parse_timestamp
from src.main import app
from src.newsroom.triage import evaluate_cluster_importance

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
        return {"success": True, "results": [dict(r) for r in cur.fetchall()]}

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


def test_bst_future_timestamp_normalization():
    # Dhaka local time 2026-12-06 01:00 falsely tagged GMT while actual UTC is 2026-12-05 20:00Z
    fixed = parse_timestamp("Sun, 06 Dec 2026 01:00:00 GMT", fallback_iso="2026-12-05T20:00:00Z")
    assert fixed == "2026-12-05T19:00:00Z"

    # Normal UTC timestamp in the past remains untouched
    normal = parse_timestamp("Sat, 05 Dec 2026 18:30:00 GMT", fallback_iso="2026-12-05T20:00:00Z")
    assert normal == "2026-12-05T18:30:00Z"


def test_editorial_importance_gate_prioritizes_national_global_and_drops_gossip():
    gossip = evaluate_cluster_importance(
        articles=[
            {
                "source_id": "bartabazar",
                "title": "বলিউড নায়িকার বিয়ের সাজ ভাইরাল ভিডিওতে চমকে গেলেন ভক্তরা",
                "excerpt": "সেলিব্রিটি ফ্যাশন ও রূপচর্চার নতুন টিপস",
                "category": "Entertainment",
            }
        ],
        event_title="বলিউড নায়িকার বিয়ের সাজ ভাইরাল ভিডিওতে চমকে গেলেন ভক্তরা",
        published_at="2026-12-05T18:00:00Z",
    )
    assert gossip.eligible is False
    assert gossip.priority_tier == "drop"

    national = evaluate_cluster_importance(
        articles=[
            {
                "source_id": "daily_star",
                "title": "Bangladesh Bank raises policy rate to curb inflation",
                "excerpt": "Central bank announced monetary tightening across commercial banks.",
                "category": "Business",
            },
            {
                "source_id": "prothom_alo_bn",
                "title": "মূল্যস্ফীতি নিয়ন্ত্রণে নীতি সুদহার বাড়াল বাংলাদেশ ব্যাংক",
                "excerpt": "বাংলাদেশ ব্যাংকের নতুন মুদ্রানীতি ঘোষণা।",
                "category": "অর্থনীতি",
            },
        ],
        event_title="Bangladesh Bank raises policy rate to curb inflation",
        published_at="2026-12-05T19:30:00Z",
    )
    assert national.eligible is True
    assert national.scope == "national"
    assert national.category == "অর্থনীতি"
    assert national.importance_score >= 70

    global_story = evaluate_cluster_importance(
        articles=[
            {
                "source_id": "bbc_world",
                "title": "UN warns of global food crisis amid Middle East conflict",
                "excerpt": "United Nations humanitarian agencies urged immediate ceasefire funding.",
                "category": "Global",
            },
            {
                "source_id": "aljazeera",
                "title": "United Nations seeks emergency funding for global food aid",
                "excerpt": "Humanitarian officials cite rising global supply disruptions.",
                "category": "Global",
            },
        ],
        event_title="UN warns of global food crisis amid Middle East conflict",
        published_at="2026-12-05T19:45:00Z",
    )
    assert global_story.eligible is True
    assert global_story.scope == "global"
    assert global_story.importance_score >= 75


def test_ai_journalist_and_editor_pipeline_end_to_end():
    db = FakeD1Database()
    # Seed 3 raw clusters into articles: 1 National multi-source, 1 Global, 1 low-priority gossip
    db.conn.executemany(
        """
        INSERT INTO articles (
            id, source_id, source_name, source_language, category,
            title, url, published_at, fetched_at, excerpt, body_text, image_url, event_key
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                "a1", "daily_star", "The Daily Star", "en", "Economy",
                "Bangladesh Bank unveils new inflation and export policy framework",
                "https://www.thedailystar.net/business/bb-policy",
                "2026-12-05T19:30:00Z", "2026-12-05T19:40:00Z",
                "Bangladesh Bank introduced updated export refinancing rules to stabilize inflation and foreign reserves.",
                "Bangladesh Bank introduced updated export refinancing rules to stabilize inflation and foreign reserves.",
                "https://www.thedailystar.net/img/bb.jpg", "bb_policy",
            ),
            (
                "a2", "dhaka_tribune", "Dhaka Tribune", "en", "Economy",
                "Bangladesh Bank announces inflation and export policy framework for banks",
                "https://www.dhakatribune.com/business/bb-policy-2",
                "2026-12-05T19:35:00Z", "2026-12-05T19:40:00Z",
                "Commercial banks welcomed the central bank's export credit easing to support RMG shipments.",
                "Commercial banks welcomed the central bank's export credit easing to support RMG shipments.",
                None, "bb_policy",
            ),
            (
                "a3", "bbc_world", "BBC World News", "en", "Global",
                "United Nations climate summit reaches global clean energy pact",
                "https://www.bbc.com/news/world-climate-pact",
                "2026-12-05T19:00:00Z", "2026-12-05T19:40:00Z",
                "World leaders at the UN summit backed expanded climate financing for developing economies.",
                "World leaders at the UN summit backed expanded climate financing for developing economies.",
                None, "un_climate",
            ),
            (
                "a4", "bartabazar", "Barta Bazar", "bn", "Entertainment",
                "রাশিফল ও রূপচর্চার ঘরোয়া উপায় জেনে নিন",
                "https://bartabazar.com/lifestyle/horoscope",
                "2026-12-05T19:20:00Z", "2026-12-05T19:40:00Z",
                "আজকের রাশিফল এবং ত্বকের যত্নের সহজ টিপস।",
                "আজকের রাশিফল এবং ত্বকের যত্নের সহজ টিপস।",
                None, "horoscope",
            ),
        ],
    )
    db.conn.commit()

    class MockNewsroomAI:
        def __init__(self) -> None:
            self.calls = 0

        async def run(self, model: str, payload: dict[str, Any]) -> dict[str, Any]:
            self.calls += 1
            sys_prompt = payload["messages"][0]["content"]
            user_prompt = payload["messages"][1]["content"]
            if "AI Journalist" in sys_prompt:
                if "Bangladesh Bank" in user_prompt:
                    return {
                        "response": json.dumps(
                            {
                                "headline_bn": "মূল্যস্ফীতি নিয়ন্ত্রণ ও রপ্তানি সহায়তায় বাংলাদেশ ব্যাংকের নতুন নীতিমালা",
                                "lead_bn": "বৈদেশিক মুদ্রার রিজার্ভ স্থিতিশীল রাখা ও মূল্যস্ফীতি নিয়ন্ত্রণে নতুন রপ্তানি পুনঃঅর্থায়ন নীতিমালা ঘোষণা করেছে বাংলাদেশ ব্যাংক।",
                                "body_bn": "কেন্দ্রীয় ব্যাংকের নতুন কাঠামো অনুযায়ী বাণিজ্যিক ব্যাংকগুলো তৈরি পোশাকসহ রপ্তানিমুখী খাতে সহজ শর্তে ঋণ বিতরণ করতে পারবে।\n\nদ্য ডেইলি স্টার ও ঢাকা ট্রিবিউনের প্রতিবেদনে বলা হয়েছে, ব্যাংক খাতের প্রতিনিধিরা এই উদ্যোগকে স্বাগত জানিয়েছেন।",
                                "key_points_bn": [
                                    "রিজার্ভ স্থিতিশীল রাখতে নতুন রপ্তানি পুনঃঅর্থায়ন নীতিমালা ঘোষণা",
                                    "তৈরি পোশাক খাতের শিপমেন্টে সহজ অর্থায়ন সুবিধা",
                                    "বাণিজ্যিক ব্যাংকগুলোর ইতিবাচক সাড়া",
                                ],
                                "source_analysis_bn": "দ্য ডেইলি স্টার রিজার্ভ ও মূল্যস্ফীতির দিকটি তুলে ধরেছে, আর ঢাকা ট্রিবিউন পোশাক খাতে ব্যাংক ঋণের প্রভাব বিশ্লেষণ করেছে।",
                            },
                            ensure_ascii=False,
                        )
                    }
                return {
                    "response": json.dumps(
                        {
                            "headline_bn": "জাতিসংঘ জলবায়ু সম্মেলনে বৈশ্বিক নবায়নযোগ্য জ্বালানি চুক্তি",
                            "lead_bn": "উন্নয়নশীল দেশগুলোর জন্য জলবায়ু অর্থায়ন বাড়াতে জাতিসংঘ সম্মেলনে নতুন বৈশ্বিক সমঝোতায় পৌঁছেছেন বিশ্বনেতারা।",
                            "body_bn": "বিবিসি ওয়ার্ল্ডের তথ্য অনুযায়ী, সম্মেলনে নবায়নযোগ্য জ্বালানি সম্প্রসারণে অর্থায়ন বৃদ্ধির অঙ্গীকার করা হয়েছে।",
                            "key_points_bn": [
                                "উন্নয়নশীল অর্থনীতির জন্য জলবায়ু অর্থায়ন বৃদ্ধির সিদ্ধান্ত",
                                "বৈশ্বিক নবায়নযোগ্য জ্বালানিতে নতুন সমঝোতা",
                            ],
                            "source_analysis_bn": "বিবিসি ওয়ার্ল্ডের বৈশ্বিক প্রতিবেদন থেকে সংকলিত।",
                        },
                        ensure_ascii=False,
                    )
                }

            # AI Editor call
            if "Bangladesh Bank" in user_prompt or "বাংলাদেশ ব্যাংক" in user_prompt:
                return {
                    "response": json.dumps(
                        {
                            "verdict": "published",
                            "scope": "national",
                            "category": "অর্থনীতি",
                            "priority_tier": "breaking",
                            "importance_score": 88,
                            "headline_bn": "মূল্যস্ফীতি ও রপ্তানি সহায়তায় বাংলাদেশ ব্যাংকের নতুন নীতিমালা",
                            "lead_bn": "মূল্যস্ফীতি নিয়ন্ত্রণ ও বৈদেশিক মুদ্রার রিজার্ভ স্থিতিশীল রাখতে নতুন রপ্তানি পুনঃঅর্থায়ন নীতিমালা ঘোষণা করেছে বাংলাদেশ ব্যাংক।",
                            "body_bn": "কেন্দ্রীয় ব্যাংকের নতুন কাঠামো অনুযায়ী বাণিজ্যিক ব্যাংকগুলো তৈরি পোশাকসহ রপ্তানিমুখী খাতে সহজ শর্তে ঋণ দিতে পারবে।\n\nএকাধিক সূত্রের তথ্য অনুযায়ী, ব্যাংক খাতের প্রতিনিধিরা এই উদ্যোগকে স্বাগত জানিয়েছেন।",
                            "key_points_bn": [
                                "মূল্যস্ফীতি ও রিজার্ভ স্থিতিশীল রাখতে নতুন নীতিমালা",
                                "রপ্তানিমুখী খাতে পুনঃঅর্থায়ন সুবিধা",
                                "দুইটি জাতীয় দৈনিকে নিশ্চিতকৃত তথ্য",
                            ],
                            "source_analysis_bn": "দ্য ডেইলি স্টার ও ঢাকা ট্রিবিউনের প্রতিবেদন মিলিয়ে তথ্য যাচাই করা হয়েছে।",
                            "editor_notes_bn": "২টি মূল সূত্রের সাথে তথ্য যাচাই করে জাতীয় শীর্ষ সংবাদ হিসেবে প্রকাশিত।",
                        },
                        ensure_ascii=False,
                    )
                }

            return {
                "response": json.dumps(
                    {
                        "verdict": "revised_and_published",
                        "scope": "global",
                        "category": "জলবায়ু ও স্বাস্থ্য",
                        "priority_tier": "lead",
                        "importance_score": 78,
                        "headline_bn": "জাতিসংঘ জলবায়ু সম্মেলনে নবায়নযোগ্য জ্বালানি অর্থায়ন চুক্তি",
                        "lead_bn": "উন্নয়নশীল দেশগুলোর জন্য জলবায়ু অর্থায়ন বাড়াতে জাতিসংঘ সম্মেলনে বিশ্বনেতারা একমত হয়েছেন।",
                        "body_bn": "সম্মেলনে নবায়নযোগ্য জ্বালানি খাতে অর্থায়ন সম্প্রসারণের অঙ্গীকার করা হয়েছে।",
                        "key_points_bn": ["উন্নয়নশীল দেশগুলোর জন্য জলবায়ু অর্থায়ন বৃদ্ধি"],
                        "source_analysis_bn": "বিবিসি ওয়ার্ল্ডের প্রতিবেদন থেকে যাচাইকৃত।",
                        "editor_notes_bn": "বৈশ্বিক গুরুত্ব বিবেচনায় শিরোনাম পরিমার্জন করে প্রকাশিত।",
                    },
                    ensure_ascii=False,
                )
            }

    mock_ai = MockNewsroomAI()
    env = SimpleNamespace(
        DB=db,
        AI=mock_ai,
        AI_NEWSROOM_ENABLED="true",
        AI_MODEL="@cf/meta/llama-3.3-70b-instruct-fp8-fast",
        AI_FALLBACK_MODEL="@cf/meta/llama-3.1-8b-instruct",
        MAX_AI_STORIES_PER_RUN="4",
        REFRESH_TOKEN="newsroom-secret",
    )
    app.state.env = env
    client = TestClient(app)

    # Unauthorized run blocked
    assert client.post("/api/newsroom/run").status_code == 401

    # Run AI Newsroom
    run_resp = client.post("/api/newsroom/run", headers={"x-refresh-token": "newsroom-secret"})
    assert run_resp.status_code == 200
    summary = run_resp.json()
    assert summary["published"] == 2
    assert summary["dropped_low_priority"] == 1
    assert mock_ai.calls == 4  # 2 Journalist + 2 Editor calls

    # Second run skips unchanged stories (0 extra LLM calls!)
    run2 = client.post("/api/newsroom/run", headers={"x-refresh-token": "newsroom-secret"}).json()
    assert run2["published"] == 0
    assert run2["skipped"] == 2
    assert mock_ai.calls == 4

    # /api/edition returns Bangla published stories ordered by breaking -> lead
    edition = client.get("/api/edition").json()
    assert edition["language"] == "bn"
    assert edition["count"] == 2
    assert edition["stories"][0]["priority_tier"] == "breaking"
    assert edition["stories"][0]["scope"] == "national"
    assert edition["stories"][0]["source_count"] == 2
    assert "বাংলাদেশ ব্যাংক" in edition["stories"][0]["headline_bn"]
    assert edition["stories"][1]["scope"] == "global"

    # Scope filter works
    global_only = client.get("/api/edition?scope=global").json()
    assert global_only["count"] == 1
    assert global_only["stories"][0]["scope"] == "global"

    # Detail endpoint & editorial logs work
    first_id = edition["stories"][0]["id"]
    detail = client.get(f"/api/edition/{first_id}").json()["story"]
    assert detail["editor_verdict"] == "published"
    assert len(detail["articles"]) == 2

    logs = client.get("/api/newsroom/logs").json()
    assert logs["count"] >= 3
    assert any(l["decision"] == "dropped_triage" for l in logs["logs"])

    # Health includes published_stories count
    health = client.get("/api/health").json()
    assert health["published_stories"] == 2

    app.state.env = None
