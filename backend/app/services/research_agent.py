import json
import re
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, or_, select, text
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.models import (
    ResearchFeedback,
    ResearchPost,
    ResearchPostMetricSnapshot,
    ResearchRun,
    SourceItem,
    WorkspaceMemory,
)
from app.services.content_intelligence import build_performance_context

RESEARCH_RETENTION = timedelta(days=365)
MAX_SOURCE_ITEMS = 5
MAX_RESEARCH_POSTS = 5
MAX_PROMPT_EVIDENCE_CHARS = 18000


def _now_utc_naive() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def purge_expired_research(session: Session, now: datetime | None = None) -> None:
    now = now or _now_utc_naive()
    session.execute(
        delete(ResearchFeedback).where(
            ResearchFeedback.run_id.in_(
                select(ResearchRun.id).where(ResearchRun.expires_at <= now)
            )
        )
    )
    session.execute(delete(ResearchRun).where(ResearchRun.expires_at <= now))
    session.execute(
        delete(ResearchPostMetricSnapshot).where(
            ResearchPostMetricSnapshot.expires_at <= now
        )
    )
    session.execute(delete(ResearchPost).where(ResearchPost.expires_at <= now))
    session.flush()


def purge_all_expired_research() -> None:
    with SessionLocal() as bootstrap_session:
        bootstrap_session.info["is_worker"] = True
        workspace_ids = bootstrap_session.connection().execute(
            text("SELECT id FROM workspaces ORDER BY id")
        ).scalars().all()

    for workspace_id in workspace_ids:
        with SessionLocal() as session:
            session.info["workspace_id"] = workspace_id
            session.info["is_worker"] = True
            purge_expired_research(session)
            session.commit()


def _search_terms(question: str) -> list[str]:
    words = re.findall(r"[a-zA-Z0-9]{3,}", question.lower())
    return list(dict.fromkeys(words))[:8]


def retrieve_source_items(
    session: Session, question: str, selected_ids: list[int]
) -> list[SourceItem]:
    if selected_ids:
        rows = session.scalars(
            select(SourceItem)
            .where(SourceItem.id.in_(selected_ids))
            .order_by(SourceItem.ingested_at.desc())
        ).all()
        if len(rows) != len(set(selected_ids)):
            raise ValueError("One or more selected sources were not found in this workspace.")
        return list(rows[:MAX_SOURCE_ITEMS])

    terms = _search_terms(question)
    if not terms:
        return []
    matches = [
        or_(
            SourceItem.title.ilike(f"%{term}%"),
            SourceItem.content.ilike(f"%{term}%"),
        )
        for term in terms
    ]
    return list(
        session.scalars(
            select(SourceItem)
            .where(or_(*matches))
            .order_by(SourceItem.ingested_at.desc(), SourceItem.id.desc())
            .limit(MAX_SOURCE_ITEMS)
        ).all()
    )


def limit_research_evidence(evidence: list[dict]) -> list[dict]:
    limited_evidence: list[dict] = []
    for item in evidence:
        clipped = dict(item)
        excerpt = str(clipped.get("excerpt", ""))
        clipped["excerpt"] = excerpt
        while len(json.dumps([*limited_evidence, clipped], ensure_ascii=False)) > (
            MAX_PROMPT_EVIDENCE_CHARS
        ) and clipped["excerpt"]:
            overage = (
                len(json.dumps([*limited_evidence, clipped], ensure_ascii=False))
                - MAX_PROMPT_EVIDENCE_CHARS
            )
            clipped["excerpt"] = clipped["excerpt"][
                : max(0, len(clipped["excerpt"]) - max(overage, 100))
            ]
        if (
            len(json.dumps([*limited_evidence, clipped], ensure_ascii=False))
            <= MAX_PROMPT_EVIDENCE_CHARS
        ):
            limited_evidence.append(clipped)
    return limited_evidence


def build_research_evidence(
    session: Session,
    question: str,
    source_item_ids: list[int],
    include_own_x_posts: bool,
) -> tuple[list[dict], str, str, list[str]]:
    source_items = retrieve_source_items(session, question, source_item_ids)
    evidence: list[dict] = []
    for item in source_items:
        evidence.append(
            {
                "id": f"source-item-{item.id}",
                "kind": "user-added-source",
                "title": item.title[:200],
                "url": (item.canonical_url or item.url)[:500],
                "excerpt": " ".join(item.content.split())[:1000],
            }
        )

    if include_own_x_posts:
        posts = session.scalars(
            select(ResearchPost)
            .where(ResearchPost.platform == "x")
            .order_by(ResearchPost.published_at.desc(), ResearchPost.id.desc())
            .limit(MAX_RESEARCH_POSTS)
        ).all()
        for post in posts:
            snapshot = session.scalar(
                select(ResearchPostMetricSnapshot)
                .where(ResearchPostMetricSnapshot.research_post_id == post.id)
                .order_by(ResearchPostMetricSnapshot.observed_at.desc())
                .limit(1)
            )
            metrics = snapshot.metrics if snapshot else {}
            evidence.append(
                {
                    "id": f"x-post-{post.id}",
                    "kind": "user-owned-x-post",
                    "title": f"User's X post from {post.published_at or 'unknown date'}",
                    "url": post.post_url,
                    "excerpt": " ".join(post.text.split())[:300],
                    "published_at": post.published_at.isoformat()
                    if post.published_at
                    else None,
                    "observed_metrics": metrics,
                    "metrics_observed_at": snapshot.observed_at.isoformat()
                    if snapshot
                    else None,
                }
            )

    performance_context = build_performance_context(session)
    if not performance_context.startswith("No per-checkpoint metrics are available"):
        evidence.append(
            {
                "id": "workspace-performance-analysis",
                "kind": "deterministic-performance-analysis",
                "title": "Canta's workspace performance summary",
                "url": "",
                "excerpt": "",
            }
        )

    memory = session.scalar(
        select(WorkspaceMemory).where(
            WorkspaceMemory.memory_type == "preferences"
        )
    )
    feedback_rows = session.execute(
        select(ResearchFeedback.rating, ResearchFeedback.note)
        .join(ResearchRun, ResearchFeedback.run_id == ResearchRun.id)
        .order_by(ResearchFeedback.created_at.desc())
        .limit(10)
    ).all()
    feedback = [
        f"Rating: {rating}; note: {note[:300]}"
        for rating, note in reversed(feedback_rows)
    ]

    return (
        limit_research_evidence(evidence),
        performance_context,
        memory.content if memory else "",
        feedback,
    )
