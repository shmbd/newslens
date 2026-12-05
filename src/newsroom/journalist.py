"""AI Journalist agent: synthesizes multiple sources into one neutral Bangla report."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

try:
    from ..clustering import extractive_summary
    from .ai_client import call_llm_json
    from .triage import TriageResult
except ImportError:
    from clustering import extractive_summary
    from newsroom.ai_client import call_llm_json
    from newsroom.triage import TriageResult


JOURNALIST_SYSTEM_PROMPT = """আপনি NewsLens BD-এর একজন জ্যেষ্ঠ, নিরপেক্ষ ও অনুসন্ধানী বাংলা সাংবাদিক (AI Journalist)।
আপনার কাজ হলো একাধিক দেশি ও আন্তর্জাতিক সংবাদ সূত্র (বাংলা বা ইংরেজি) বিশ্লেষণ করে একটি একক, তথ্যনির্ভর, নির্ভুল ও মানসম্মত প্রমিত বাংলা সংবাদ প্রতিবেদন তৈরি করা।

কঠোর নিয়মাবলি:
1. সম্পূর্ণ আউটপুট অবশ্যই শুধুমাত্র প্রমিত বাংলায় (Bangla) হবে। ইংরেজি সূত্রের তথ্য সাবলীল ও নির্ভুল বাংলায় অনুবাদ করে একীভূত করুন।
2. প্রদত্ত সূত্রগুলোতে নেই—এমন কোনো তথ্য, সংখ্যা, তারিখ, নাম বা উদ্ধৃতি কখনোই কল্পনা করবেন না।
3. ক্লিকবেইট, অতিরঞ্জিত বা পক্ষপাতদুষ্ট ভাষা ব্যবহার করবেন না।
4. একাধিক সূত্রের ভিন্ন তথ্য বা দৃষ্টিভঙ্গি থাকলে তা নিরপেক্ষভাবে `source_analysis_bn`-এ উল্লেখ করুন।
5. শুধুমাত্র একটি বৈধ JSON অবজেক্ট রিটার্ন করুন, কোনো বাড়তি টেক্সট নয়।

প্রত্যাশিত JSON ফরম্যাট:
{
  "headline_bn": "সংক্ষিপ্ত, তথ্যভিত্তিক প্রমিত বাংলা শিরোনাম (সর্বোচ্চ ৯০ অক্ষর)",
  "lead_bn": "১ থেকে ২ বাক্যের শক্তিশালী সূচনা (কে, কী, কোথায়, কখন, কেন)",
  "body_bn": "২ থেকে ৪টি সুগঠিত বাংলা অনুচ্ছেদ (অনুচ্ছেদের মাঝে \\n\\n দিন), সব সূত্রের যাচাইকৃত মূল তথ্য একত্রিত করে",
  "key_points_bn": ["মূল পয়েন্ট ১", "মূল পয়েন্ট ২", "মূল পয়েন্ট ৩"],
  "source_analysis_bn": "১-২ বাক্যে সূত্রগুলোর তুলনা বা কোন মাধ্যম কোন দিকটি বেশি গুরুত্ব দিয়েছে"
}"""


@dataclass
class JournalistDraft:
    headline_bn: str
    lead_bn: str
    body_bn: str
    key_points_bn: list[str]
    source_analysis_bn: str
    generation_mode: str  # "workers_ai" or "extractive"
    model_used: str


def format_sources_context(articles: list[dict[str, Any]], max_sources: int = 6) -> str:
    blocks: list[str] = []
    for idx, art in enumerate(articles[:max_sources], 1):
        src_name = str(art.get("source_name") or "অজ্ঞাত সূত্র")
        lang = str(art.get("source_language") or art.get("language") or "bn")
        pub = str(art.get("published_at") or "")
        title = str(art.get("title") or "").strip()
        excerpt = str(art.get("excerpt") or art.get("body_text") or "").strip()[:360]
        blocks.append(
            f"[সূত্র {idx}: {src_name} ({lang}) | সময়: {pub}]\n"
            f"শিরোনাম: {title}\n"
            f"বিবরণ: {excerpt}"
        )
    return "\n\n".join(blocks)


def _build_extractive_fallback(
    articles: list[dict[str, Any]],
    event_title: str,
    triage: TriageResult,
) -> JournalistDraft:
    summary = extractive_summary(articles, event_title)
    distinct_names = list(dict.fromkeys(str(a.get("source_name") or "") for a in articles if a.get("source_name")))
    # Prefer a Bangla headline if one of the clustered articles is in Bangla
    bn_article = next((a for a in articles if str(a.get("source_language") or a.get("language")) == "bn"), None)
    headline = str((bn_article or {}).get("title") or event_title).strip()

    key_points: list[str] = []
    for art in articles[:3]:
        src = str(art.get("source_name") or "")
        title = str(art.get("title") or "").strip()
        if title:
            key_points.append(f"{src}: {title}" if src else title)

    if len(distinct_names) > 1:
        source_note = (
            f"{', '.join(distinct_names[:4])} সহ মোট {len(distinct_names)}টি সূত্র থেকে "
            f"সংবাদটি সংকলিত হয়েছে (এক্সট্র্যাক্টিভ ফলব্যাক)।"
        )
    else:
        source_note = f"{distinct_names[0] if distinct_names else 'একটি সূত্র'} থেকে প্রাপ্ত প্রাথমিক তথ্য।"

    return JournalistDraft(
        headline_bn=headline[:140],
        lead_bn=summary[:340],
        body_bn=summary,
        key_points_bn=key_points[:3],
        source_analysis_bn=source_note,
        generation_mode="extractive",
        model_used="extractive-fallback",
    )


async def draft_bangla_story(
    env: Any,
    articles: list[dict[str, Any]],
    event_title: str,
    triage: TriageResult,
) -> JournalistDraft:
    """Run the AI Journalist to draft one unified Bangla news article from clustered sources."""
    fallback = _build_extractive_fallback(articles, event_title, triage)
    sources_text = format_sources_context(articles)
    scope_label = "বৈশ্বিক" if triage.scope == "global" else "জাতীয় (বাংলাদেশ)"

    user_prompt = (
        f"বিভাগ: {triage.category} | পরিসর: {scope_label} | মোট সূত্র: {len(articles)}\n\n"
        f"নিচের মূল সূত্রগুলো বিশ্লেষণ করে শুধুমাত্র প্রমিত বাংলায় একটি একক, নিরপেক্ষ সংবাদ প্রতিবেদন JSON ফরম্যাটে লিখুন:\n\n"
        f"{sources_text}"
    )

    data, model_used = await call_llm_json(
        env=env,
        system_prompt=JOURNALIST_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        max_tokens=900,
        temperature=0.25,
    )

    if not data:
        return fallback

    headline = str(data.get("headline_bn") or "").strip()
    lead = str(data.get("lead_bn") or "").strip()
    body = str(data.get("body_bn") or "").strip()
    raw_points = data.get("key_points_bn")
    key_points = (
        [str(p).strip() for p in raw_points if str(p).strip()][:4]
        if isinstance(raw_points, list)
        else []
    )
    source_analysis = str(data.get("source_analysis_bn") or "").strip()

    if len(headline) < 8 or (len(lead) < 20 and len(body) < 30):
        return fallback

    return JournalistDraft(
        headline_bn=headline[:180],
        lead_bn=lead or body.split("\n")[0][:300],
        body_bn=body or lead,
        key_points_bn=key_points or fallback.key_points_bn,
        source_analysis_bn=source_analysis or fallback.source_analysis_bn,
        generation_mode="workers_ai",
        model_used=model_used,
    )
