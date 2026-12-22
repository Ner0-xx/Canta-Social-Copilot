import logging
from datetime import UTC, datetime, timedelta
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import (
    ContentIdea,
    OAuthConnection,
    ResearchFeedback,
    ResearchPost,
    ResearchPostMetricSnapshot,
    ResearchRun,
    WorkspaceMemory,
)
from app.research_schemas import (
    ResearchFeedbackData,
    ResearchFeedbackUpdate,
    ResearchRunData,
    ResearchRunRequest,
    WorkspaceMemoryData,
    WorkspaceMemoryUpdate,
    XResearchSyncData,
)
from app.routers.strategy import get_strategy
from app.services.audit import record_audit_event
from app.services.llm import LLMGenerationError, LLMService
from app.services.research_agent import (
    RESEARCH_RETENTION,
    _now_utc_naive,
    build_research_evidence,
    limit_research_evidence,
    purge_expired_research,
)
from app.services.web_search import TavilySearchService, WebSearchError
from app.services.x_oauth import XCredentialError, get_valid_x_access_token
from app.services.x_service import XAPIError, XService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/research", tags=["research"])
llm_service = LLMService()
X_SYNC_COOLDOWN = timedelta(minutes=15)
X_POST_LIMIT = 100
X_METRIC_FIELDS = {
    "like_count",
    "retweet_count",
    "reply_count",
    "quote_count",
    "bookmark_count",
    "impression_count",
}


@router.get("/memory", response_model=WorkspaceMemoryData)
def get_workspace_memory(
    session: Annotated[Session, Depends(get_db)],
) -> WorkspaceMemoryData:
    memory = session.scalar(
        select(WorkspaceMemory).where(WorkspaceMemory.memory_type == "preferences")
    )
    return WorkspaceMemoryData(
        content=memory.content if memory else "",
        updated_at=memory.updated_at if memory else None,
    )


@router.get("/web-search/status")
def get_web_search_status() -> dict[str, bool]:
    return {"available": TavilySearchService().is_configured}


@router.put("/memory", response_model=WorkspaceMemoryData)
def update_workspace_memory(
    payload: WorkspaceMemoryUpdate,
    session: Annotated[Session, Depends(get_db)],
) -> WorkspaceMemoryData:
    memory = session.scalar(
        select(WorkspaceMemory).where(WorkspaceMemory.memory_type == "preferences")
    )
    if memory is None:
        memory = WorkspaceMemory(memory_type="preferences", content=payload.content)
        session.add(memory)
    else:
        memory.content = payload.content
    session.commit()
    session.refresh(memory)
    return WorkspaceMemoryData(content=memory.content, updated_at=memory.updated_at)


@router.post("/x/sync", response_model=XResearchSyncData)
async def sync_own_x_posts(
    session: Annotated[Session, Depends(get_db)],
) -> XResearchSyncData:
    now = _now_utc_naive()
    purge_expired_research(session, now)
    latest_observation = session.scalar(
        select(ResearchPost.last_observed_at)
        .where(ResearchPost.platform == "x")
        .order_by(ResearchPost.last_observed_at.desc())
        .limit(1)
    )
    sync_state = session.scalar(
        select(WorkspaceMemory).where(
            WorkspaceMemory.memory_type == "x_research_sync"
        )
    )
    last_synced_at = latest_observation
    if sync_state is not None:
        try:
            sync_state_at = datetime.fromisoformat(sync_state.content)
        except ValueError:
            sync_state_at = None
        if sync_state_at and (last_synced_at is None or sync_state_at > last_synced_at):
            last_synced_at = sync_state_at
    if last_synced_at and last_synced_at > now - X_SYNC_COOLDOWN:
        raise HTTPException(
            status_code=429,
            detail="X research sync is limited to once every 15 minutes. Try again later.",
        )

    connection = session.scalar(
        select(OAuthConnection).where(OAuthConnection.platform == "x")
    )
    if connection is None or not connection.encrypted_tokens:
        raise HTTPException(status_code=409, detail="Connect an X account in Settings first.")

    service = XService()
    try:
        access_token = await get_valid_x_access_token(connection, session)
        profile = await service.get_current_user(access_token)
        account_id = profile.get("id")
        username = profile.get("username", connection.account_name)
        if not account_id:
            raise HTTPException(
                status_code=502,
                detail="X did not return the connected account ID.",
            )
        posts = await service.get_own_posts(access_token, account_id, X_POST_LIMIT)
    except HTTPException:
        raise
    except XAPIError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except (XCredentialError, ValueError) as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except (httpx.RequestError, httpx.HTTPStatusError) as exc:
        logger.exception("Could not retrieve the connected user's X posts.")
        raise HTTPException(status_code=502, detail="Could not retrieve posts from X.") from exc

    expires_at = now + RESEARCH_RETENTION
    observed_count = 0
    post_ids = {
        post["id"]
        for post in posts
        if isinstance(post, dict) and isinstance(post.get("id"), str)
    }
    existing_posts = (
        session.scalars(
            select(ResearchPost).where(
                ResearchPost.platform == "x",
                ResearchPost.platform_post_id.in_(post_ids),
            )
        ).all()
        if post_ids
        else []
    )
    posts_by_id = {post.platform_post_id: post for post in existing_posts}
    pending_snapshots: list[tuple[ResearchPost, dict[str, int]]] = []

    for post in posts:
        if not isinstance(post, dict) or not isinstance(post.get("id"), str):
            continue
        post_id = post["id"]
        metrics = post.get("public_metrics")
        if not isinstance(metrics, dict):
            metrics = {}
        normalized_metrics = {
            key: value
            for key, value in metrics.items()
            if key in X_METRIC_FIELDS
            and isinstance(value, int)
            and not isinstance(value, bool)
            and value >= 0
        }
        try:
            parsed_published_at = datetime.fromisoformat(
                str(post.get("created_at", "")).replace("Z", "+00:00")
            )
            published_at = (
                parsed_published_at.astimezone(UTC).replace(tzinfo=None)
                if parsed_published_at.tzinfo
                else parsed_published_at
            )
        except ValueError:
            published_at = None

        research_post = posts_by_id.get(post_id)
        if research_post is None:
            research_post = ResearchPost(
                platform="x",
                platform_post_id=post_id,
                first_observed_at=now,
            )
            session.add(research_post)
            posts_by_id[post_id] = research_post
        research_post.post_url = f"https://x.com/{username}/status/{post_id}"
        research_post.text = str(post.get("text", ""))[:10000]
        research_post.published_at = published_at
        research_post.last_observed_at = now
        research_post.expires_at = expires_at
        pending_snapshots.append((research_post, normalized_metrics))
        observed_count += 1

    session.flush()
    session.add_all(
        [
            ResearchPostMetricSnapshot(
                research_post_id=research_post.id,
                metrics=metrics,
                observed_at=now,
                expires_at=expires_at,
            )
            for research_post, metrics in pending_snapshots
        ]
    )

    record_audit_event(
        session,
        event_type="research.x.posts_synced",
        entity_type="research_posts",
        entity_id="x",
        summary="Synced the connected user's own X posts for research",
        details={"posts_observed": observed_count},
    )
    if sync_state is None:
        sync_state = WorkspaceMemory(
            memory_type="x_research_sync",
            content=now.isoformat(),
        )
        session.add(sync_state)
    else:
        sync_state.content = now.isoformat()
    session.commit()
    return XResearchSyncData(
        account_name=profile.get("name", username),
        username=username,
        posts_observed=observed_count,
        observed_at=now,
    )


@router.delete("/x/data")
def delete_own_x_research_data(
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, int | bool]:
    posts = session.scalars(
        select(ResearchPost).where(ResearchPost.platform == "x")
    ).all()
    post_ids = [post.id for post in posts]
    evidence_ids = {f"x-post-{post_id}" for post_id in post_ids}
    runs = session.scalars(select(ResearchRun)).all()
    affected_runs = [
        run
        for run in runs
        if any(item.get("id") in evidence_ids for item in run.evidence_catalog)
    ]
    affected_run_ids = [run.id for run in affected_runs]
    if affected_run_ids:
        session.execute(
            delete(ResearchFeedback).where(ResearchFeedback.run_id.in_(affected_run_ids))
        )
        for research_run in affected_runs:
            session.delete(research_run)

    ideas = session.scalars(select(ContentIdea)).all()
    for idea in ideas:
        if isinstance(idea.citations, list):
            filtered_citations = [
                citation
                for citation in idea.citations
                if not isinstance(citation, dict)
                or citation.get("id") not in evidence_ids
            ]
            if filtered_citations != idea.citations:
                idea.citations = filtered_citations

    if post_ids:
        session.execute(
            delete(ResearchPostMetricSnapshot).where(
                ResearchPostMetricSnapshot.research_post_id.in_(post_ids)
            )
        )
        session.execute(delete(ResearchPost).where(ResearchPost.id.in_(post_ids)))
    record_audit_event(
        session,
        event_type="research.x.data_deleted",
        entity_type="research_posts",
        entity_id="x",
        summary="Deleted stored own-account X research data",
        details={
            "posts_deleted": len(post_ids),
            "research_runs_deleted": len(affected_run_ids),
        },
    )
    session.commit()
    return {
        "deleted": True,
        "posts_deleted": len(post_ids),
        "research_runs_deleted": len(affected_run_ids),
    }


@router.post("/runs", response_model=ResearchRunData)
async def create_research_run(
    payload: ResearchRunRequest,
    session: Annotated[Session, Depends(get_db)],
) -> ResearchRun:
    now = _now_utc_naive()
    purge_expired_research(session, now)
    try:
        evidence, performance, memory, feedback = build_research_evidence(
            session,
            payload.question,
            payload.source_item_ids,
            payload.include_own_x_posts,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    if payload.include_web_search:
        try:
            evidence.extend(await TavilySearchService().search(payload.question))
        except WebSearchError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
        evidence = limit_research_evidence(evidence)

    if not evidence:
        raise HTTPException(
            status_code=422,
            detail=(
                "No workspace evidence was found. Add or select source material, "
                "record publication metrics, sync your own X posts, or enable web search."
            ),
        )

    try:
        report = await llm_service.generate_research_report(
            payload.question,
            evidence,
            performance,
            memory,
            feedback,
            get_strategy(session),
        )
    except LLMGenerationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    valid_ids = {item["id"] for item in evidence}
    for entry in [*report["findings"], *report["recommendations"]]:
        if any(cited_id not in valid_ids for cited_id in entry["evidence_ids"]):
            raise HTTPException(
                status_code=502,
                detail="The AI returned a citation that is not part of this research run.",
            )

    research_run = ResearchRun(
        question=payload.question,
        summary=report["summary"][:5000],
        findings=report["findings"],
        recommendations=report["recommendations"],
        evidence_catalog=evidence,
        created_at=now,
        expires_at=now + RESEARCH_RETENTION,
    )
    session.add(research_run)
    session.commit()
    session.refresh(research_run)
    return research_run


@router.get("/runs", response_model=list[ResearchRunData])
def list_research_runs(
    session: Annotated[Session, Depends(get_db)],
    limit: int = Query(default=20, ge=1, le=50),
) -> list[ResearchRun]:
    purge_expired_research(session)
    session.commit()
    return list(
        session.scalars(
            select(ResearchRun)
            .order_by(ResearchRun.created_at.desc(), ResearchRun.id.desc())
            .limit(limit)
        ).all()
    )


@router.delete("/runs/{run_id}")
def delete_research_run(
    run_id: int,
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, bool]:
    research_run = session.get(ResearchRun, run_id)
    if research_run is None:
        raise HTTPException(status_code=404, detail="Research run not found.")
    session.execute(
        delete(ResearchFeedback).where(ResearchFeedback.run_id == run_id)
    )
    session.delete(research_run)
    session.commit()
    return {"deleted": True}


@router.put("/runs/{run_id}/feedback", response_model=ResearchFeedbackData)
def save_research_feedback(
    run_id: int,
    payload: ResearchFeedbackUpdate,
    session: Annotated[Session, Depends(get_db)],
) -> ResearchFeedback:
    research_run = session.get(ResearchRun, run_id)
    if research_run is None:
        raise HTTPException(status_code=404, detail="Research run not found.")
    feedback = session.scalar(
        select(ResearchFeedback).where(ResearchFeedback.run_id == run_id)
    )
    if feedback is None:
        feedback = ResearchFeedback(
            run_id=run_id,
            rating=payload.rating,
            note=payload.note,
        )
        session.add(feedback)
    else:
        feedback.rating = payload.rating
        feedback.note = payload.note
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            status_code=409,
            detail="Could not save feedback; reload this research result and try again.",
        ) from None
    session.refresh(feedback)
    return feedback


@router.post("/runs/{run_id}/recommendations/{recommendation_index}/idea")
def create_idea_from_recommendation(
    run_id: int,
    recommendation_index: int,
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, int]:
    research_run = session.get(ResearchRun, run_id)
    if research_run is None:
        raise HTTPException(status_code=404, detail="Research run not found.")
    if not 0 <= recommendation_index < len(research_run.recommendations):
        raise HTTPException(status_code=404, detail="Recommendation not found.")

    recommendation = research_run.recommendations[recommendation_index]
    evidence_by_id = {
        item["id"]: item for item in research_run.evidence_catalog
    }
    citations = [
        {
            "id": evidence_id,
            "title": evidence_by_id[evidence_id]["title"],
            "url": evidence_by_id[evidence_id].get("url", ""),
            "kind": evidence_by_id[evidence_id]["kind"],
        }
        for evidence_id in recommendation["evidence_ids"]
        if evidence_id in evidence_by_id
    ]
    idea = ContentIdea(
        title=recommendation["title"][:200],
        summary=recommendation["rationale"][:4000],
        proposed_angle=recommendation["draft_brief"][:1000],
        source_type="research_agent",
        source_ref=f"research_run:{run_id}:recommendation:{recommendation_index}",
        citations=citations,
        relevance_score=0,
        status="idea",
    )
    session.add(idea)
    session.flush()
    record_audit_event(
        session,
        event_type="research.recommendation.saved_as_idea",
        entity_type="content_idea",
        entity_id=str(idea.id),
        summary="Research recommendation saved as a content idea",
        details={"research_run_id": run_id, "citations": citations},
    )
    session.commit()
    session.refresh(idea)
    return {"idea_id": idea.id}
