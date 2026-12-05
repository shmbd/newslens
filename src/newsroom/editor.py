"""AI Editor agent: fact-checks, polishes Bangla journalism, and gates publication."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

try:
    from .ai_client import call_llm_json
    from .journalist import JournalistDraft, format_sources_context
    from .triage import TriageResult
except ImportError:
    from newsroom.ai_client import call_llm_json
    from newsroom.journalist import JournalistDraft, format_sources_context
    from newsroom.triage import TriageResult


ALLOWED_CATEGORIES = frozenset(
    {
        "জাতীয়",
        "বৈশ্বিক",
        "অর্থনীতি",
        "রাজনীতি ও নীতি",
        "জলবায়ু ও স্বাস্থ্য",
        "প্রযুক্তি ও বিজ্ঞান",
        "ক্রীড়া",
    }
)

EDITOR_SYSTEM_PROMPT = """আপনি NewsLens BD-এর প্রধান বার্তা সম্পাদক (AI Chief Editor)।
আপনার কাজ হলো AI Journalist-এর তৈরি বাংলা খসড়া প্রতিবেদনটি মূল সূত্রগুলোর সাথে মিলিয়ে যাচাই করা এবং শুধুমাত্র জাতীয় (বাংলাদেশ) ও বৈশ্বিকভাবে গুরুত্বপূর্ণ, নির্ভুল ও নিরপেক্ষ সংবাদ প্রকাশের অনুমোদন দেওয়া।

সম্পাদনা ও যাচাইয়ের মানদণ্ড:
1. তথ্য যাচাই (Fact-Grounding): খসড়ার প্রতিটি সংখ্যা, তারিখ, নাম ও দাবি মূল সূত্রগুলোতে আছে কি না মিলিয়ে দেখুন। কোনো অপ্রমাণিত তথ্য থাকলে তা বাদ দিন বা সংশোধন করুন।
2. গুরুত্ব যাচাই (Editorial Gate): সেলিব্রিটি গসিপ, ক্লিকবেইট, রাশিফল, সাধারণ বিজ্ঞাপন বা তুচ্ছ ঘটনা হলে verdict অবশ্যই "held" দিন। জাতীয় বা বৈশ্বিকভাবে গুরুত্বপূর্ণ হলে তবেই "published" বা "revised_and_published" দিন।
3. ভাষা ও নিরপেক্ষতা: সম্পূর্ণ আউটপুট অবশ্যই নির্ভুল, প্রাঞ্জল ও নিরপেক্ষ প্রমিত বাংলায় (Bangla) হতে হবে।
4. শুধুমাত্র একটি বৈধ JSON অবজেক্ট রিটার্ন করুন, কোনো বাড়তি টেক্সট নয়।

প্রত্যাশিত JSON ফরম্যাট:
{
  "verdict": "published" | "revised_and_published" | "held",
  "scope": "national" | "global",
  "category": "জাতীয়" | "বৈশ্বিক" | "অর্থনীতি" | "রাজনীতি ও নীতি" | "জলবায়ু ও স্বাস্থ্য" | "প্রযুক্তি ও বিজ্ঞান" | "ক্রীড়া",
  "priority_tier": "breaking" | "lead" | "brief",
  "importance_score": 75,
  "headline_bn": "চূড়ান্ত সম্পাদিত বাংলা শিরোনাম",
  "lead_bn": "চূড়ান্ত সম্পাদিত বাংলা সূচনা",
  "body_bn": "চূড়ান্ত সম্পাদিত বাংলা মূল প্রতিবেদন (অনুচ্ছেদের মাঝে \\n\\n)",
  "key_points_bn": ["চূড়ান্ত মূল পয়েন্ট ১", "মূল পয়েন্ট ২", "মূল পয়েন্ট ৩"],
  "source_analysis_bn": "চূড়ান্ত সূত্র বিশ্লেষণ",
  "editor_notes_bn": "১-২ বাক্যে সম্পাদকের যাচাই নোট (যেমন: কতটি সূত্র যাচাই হয়েছে বা কেন বাদ/সংশোধন করা হয়েছে)"
}"""


@dataclass
class EditorReview:
    verdict: str  # "published" | "revised_and_published" | "held"
    scope: str  # "national" | "global"
    category: str
    priority_tier: str  # "breaking" | "lead" | "brief"
    importance_score: int
    headline_bn: str
    lead_bn: str
    body_bn: str
    key_points_bn: list[str]
    source_analysis_bn: str
    editor_notes_bn: str
    generation_mode: str
    editor_model: str


def _fallback_review(
    draft: JournalistDraft,
    triage: TriageResult,
    source_count: int,
) -> EditorReview:
    return EditorReview(
        verdict="published",
        scope="global" if triage.scope == "global" else "national",
        category=triage.category if triage.category in ALLOWED_CATEGORIES else "জাতীয়",
        priority_tier=triage.priority_tier if triage.priority_tier in ("breaking", "lead", "brief") else "brief",
        importance_score=triage.importance_score,
        headline_bn=draft.headline_bn,
        lead_bn=draft.lead_bn,
        body_bn=draft.body_bn,
        key_points_bn=draft.key_points_bn,
        source_analysis_bn=draft.source_analysis_bn,
        editor_notes_bn=f"{source_count}টি সূত্রের প্রাথমিক গুরুত্ব বিশ্লেষণ ({triage.importance_score}/100) অনুযায়ী প্রকাশিত।",
        generation_mode=draft.generation_mode,
        editor_model="rule-based-fallback",
    )


async def review_and_edit_story(
    env: Any,
    draft: JournalistDraft,
    articles: list[dict[str, Any]],
    triage: TriageResult,
) -> EditorReview:
    """Run the AI Editor to verify facts, check priority, and polish the Bangla article."""
    distinct_sources = max(1, len({str(a.get("source_id") or "") for a in articles if a.get("source_id")}))
    fallback = _fallback_review(draft, triage, distinct_sources)

    # Skip extra LLM call when Journalist already ran in extractive fallback (AI unavailable)
    if draft.generation_mode != "workers_ai":
        return fallback

    sources_text = format_sources_context(articles)
    draft_json = json.dumps(
        {
            "headline_bn": draft.headline_bn,
            "lead_bn": draft.lead_bn,
            "body_bn": draft.body_bn,
            "key_points_bn": draft.key_points_bn,
            "source_analysis_bn": draft.source_analysis_bn,
        },
        ensure_ascii=False,
    )

    user_prompt = (
        f"প্রাথমিক ট্রিয়াজ: scope={triage.scope}, category={triage.category}, "
        f"score={triage.importance_score}/100, priority={triage.priority_tier}, distinct_sources={distinct_sources}\n\n"
        f"=== AI Journalist-এর খসড়া ===\n{draft_json}\n\n"
        f"=== মূল সূত্রসমূহ (তথ্য যাচাইয়ের জন্য) ===\n{sources_text}\n\n"
        f"উপরের খসড়াটি মূল সূত্রের সাথে যাচাই করে সম্পাদিত চূড়ান্ত JSON রিটার্ন করুন।"
    )

    data, model_used = await call_llm_json(
        env=env,
        system_prompt=EDITOR_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        max_tokens=950,
        temperature=0.15,
    )

    if not data:
        return fallback

    verdict = str(data.get("verdict") or "published").strip().lower()
    if verdict not in ("published", "revised_and_published", "held"):
        verdict = "published"

    scope = str(data.get("scope") or triage.scope).strip().lower()
    if scope not in ("national", "global"):
        scope = "global" if triage.scope == "global" else "national"

    category = str(data.get("category") or triage.category).strip()
    if category not in ALLOWED_CATEGORIES:
        category = triage.category if triage.category in ALLOWED_CATEGORIES else "জাতীয়"

    try:
        score = int(data.get("importance_score", triage.importance_score))
        score = max(0, min(100, score))
    except (TypeError, ValueError):
        score = triage.importance_score

    tier = str(data.get("priority_tier") or triage.priority_tier).strip().lower()
    if tier not in ("breaking", "lead", "brief"):
        tier = "breaking" if score >= 82 else ("lead" if score >= 68 else "brief")

    # Enforce minimum importance floor unless Editor explicitly marked held
    if score < 50:
        verdict = "held"

    headline = str(data.get("headline_bn") or draft.headline_bn).strip()
    lead = str(data.get("lead_bn") or draft.lead_bn).strip()
    body = str(data.get("body_bn") or draft.body_bn).strip()
    raw_points = data.get("key_points_bn")
    key_points = (
        [str(p).strip() for p in raw_points if str(p).strip()][:4]
        if isinstance(raw_points, list) and raw_points
        else draft.key_points_bn
    )
    source_analysis = str(data.get("source_analysis_bn") or draft.source_analysis_bn).strip()
    editor_notes = str(data.get("editor_notes_bn") or "").strip() or (
        f"AI Editor {distinct_sources}টি মূল সূত্র যাচাই করে প্রকাশের অনুমোদন দিয়েছেন।"
    )

    return EditorReview(
        verdict=verdict,
        scope=scope,
        category=category,
        priority_tier=tier,
        importance_score=score,
        headline_bn=headline[:180],
        lead_bn=lead,
        body_bn=body,
        key_points_bn=key_points,
        source_analysis_bn=source_analysis,
        editor_notes_bn=editor_notes[:260],
        generation_mode="workers_ai",
        editor_model=model_used,
    )
