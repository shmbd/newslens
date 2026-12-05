"""Lightweight event clustering and extractive / Workers AI summarization."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from datetime import datetime, timezone
from typing import Any

EN_STOPWORDS = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has",
        "have", "he", "in", "is", "it", "its", "of", "on", "or", "over", "said",
        "says", "that", "the", "their", "this", "to", "was", "were", "will",
        "with", "after", "amid", "into", "more", "new", "not", "out", "up",
        "bangladesh", "dhaka", "news", "report", "today", "says",
    }
)

BN_STOPWORDS = frozenset(
    {
        "এবং", "ও", "কিন্তু", "তবে", "যে", "এই", "সেই", "তা", "তারা", "তিনি",
        "করে", "করা", "হয়েছে", "হবে", "হয়", "থেকে", "দিয়ে", "নিয়ে", "জন্য",
        "সঙ্গে", "মধ্যে", "উপর", "একটি", "আর", "বা", "না", "বলেছেন", "জানান",
    }
)

TOKEN_PATTERN = re.compile(r"[a-z0-9]{3,}|[\u0980-\u09FF]{2,}", re.UNICODE)
SENTENCE_SPLIT_PATTERN = re.compile(r"(?<=[.!?।])\s+")


def tokenize_title(title: str) -> set[str]:
    normalized = unicodedata.normalize("NFKC", title or "").lower()
    tokens = set(TOKEN_PATTERN.findall(normalized))
    return {t for t in tokens if t not in EN_STOPWORDS and t not in BN_STOPWORDS}


def compute_event_key(title: str) -> str:
    tokens = sorted(tokenize_title(title))
    if not tokens:
        fallback = unicodedata.normalize("NFKC", title or "").strip().lower()[:64]
        return hashlib.sha1(fallback.encode("utf-8")).hexdigest()[:16]
    signature = "-".join(tokens[:6])
    return hashlib.sha1(signature.encode("utf-8")).hexdigest()[:16]


def _parse_iso(ts: str | None) -> datetime:
    if not ts:
        return datetime.fromtimestamp(0, tz=timezone.utc)
    try:
        normalized = ts[:-1] + "+00:00" if ts.endswith("Z") else ts
        dt = datetime.fromisoformat(normalized)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return datetime.fromtimestamp(0, tz=timezone.utc)


def title_similarity(tokens_a: set[str], tokens_b: set[str]) -> float:
    if not tokens_a or not tokens_b:
        return 0.0
    intersection = tokens_a & tokens_b
    if len(intersection) < 2:
        return 0.0
    union = tokens_a | tokens_b
    jaccard = len(intersection) / len(union)
    overlap = len(intersection) / min(len(tokens_a), len(tokens_b))
    return max(jaccard, overlap * 0.78)


def extractive_summary(articles: list[dict[str, Any]], event_title: str) -> str:
    """Create a concise multi-source extractive summary from article excerpts/bodies."""
    title_tokens = tokenize_title(event_title)
    candidates: list[tuple[float, str, str]] = []

    for article in articles:
        source_id = str(article.get("source_id") or "")
        text = str(article.get("body_text") or article.get("excerpt") or "").strip()
        if not text:
            continue
        sentences = [s.strip() for s in SENTENCE_SPLIT_PATTERN.split(text) if len(s.strip()) >= 30]
        if not sentences and len(text) >= 25:
            sentences = [text]

        for idx, sentence in enumerate(sentences[:4]):
            s_tokens = tokenize_title(sentence)
            overlap = len(s_tokens & title_tokens) / max(len(title_tokens), 1)
            position_bonus = max(0.0, 0.35 - idx * 0.1)
            length_bonus = 0.15 if 60 <= len(sentence) <= 240 else 0.0
            score = overlap + position_bonus + length_bonus
            candidates.append((score, source_id, sentence))

    if not candidates:
        sources = sorted({str(a.get("source_name") or "") for a in articles if a.get("source_name")})
        if len(sources) > 1:
            return f"Reported across {len(sources)} outlets including {', '.join(sources[:3])}."
        return event_title

    candidates.sort(key=lambda item: item[0], reverse=True)
    selected: list[str] = []
    selected_token_sets: list[set[str]] = []
    used_sources: set[str] = set()

    # Prefer sentences from distinct sources first, then highest scoring non-redundant sentences
    for pass_distinct in (True, False):
        for _, source_id, sentence in candidates:
            if len(selected) >= 3:
                break
            if pass_distinct and source_id in used_sources:
                continue
            s_tokens = tokenize_title(sentence)
            if any(
                len(s_tokens & prev) / max(len(s_tokens | prev), 1) > 0.65
                for prev in selected_token_sets
                if s_tokens and prev
            ):
                continue
            selected.append(sentence)
            selected_token_sets.append(s_tokens)
            used_sources.add(source_id)

    summary = " ".join(selected).strip()
    if len(summary) > 520:
        summary = summary[:519].rsplit(" ", 1)[0].rstrip(".,;:") + "…"
    return summary


async def ai_summary_with_fallback(
    articles: list[dict[str, Any]],
    event_title: str,
    env: Any,
) -> tuple[str, str]:
    """Return (summary, mode) where mode is 'workers_ai' or 'extractive'."""
    fallback = extractive_summary(articles, event_title)
    use_ai = str(getattr(env, "USE_AI_SUMMARIES", "false") or "false").strip().lower() == "true"
    ai_binding = getattr(env, "AI", None) if env is not None else None
    if not use_ai or ai_binding is None:
        return fallback, "extractive"

    model = str(getattr(env, "AI_MODEL", "@cf/meta/llama-3.1-8b-instruct") or "@cf/meta/llama-3.1-8b-instruct")
    snippets = []
    for article in articles[:5]:
        src = article.get("source_name", "Unknown")
        headline = article.get("title", "")
        excerpt = article.get("excerpt") or article.get("body_text") or ""
        snippets.append(f"- [{src}] {headline}: {excerpt[:260]}")

    prompt = (
        "Summarize this Bangladeshi news event neutrally in 2 to 3 concise sentences "
        "based strictly on the provided source reports. Do not invent facts.\n\n"
        + "\n".join(snippets)
    )
    payload: dict[str, Any] = {
        "messages": [
            {"role": "system", "content": "You are a concise, neutral news editor for NewsLens BD."},
            {"role": "user", "content": prompt},
        ],
        "max_tokens": 160,
    }

    try:
        js_payload: Any = payload
        try:
            import js  # type: ignore
            from pyodide.ffi import to_js  # type: ignore

            js_payload = to_js(payload, dict_converter=js.Object.fromEntries)
        except ImportError:
            pass

        raw_result = await ai_binding.run(model, js_payload)
        if hasattr(raw_result, "to_py"):
            raw_result = raw_result.to_py()

        text = ""
        if isinstance(raw_result, dict):
            if isinstance(raw_result.get("response"), str):
                text = raw_result["response"].strip()
            elif isinstance(raw_result.get("choices"), list) and raw_result["choices"]:
                first_choice = raw_result["choices"][0]
                if isinstance(first_choice, dict):
                    text = str(first_choice.get("message", {}).get("content", "")).strip()
        elif isinstance(raw_result, str):
            text = raw_result.strip()

        if len(text) >= 24:
            return text, "workers_ai"
    except Exception:
        pass

    return fallback, "extractive"


async def cluster_articles_into_events(
    articles: list[dict[str, Any]],
    limit: int = 30,
    env: Any = None,
    query: str | None = None,
) -> list[dict[str, Any]]:
    """Cluster recent articles into multi-source events with summaries."""
    if not articles:
        return []

    sorted_articles = sorted(
        articles,
        key=lambda a: (a.get("published_at") or a.get("fetched_at") or ""),
        reverse=True,
    )

    clusters: list[dict[str, Any]] = []
    for article in sorted_articles:
        title = str(article.get("title") or "").strip()
        if not title:
            continue
        tokens = tokenize_title(title)
        pub_dt = _parse_iso(article.get("published_at") or article.get("fetched_at"))

        best_idx = -1
        best_score = 0.0
        for idx, cluster in enumerate(clusters):
            # Cluster articles within 72 hours of each other
            delta_hours = abs((pub_dt - cluster["anchor_dt"]).total_seconds()) / 3600.0
            if delta_hours > 72.0:
                continue
            score = title_similarity(tokens, cluster["tokens"])
            if score >= 0.38 and score > best_score:
                best_score = score
                best_idx = idx

        if best_idx >= 0:
            clusters[best_idx]["articles"].append(article)
            clusters[best_idx]["tokens"] |= tokens
        else:
            clusters.append(
                {
                    "anchor_dt": pub_dt,
                    "tokens": set(tokens),
                    "articles": [article],
                }
            )

    # Optional text query filter before summarization
    q_norm = unicodedata.normalize("NFKC", (query or "").strip()).lower()
    if q_norm:
        filtered_clusters = []
        for cluster in clusters:
            haystack = " ".join(
                f"{a.get('title', '')} {a.get('excerpt', '')} {a.get('source_name', '')}"
                for a in cluster["articles"]
            ).lower()
            if q_norm in haystack:
                filtered_clusters.append(cluster)
        clusters = filtered_clusters

    # Sort primarily by latest update timestamp, boosting multi-source events slightly on ties
    clusters.sort(
        key=lambda c: (
            max((a.get("published_at") or a.get("fetched_at") or "") for a in c["articles"]),
            len({a.get("source_id") for a in c["articles"]}),
        ),
        reverse=True,
    )

    events: list[dict[str, Any]] = []
    for cluster in clusters[:limit]:
        cluster_articles = cluster["articles"]
        lead = cluster_articles[0]
        event_title = str(lead.get("title") or "")
        distinct_sources = {str(a.get("source_id") or "") for a in cluster_articles if a.get("source_id")}
        languages = sorted({str(a.get("source_language") or "en") for a in cluster_articles})
        published_times = [a.get("published_at") or a.get("fetched_at") or "" for a in cluster_articles]
        updated_times = [a.get("fetched_at") or a.get("published_at") or "" for a in cluster_articles]
        image_url = next((a.get("image_url") for a in cluster_articles if a.get("image_url")), None)
        event_id = "evt_" + compute_event_key(event_title)

        summary, summary_mode = await ai_summary_with_fallback(cluster_articles, event_title, env)

        events.append(
            {
                "id": event_id,
                "title": event_title,
                "summary": summary,
                "summary_mode": summary_mode,
                "category": str(lead.get("category") or "National"),
                "languages": languages,
                "source_count": len(distinct_sources) or 1,
                "published_at": max(published_times) if published_times else "",
                "updated_at": max(updated_times) if updated_times else "",
                "image_url": image_url,
                "articles": [
                    {
                        "id": str(a.get("id") or ""),
                        "source_id": str(a.get("source_id") or ""),
                        "source_name": str(a.get("source_name") or ""),
                        "language": str(a.get("source_language") or "en"),
                        "title": str(a.get("title") or ""),
                        "url": str(a.get("url") or ""),
                        "excerpt": str(a.get("excerpt") or ""),
                        "published_at": str(a.get("published_at") or a.get("fetched_at") or ""),
                        "image_url": a.get("image_url"),
                    }
                    for a in cluster_articles
                ],
            }
        )

    return events
