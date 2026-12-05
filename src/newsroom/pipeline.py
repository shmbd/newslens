"""AI Newsroom pipeline: cluster recent articles -> triage -> AI Journalist -> AI Editor -> D1."""

from __future__ import annotations

import json
from typing import Any

try:
    from ..clustering import cluster_articles_into_events
    from ..crawler import utc_now_iso
    from ..storage import (
        get_published_story_by_event_key,
        list_recent_articles,
        record_editorial_log,
        upsert_published_story,
    )
    from .editor import review_and_edit_story
    from .journalist import draft_bangla_story
    from .triage import compute_sources_hash, evaluate_cluster_importance
except ImportError:
    from clustering import cluster_articles_into_events
    from crawler import utc_now_iso
    from storage import (
        get_published_story_by_event_key,
        list_recent_articles,
        record_editorial_log,
        upsert_published_story,
    )
    from newsroom.editor import review_and_edit_story
    from newsroom.journalist import draft_bangla_story
    from newsroom.triage import compute_sources_hash, evaluate_cluster_importance


def _env_int(env: Any, key: str, default: int) -> int:
    if env is None:
        return default
    raw = env.get(key, default) if isinstance(env, dict) else getattr(env, key, default)
    try:
        return max(1, int(str(raw).strip()))
    except (TypeError, ValueError):
        return default


def _env_bool(env: Any, key: str, default: bool = True) -> bool:
    if env is None:
        return default
    raw = env.get(key, None) if isinstance(env, dict) else getattr(env, key, None)
    if raw is None:
        return default
    return str(raw).strip().lower() in ("1", "true", "yes", "on")


async def run_newsroom_cycle(
    env: Any,
    db: Any,
    max_stories_override: int | None = None,
) -> dict[str, Any]:
    """Run one AI Newsroom cycle over recent clustered articles and publish verified Bangla stories."""
    if db is None:
        return {
            "status": "skipped",
            "reason": "database unconfigured",
            "candidates_evaluated": 0,
            "published": 0,
            "updated": 0,
            "held": 0,
            "skipped": 0,
            "dropped_low_priority": 0,
            "stories": [],
        }

    if not _env_bool(env, "AI_NEWSROOM_ENABLED", default=True):
        return {
            "status": "disabled",
            "candidates_evaluated": 0,
            "published": 0,
            "updated": 0,
            "held": 0,
            "skipped": 0,
            "dropped_low_priority": 0,
            "stories": [],
        }

    max_stories = max_stories_override or _env_int(env, "MAX_AI_STORIES_PER_RUN", 3)
    max_stories = max(1, min(max_stories, 8))

    # Pull recent articles across all sources (wide enough to form multi-source National & Global clusters)
    raw_articles = await list_recent_articles(db=db, limit=300)
    if not raw_articles:
        return {
            "status": "ok",
            "candidates_evaluated": 0,
            "published": 0,
            "updated": 0,
            "held": 0,
            "skipped": 0,
            "dropped_low_priority": 0,
            "stories": [],
        }

    # Cluster without invoking per-event AI summarization here (AI Journalist + Editor handle writing)
    clusters = await cluster_articles_into_events(
        articles=raw_articles,
        limit=60,
        env=None,
    )

    scored_candidates: list[tuple[int, int, dict[str, Any], Any]] = []
    dropped_count = 0
    logged_drops = 0

    for cluster in clusters:
        cluster_articles = cluster.get("articles") or []
        if not cluster_articles:
            continue
        triage = evaluate_cluster_importance(
            articles=cluster_articles,
            event_title=str(cluster.get("title") or ""),
            published_at=str(cluster.get("published_at") or ""),
        )
        if not triage.eligible:
            dropped_count += 1
            if logged_drops < 5:
                logged_drops += 1
                await record_editorial_log(
                    db=db,
                    event_key=str(cluster.get("id") or ""),
                    candidate_title=str(cluster.get("title") or "")[:180],
                    scope=triage.scope,
                    importance_score=triage.importance_score,
                    source_count=int(cluster.get("source_count") or 1),
                    decision="dropped_triage",
                    reason_bn=triage.reason_bn,
                    story_id=None,
                )
            continue

        scored_candidates.append(
            (
                triage.importance_score,
                int(cluster.get("source_count") or 1),
                cluster,
                triage,
            )
        )

    # Prioritize highest editorial importance, then multi-source consensus
    scored_candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)

    published_count = 0
    updated_count = 0
    held_count = 0
    skipped_count = 0
    processed_count = 0
    published_ids: list[str] = []
    now_iso = utc_now_iso()

    for _, _, cluster, triage in scored_candidates:
        if processed_count >= max_stories:
            break

        event_key = str(cluster.get("id") or "")
        cluster_articles = cluster.get("articles") or []
        sources_hash = compute_sources_hash(cluster_articles)

        existing = await get_published_story_by_event_key(db, event_key)
        if existing is not None and existing.get("sources_hash") == sources_hash:
            # Skip already-published story with identical source set (also re-upgrade extractive if AI is now on)
            if existing.get("generation_mode") == "workers_ai" or getattr(env, "AI", None) is None:
                skipped_count += 1
                continue

        processed_count += 1

        # Stage 1: AI Journalist synthesizes one unified Bangla draft from all sources
        draft = await draft_bangla_story(
            env=env,
            articles=cluster_articles,
            event_title=str(cluster.get("title") or ""),
            triage=triage,
        )

        # Stage 2: AI Editor fact-checks against raw sources, polishes Bangla, and approves/holds
        review = await review_and_edit_story(
            env=env,
            draft=draft,
            articles=cluster_articles,
            triage=triage,
        )

        if review.verdict == "held":
            held_count += 1
            await record_editorial_log(
                db=db,
                event_key=event_key,
                candidate_title=str(cluster.get("title") or "")[:180],
                scope=review.scope,
                importance_score=review.importance_score,
                source_count=int(cluster.get("source_count") or 1),
                decision="held_by_editor",
                reason_bn=review.editor_notes_bn,
                story_id=None,
            )
            continue

        story_id = existing["id"] if existing is not None else f"story_{event_key.removeprefix('evt_')}"
        published_at = existing["published_at"] if existing is not None else str(cluster.get("published_at") or now_iso)
        image_url = cluster.get("image_url") or (existing.get("image_url") if existing else None)

        story_record = {
            "id": story_id,
            "event_key": event_key,
            "scope": review.scope,
            "category": review.category,
            "priority_tier": review.priority_tier,
            "importance_score": review.importance_score,
            "headline_bn": review.headline_bn,
            "lead_bn": review.lead_bn,
            "body_bn": review.body_bn,
            "key_points_json": json.dumps(review.key_points_bn, ensure_ascii=False),
            "source_analysis_bn": review.source_analysis_bn,
            "editor_verdict": review.verdict,
            "editor_notes_bn": review.editor_notes_bn,
            "generation_mode": review.generation_mode,
            "journalist_model": draft.model_used,
            "editor_model": review.editor_model,
            "source_count": int(cluster.get("source_count") or 1),
            "sources_hash": sources_hash,
            "source_articles_json": json.dumps(cluster_articles[:8], ensure_ascii=False),
            "image_url": image_url,
            "published_at": published_at,
            "updated_at": now_iso,
        }

        await upsert_published_story(db, story_record)
        if existing is not None:
            updated_count += 1
            decision = "updated"
        else:
            published_count += 1
            decision = review.verdict

        published_ids.append(story_id)
        await record_editorial_log(
            db=db,
            event_key=event_key,
            candidate_title=review.headline_bn[:180],
            scope=review.scope,
            importance_score=review.importance_score,
            source_count=int(cluster.get("source_count") or 1),
            decision=decision,
            reason_bn=review.editor_notes_bn,
            story_id=story_id,
        )

    return {
        "status": "ok",
        "candidates_evaluated": len(clusters),
        "eligible_candidates": len(scored_candidates),
        "dropped_low_priority": dropped_count,
        "published": published_count,
        "updated": updated_count,
        "held": held_count,
        "skipped": skipped_count,
        "story_ids": published_ids,
    }
