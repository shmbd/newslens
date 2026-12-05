"""Editorial Importance Gate prioritizing National (Bangladesh) and Global news."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

# High-significance National (Bangladesh) signals
NATIONAL_KEYWORDS = (
    # Bangla governance, economy, policy, infrastructure, climate, public interest
    "সরকার", "প্রধানমন্ত্রী", "রাষ্ট্রপতি", "উপদেষ্টা", "সংসদ", "নির্বাচন", "মন্ত্রিসভা",
    "বাংলাদেশ ব্যাংক", "অর্থনীতি", "বাজেট", "রপ্তানি", "আমদানি", "মুদ্রাস্ফীতি", "রেমিট্যান্স",
    "মূল্যস্ফীতি", "ব্যাংক", "শেয়ারবাজার", "পুঁজিবাজার", "রিজার্ভ", "ডলার", "কর", "ভ্যাট",
    "জ্বালানি", "বিদ্যুৎ", "গ্যাস", "মেট্রোরেল", "চট্টগ্রাম বন্দর", "মাতারবাড়ী", "পদ্মা",
    "সুপ্রিম কোর্ট", "হাইকোর্ট", "বিচার", "আইন", "সংস্কার", "সেনাবাহিনী", "বিজিবি",
    "পররাষ্ট্র", "কূটনীতি", "রোহিঙ্গা", "সীমান্ত", "বন্যা", "ঘূর্ণিঝড়", "জলবায়ু", "ভূমিকম্প",
    "স্বাস্থ্য", "ডেঙ্গু", "শিক্ষা", "বিশ্ববিদ্যালয়", "কৃষি", "খাদ্য", "শ্রমিক", "পোশাক খাত",
    "তৈরি পোশাক", "প্রযুক্তি", "সাইবার", "একনেক", "প্রকল্প", "ড্রোন", "প্রতিরক্ষা",
    # English Bangladesh national signals
    "bangladesh", "dhaka", "government", "prime minister", "president", "parliament",
    "election", "bangladesh bank", "inflation", "remittance", "export", "import", "budget",
    "economy", "gdp", "rmg", "garment", "energy", "power", "metro rail", "chattogram port",
    "supreme court", "high court", "rohingya", "border", "cyclone", "flood", "climate",
    "ecnec", "diplomacy", "foreign ministry", "cyber", "central bank", "reserve",
)

# High-significance Global signals
GLOBAL_KEYWORDS = (
    # Bangla global / geopolitical / world economy / science
    "জাতিসংঘ", "যুক্তরাষ্ট্র", "আমেরিকা", "চীন", "ভারত", "পাকিস্তান", "রাশিয়া", "ইউক্রেন",
    "ইউরোপ", "মধ্যপ্রাচ্য", "গাজা", "ফিলিস্তিন", "ইসরায়েল", "ইরান", "সৌদি", "তুরস্ক",
    "জাপান", "ব্রিটেন", "যুক্তরাজ্য", "ন্যাটো", "ব্রিকস", "জি-২০", "জি-৭", "আসিয়ান",
    "যুদ্ধ", "যুদ্ধবিরতি", "নিষেধাজ্ঞা", "শুল্ক", "বাণিজ্য যুদ্ধ", "তেলের দাম", "হরমুজ",
    "বিশ্বব্যাংক", "আইএমএফ", "ডব্লিউএইচও", "বিশ্ব স্বাস্থ্য সংস্থা", "জলবায়ু সম্মেলন",
    "কৃত্রিম বুদ্ধিমত্তা", "এআই", "সেমিকন্ডাক্টর", "চিপ", "মহাকাশ", "নাসা", "পরমাণু",
    # English global signals
    "united nations", "un ", "world bank", "imf", "who ", "nato", "g7", "g20", "brics",
    "geopolitics", "sanctions", "tariff", "ceasefire", "conflict", "war", "summit",
    "treaty", "nuclear", "middle east", "gaza", "ukraine", "russia", "china", "united states",
    "european union", "global economy", "oil price", "climate summit", "cop", "ai ",
    "artificial intelligence", "semiconductor", "pandemic", "humanitarian", "refugee",
)

# Category classification hints (mapped into normalized Bangla categories)
ECONOMY_HINTS = (
    "অর্থনীতি", "ব্যাংক", "বাজেট", "রপ্তানি", "আমদানি", "রেমিট্যান্স", "শেয়ার", "পুঁজিবাজার",
    "মূল্যস্ফীতি", "মুদ্রাস্ফীতি", "ডলার", "রিজার্ভ", "বাণিজ্য", "শুল্ক", "আইএমএফ", "বিশ্বব্যাংক",
    "economy", "bank", "budget", "export", "inflation", "gdp", "market", "tariff", "trade", "imf", "business",
)
POLICY_HINTS = (
    "সরকার", "প্রধানমন্ত্রী", "রাষ্ট্রপতি", "সংসদ", "নির্বাচন", "মন্ত্রিসভা", "আদালত", "হাইকোর্ট",
    "সুপ্রিম কোর্ট", "আইন", "সংস্কার", "নীতি", "পররাষ্ট্র", "বিএনপি", "জামায়াত", "আওয়ামী",
    "government", "parliament", "election", "policy", "court", "minister", "ministry", "diplomacy",
)
TECH_SCIENCE_HINTS = (
    "কৃত্রিম বুদ্ধিমত্তা", "এআই", "প্রযুক্তি", "সাইবার", "চিপ", "সেমিকন্ডাক্টর", "মহাকাশ", "বিজ্ঞান",
    "ড্রোন", "সফটওয়্যার", "ইন্টারনেট", "গবেষণা", "অ্যানথ্রপিক", "এনভিডিয়া",
    "ai ", "artificial intelligence", "technology", "cyber", "semiconductor", "chip", "space", "science",
)
CLIMATE_HEALTH_HINTS = (
    "জলবায়ু", "বন্যা", "ঘূর্ণিঝড়", "দুর্যোগ", "ভূমিকম্প", "পরিবেশ", "বায়ুদূষণ", "স্বাস্থ্য",
    "ডেঙ্গু", "ক্যানসার", "টিকা", "ডব্লিউএইচও", "হাসপাতাল",
    "climate", "flood", "cyclone", "disaster", "environment", "health", "cancer", "vaccine", "who",
)
SPORTS_HINTS = (
    "ক্রিকেট", "ফুটবল", "বিশ্বকাপ", "টেস্ট", "ওয়ানডে", "বিপিএল", "বিসিবি", "সেঞ্চুরি", "ড্র",
    "cricket", "football", "world cup", "fifa", "icc", "bcb", "tournament",
)

# Clutter / gossip / clickbait / low-priority suppressors
LOW_PRIORITY_KEYWORDS = (
    "রাশিফল", "জ্যোতিষ", "রেসিপি", "রূপচর্চা", "ত্বকের যত্ন", "ফ্যাশন", "বিয়ের সাজ",
    "বলিউড", "টলিউড", "হলিউড", "নায়িকা", "নায়ক", "অভিনেত্রী", "অভিনেতা", "সেলিব্রিটি",
    "প্রেম", "বিচ্ছেদ", "ডিভোর্স", "টিকটক", "ভাইরাল ভিডিও", "ডেমো ব্লগ", "মজাদার",
    "চমকে গেলেন", "জেনে নিন যেভাবে", "ঘরোয়া উপায়", "ওজন কমানোর", "গুগল ম্যাপসে",
    "horoscope", "astrology", "recipe", "beauty tip", "skincare", "bollywood", "celebrity",
    "viral video", "lifestyle", "dating", "divorce", "fashion week", "demo blog", "sponsored",
)

TIER1_NATIONAL_SOURCES = frozenset(
    {
        "daily_star", "dhaka_tribune", "prothom_alo_en", "prothom_alo_bn", "tbs_news",
        "ittefaq", "desh_rupantor", "ajker_patrika", "bbc_bangla", "dhaka_post",
        "the_dhaka_post", "bangla_tribune", "banglanews24", "barta24", "channel24",
    }
)
GLOBAL_SOURCE_IDS = frozenset(
    {"bbc_world", "aljazeera", "guardian_world", "france24_world", "un_news", "bbc_bangla"}
)


@dataclass
class TriageResult:
    scope: str  # "national" | "global" | "regional" | "low_priority"
    category: str  # Normalized Bangla category
    importance_score: int  # 0..100
    priority_tier: str  # "breaking" | "lead" | "brief" | "drop"
    eligible: bool
    reason_bn: str


def compute_sources_hash(articles: list[dict[str, Any]]) -> str:
    """Stable hash of the article IDs & titles in a cluster so unchanged stories aren't rewritten."""
    parts = sorted(f"{a.get('id', '')}:{a.get('title', '')[:60]}" for a in articles)
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:20]


def _count_hits(haystack: str, keywords: tuple[str, ...]) -> int:
    return sum(1 for kw in keywords if kw in haystack)


def _recency_bonus(published_iso: str) -> int:
    if not published_iso:
        return 0
    try:
        norm = published_iso[:-1] + "+00:00" if published_iso.endswith("Z") else published_iso
        dt = datetime.fromisoformat(norm)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        age_hours = max(0.0, (datetime.now(timezone.utc) - dt).total_seconds() / 3600.0)
        if age_hours <= 4:
            return 8
        if age_hours <= 12:
            return 5
        if age_hours <= 24:
            return 2
        if age_hours > 48:
            return -8
    except ValueError:
        pass
    return 0


def _infer_bangla_category(haystack: str, scope: str) -> str:
    if _count_hits(haystack, ECONOMY_HINTS) >= 1:
        return "অর্থনীতি"
    if _count_hits(haystack, TECH_SCIENCE_HINTS) >= 1:
        return "প্রযুক্তি ও বিজ্ঞান"
    if _count_hits(haystack, CLIMATE_HEALTH_HINTS) >= 1:
        return "জলবায়ু ও স্বাস্থ্য"
    if _count_hits(haystack, POLICY_HINTS) >= 1:
        return "রাজনীতি ও নীতি" if scope == "national" else "বৈশ্বিক"
    if _count_hits(haystack, SPORTS_HINTS) >= 2:
        return "ক্রীড়া"
    return "বৈশ্বিক" if scope == "global" else "জাতীয়"


def evaluate_cluster_importance(
    articles: list[dict[str, Any]],
    event_title: str,
    published_at: str,
) -> TriageResult:
    """Deterministically score an event cluster for National/Global editorial importance."""
    distinct_sources = {str(a.get("source_id") or "") for a in articles if a.get("source_id")}
    source_count = max(1, len(distinct_sources))

    combined = " ".join(
        f"{a.get('title', '')} {a.get('excerpt', '')[:260]} {a.get('category', '')}"
        for a in articles[:6]
    ).lower()
    title_lower = (event_title or "").lower()
    full_text = f"{title_lower} {combined}"

    nat_hits = _count_hits(full_text, NATIONAL_KEYWORDS)
    glob_hits = _count_hits(full_text, GLOBAL_KEYWORDS)
    low_hits = _count_hits(full_text, LOW_PRIORITY_KEYWORDS)

    has_global_source = bool(distinct_sources & GLOBAL_SOURCE_IDS)
    has_tier1_bd = bool(distinct_sources & TIER1_NATIONAL_SOURCES)

    # Strong clutter / gossip suppression
    if low_hits >= 1 and source_count < 3 and nat_hits == 0 and glob_hits == 0:
        return TriageResult(
            scope="low_priority",
            category="অন্যান্য",
            importance_score=max(10, 30 - low_hits * 10),
            priority_tier="drop",
            eligible=False,
            reason_bn="বিনোদন/লাইফস্টাইল বা কম গুরুত্বের কনটেন্ট হওয়ায় ফ্রন্ট পেজ থেকে বাদ।",
        )

    # Determine scope
    if has_global_source or (glob_hits >= 2 and glob_hits > nat_hits):
        scope = "global"
    elif nat_hits >= 1 or (source_count >= 2 and has_tier1_bd):
        scope = "national"
    elif glob_hits >= 1:
        scope = "global"
    else:
        scope = "regional"

    # Compute importance score (0..100)
    score = 32

    # Multi-source corroboration is the strongest editorial signal
    if source_count >= 4:
        score += 36
    elif source_count == 3:
        score += 28
    elif source_count == 2:
        score += 20

    # Domain significance signals
    if scope == "national":
        score += min(24, nat_hits * 8)
    elif scope == "global":
        score += min(24, glob_hits * 8) + (12 if has_global_source else 0)
    else:
        score += min(10, (nat_hits + glob_hits) * 5)

    # Source credibility bonus
    if has_tier1_bd:
        score += 8
    if has_global_source and has_tier1_bd:
        score += 6  # Global story also picked up in Bangladesh

    # Penalty for mixed clickbait cues
    score -= low_hits * 15
    score += _recency_bonus(published_at)

    # Sports only gets front-page priority when corroborated by multiple sources or major national match
    category = _infer_bangla_category(full_text, scope)
    if category == "ক্রীড়া" and source_count < 2:
        score -= 14

    score = max(0, min(100, int(score)))

    # Eligibility gate: only genuinely important National / Global stories enter the AI Newsroom
    if scope in ("national", "global") and score >= 55:
        eligible = True
    elif scope == "regional" and source_count >= 2 and score >= 65:
        scope = "national"
        eligible = True
    else:
        eligible = False

    if not eligible:
        priority_tier = "drop"
        reason_bn = (
            f"গুরুত্ব স্কোর {score}/100 (সূত্র: {source_count}) — জাতীয় বা বৈশ্বিক শীর্ষ মানদণ্ড পূরণ না করায় বাদ।"
        )
    elif score >= 82:
        priority_tier = "breaking"
        scope_bn = "বৈশ্বিক" if scope == "global" else "জাতীয়"
        reason_bn = f"অত্যন্ত গুরুত্বপূর্ণ {scope_bn} সংবাদ (স্কোর {score}, {source_count}টি সূত্র)।"
    elif score >= 68:
        priority_tier = "lead"
        scope_bn = "বৈশ্বিক" if scope == "global" else "জাতীয়"
        reason_bn = f"প্রধান {scope_bn} সংবাদ হিসেবে নির্বাচিত (স্কোর {score}, {source_count}টি সূত্র)।"
    else:
        priority_tier = "brief"
        scope_bn = "বৈশ্বিক" if scope == "global" else "জাতীয়"
        reason_bn = f"গুরুত্বপূর্ণ {scope_bn} সংক্ষিপ্ত সংবাদ (স্কোর {score}, {source_count}টি সূত্র)।"

    return TriageResult(
        scope=scope,
        category=category,
        importance_score=score,
        priority_tier=priority_tier,
        eligible=eligible,
        reason_bn=reason_bn,
    )
