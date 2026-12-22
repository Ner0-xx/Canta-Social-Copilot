import asyncio
import logging
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import String, and_, case, cast, func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import (
    AppSettings,
    ContentDraft,
    ContentIdea,
    OAuthConnection,
    PlatformPublication,
    ScheduledJob,
    SourceItem,
)
from app.policy import ActionType, PolicyContext, ReleaseLevel, evaluate_action
from app.routers.strategy import get_strategy
from app.schemas import (
    ContentDraftCreate,
    ContentDraftData,
    ContentIdeaCreate,
    ContentIdeaData,
    ContentStatusUpdate,
    DraftUpdateRequest,
)
from app.services.audit import record_audit_event
from app.services.content_intelligence import build_performance_context
from app.services.draft_image import DraftImageError, load_draft_image
from app.services.linkedin import LinkedInService
from app.services.llm import LLMGenerationError, LLMService
from app.services.quality import evaluate_draft_quality
from app.services.token_crypto import TokenEncryptionError, decrypt_token
from app.services.x_oauth import XCredentialError, get_valid_x_access_token
from app.services.x_service import XAPIError, XService
from app.supabase_client import get_supabase

router = APIRouter(prefix="/content", tags=["content"])
llm_service = LLMService()
logger = logging.getLogger(__name__)

VALID_STATUSES = {"idea", "draft", "in_review", "approved", "scheduled", "published", "rejected"}


def _validate_status(status: str) -> str:
    if status not in VALID_STATUSES:
        raise HTTPException(status_code=422, detail="Unsupported workflow status")
    return status


class GenerateIdeasRequest(BaseModel):
    source_item_id: int | None = None
    topic_title: str = Field(default="")
    topic_content: str = Field(default="")


class QualityCheckResponse(BaseModel):
    score: float
    warnings: list[str]


class ContentOverviewJob(BaseModel):
    id: int
    draft_id: int
    platform: str
    scheduled_at: datetime
    title: str
    body: str


class ContentOverviewSummary(BaseModel):
    pending_review_count: int
    approved_count: int
    published_count: int
    attention_count: int
    upcoming_jobs_count: int
    upcoming_jobs: list[ContentOverviewJob]


class ManualXPublicationRequest(BaseModel):
    post_url: str = Field(min_length=1, max_length=500)


@router.post("/ideas", response_model=ContentIdeaData)
def create_idea(payload: ContentIdeaCreate, session: Session = Depends(get_db)) -> ContentIdea:
    idea = ContentIdea(
        title=payload.title,
        summary=payload.summary,
        source_type=payload.source_type,
        source_ref=payload.source_ref,
        pillar_id=payload.pillar_id,
        audience_id=payload.audience_id,
        relevance_score=payload.relevance_score,
        proposed_angle=payload.proposed_angle,
    )
    session.add(idea)
    record_audit_event(
        session,
        event_type="content.idea.created",
        entity_type="content_idea",
        entity_id=str(idea.id),
        summary="Idea created",
        details={"title": idea.title},
    )
    session.commit()
    session.refresh(idea)
    return idea


@router.get("/ideas", response_model=list[ContentIdeaData])
def list_ideas(
    limit: int | None = Query(default=None, ge=1, le=100),
    cursor_id: int | None = Query(default=None, ge=1),
    session: Session = Depends(get_db),
) -> list[ContentIdea]:
    query = (
        select(ContentIdea)
        .where(ContentIdea.status != "archived")
        .order_by(ContentIdea.id.desc())
    )
    if cursor_id is not None:
        if limit is None:
            raise HTTPException(
                status_code=422,
                detail="A limit is required when using a pagination cursor.",
            )
        query = query.where(ContentIdea.id < cursor_id)
    if limit is not None:
        query = query.limit(limit)
    return list(session.scalars(query).all())


@router.delete("/ideas/{idea_id}")
def archive_idea(
    idea_id: int, session: Annotated[Session, Depends(get_db)]
) -> dict[str, bool]:
    idea = session.get(ContentIdea, idea_id)
    if idea is None:
        raise HTTPException(status_code=404, detail="Idea not found")
    if idea.status != "archived":
        idea.status = "archived"
        record_audit_event(
            session,
            event_type="content.idea.archived",
            entity_type="content_idea",
            entity_id=str(idea.id),
            summary="Idea removed from the Ideas workspace",
            details={"title": idea.title},
        )
        session.commit()
    return {"archived": True}


@router.post("/ideas/generate", response_model=list[ContentIdeaData])
async def generate_ideas_from_source(
    payload: GenerateIdeasRequest, session: Session = Depends(get_db)
) -> list[ContentIdea]:
    title = payload.topic_title
    content = payload.topic_content

    if payload.source_item_id:
        item = session.get(SourceItem, payload.source_item_id)
        if item:
            title = item.title
            content = item.content

    if not title and not content:
        raise HTTPException(status_code=400, detail="Provide source_item_id or topic_title/content")

    strategy = get_strategy(session)
    
    performance_context = build_performance_context(session)

    try:
        generated = await llm_service.generate_ideas(
            title, content, strategy, performance_context
        )
    except LLMGenerationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    created_ideas: list[ContentIdea] = []
    for data in generated:
        idea = ContentIdea(
            title=data.get("title", f"Idea from {title}"),
            summary=data.get("summary", ""),
            proposed_angle=data.get("proposed_angle", ""),
            relevance_score=float(data.get("relevance_score", 85.0)),
            source_type="generated",
            source_ref=title[:100],
            pillar_id=data.get("pillar_id"),
            audience_id=data.get("audience_id"),
            status="idea",
        )
        session.add(idea)
        created_ideas.append(idea)

    record_audit_event(
        session,
        event_type="content.ideas.generated",
        entity_type="content_idea",
        entity_id="batch",
        summary="Generated content ideas using AI service",
        details={"count": len(created_ideas), "source": title},
    )
    session.commit()
    for idea in created_ideas:
        session.refresh(idea)
    return created_ideas


@router.post("/ideas/{idea_id}/generate-drafts", response_model=list[ContentDraftData])
async def generate_drafts_for_idea(
    idea_id: int, session: Session = Depends(get_db)
) -> list[ContentDraft]:
    idea = session.get(ContentIdea, idea_id)
    if idea is None:
        raise HTTPException(status_code=404, detail="Idea not found")
    if idea.status == "archived":
        raise HTTPException(
            status_code=409, detail="Archived ideas cannot be used to generate drafts"
        )

    strategy = get_strategy(session)
    performance_context = build_performance_context(session)
    try:
        draft_data = await llm_service.generate_draft_variants(
            idea.title,
            idea.summary,
            idea.proposed_angle,
            strategy,
            performance_context,
        )
    except LLMGenerationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    created_drafts: list[ContentDraft] = []

    # 1. X Single Post
    x_body = draft_data.get("x_post", "")
    qc_x = evaluate_draft_quality(x_body, "x", "post", strategy)
    x_draft = ContentDraft(
        idea_id=idea.id,
        platform="x",
        variant_type="post",
        title=f"X Post: {idea.title}",
        body=x_body,
        status="draft",
        quality_score=qc_x.score,
        warnings=qc_x.warnings,
    )
    session.add(x_draft)
    created_drafts.append(x_draft)

    # 2. X Thread
    x_thread_list = draft_data.get("x_thread", [])
    if isinstance(x_thread_list, list) and x_thread_list:
        thread_body = "\n\n---\n\n".join(x_thread_list)
        qc_thread = evaluate_draft_quality(thread_body, "x", "thread", strategy)
        thread_draft = ContentDraft(
            idea_id=idea.id,
            platform="x",
            variant_type="thread",
            title=f"X Thread: {idea.title}",
            body=thread_body,
            status="draft",
            quality_score=qc_thread.score,
            warnings=qc_thread.warnings,
        )
        session.add(thread_draft)
        created_drafts.append(thread_draft)

    # 3. LinkedIn Post
    li_body = draft_data.get("linkedin_post", "")
    qc_li = evaluate_draft_quality(li_body, "linkedin", "post", strategy)
    li_draft = ContentDraft(
        idea_id=idea.id,
        platform="linkedin",
        variant_type="post",
        title=f"LinkedIn: {idea.title}",
        body=li_body,
        status="draft",
        quality_score=qc_li.score,
        warnings=qc_li.warnings,
    )
    session.add(li_draft)
    created_drafts.append(li_draft)

    idea.status = "draft"
    record_audit_event(
        session,
        event_type="content.drafts.generated",
        entity_type="content_idea",
        entity_id=str(idea.id),
        summary="Auto-generated platform draft variants",
        details={"idea_id": idea.id, "count": len(created_drafts)},
    )
    session.commit()
    for d in created_drafts:
        session.refresh(d)
    return created_drafts


@router.get("/drafts", response_model=list[ContentDraftData])
def list_drafts(
    limit: int | None = Query(default=None, ge=1, le=100),
    cursor_id: int | None = Query(default=None, ge=1),
    platform: Literal["x", "linkedin"] | None = None,
    session: Session = Depends(get_db),
) -> list[ContentDraft]:
    query = select(ContentDraft)
    if platform:
        query = query.where(ContentDraft.platform == platform)
    query = query.order_by(ContentDraft.id.desc())
    if cursor_id is not None:
        if limit is None:
            raise HTTPException(
                status_code=422,
                detail="A limit is required when using a pagination cursor.",
            )
        query = query.where(ContentDraft.id < cursor_id)
    if limit is not None:
        query = query.limit(limit)
    return list(session.scalars(query).all())


@router.get("/summary", response_model=ContentOverviewSummary)
def get_content_overview_summary(
    session: Session = Depends(get_db),
) -> ContentOverviewSummary:
    counts = session.execute(
        select(
            func.coalesce(
                func.sum(case((ContentDraft.status == "in_review", 1), else_=0)),
                0,
            ),
            func.coalesce(
                func.sum(case((ContentDraft.status == "approved", 1), else_=0)),
                0,
            ),
            func.coalesce(
                func.sum(case((ContentDraft.status == "published", 1), else_=0)),
                0,
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            and_(
                                ContentDraft.status.not_in(("published", "rejected")),
                                cast(ContentDraft.warnings, String) != "[]",
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
        )
    ).one()
    job_rows = session.execute(
        select(
            ScheduledJob.id,
            ScheduledJob.draft_id,
            ScheduledJob.platform,
            ScheduledJob.scheduled_at,
            ContentDraft.title,
            ContentDraft.body,
            func.count(ScheduledJob.id).over(),
        )
        .join(ContentDraft, ScheduledJob.draft_id == ContentDraft.id)
        .where(ScheduledJob.status == "pending")
        .order_by(ScheduledJob.scheduled_at, ScheduledJob.id)
        .limit(3)
    ).all()
    upcoming_jobs = [
        ContentOverviewJob(
            id=job_id,
            draft_id=draft_id,
            platform=platform,
            scheduled_at=scheduled_at,
            title=title,
            body=body,
        )
        for job_id, draft_id, platform, scheduled_at, title, body, _total in job_rows
    ]

    return ContentOverviewSummary(
        pending_review_count=counts[0],
        approved_count=counts[1],
        published_count=counts[2],
        attention_count=counts[3],
        upcoming_jobs_count=job_rows[0][6] if job_rows else 0,
        upcoming_jobs=upcoming_jobs,
    )


@router.delete("/drafts/{draft_id}")
def delete_draft(
    draft_id: int, session: Annotated[Session, Depends(get_db)]
) -> dict[str, bool]:
    draft = session.get(ContentDraft, draft_id)
    if draft is None:
        raise HTTPException(status_code=404, detail="Draft not found")

    if draft.status in {"scheduled", "published"}:
        raise HTTPException(
            status_code=409,
            detail="Only unpublished drafts without an active schedule can be deleted.",
        )

    scheduled_jobs = list(
        session.scalars(select(ScheduledJob).where(ScheduledJob.draft_id == draft.id)).all()
    )
    if any(job.status == "pending" for job in scheduled_jobs):
        raise HTTPException(
            status_code=409,
            detail="Cancel this draft's pending schedule before deleting it.",
        )

    if session.scalar(
        select(PlatformPublication.id).where(PlatformPublication.draft_id == draft.id).limit(1)
    ):
        raise HTTPException(
            status_code=409,
            detail="Drafts with publication records cannot be deleted.",
        )

    record_audit_event(
        session,
        event_type="content.draft.deleted",
        entity_type="content_draft",
        entity_id=str(draft.id),
        summary="Draft deleted",
        details={"title": draft.title, "platform": draft.platform, "status": draft.status},
    )
    for job in scheduled_jobs:
        session.delete(job)
    session.delete(draft)
    session.commit()
    return {"deleted": True}


@router.post("/ideas/{idea_id}/drafts", response_model=ContentDraftData)
def create_draft(
    idea_id: int, payload: ContentDraftCreate, session: Session = Depends(get_db)
) -> ContentDraft:
    idea = session.get(ContentIdea, idea_id)
    if idea is None:
        raise HTTPException(status_code=404, detail="Idea not found")
    if idea.status == "archived":
        raise HTTPException(
            status_code=409, detail="Archived ideas cannot be used to create drafts"
        )

    strategy = get_strategy(session)
    qc = evaluate_draft_quality(payload.body, payload.platform, payload.variant_type, strategy)

    draft = ContentDraft(
        idea_id=idea.id,
        platform=payload.platform,
        variant_type=payload.variant_type,
        title=payload.title,
        body=payload.body,
        image_path=payload.image_path,
        quality_score=qc.score,
        warnings=qc.warnings,
    )
    session.add(draft)
    record_audit_event(
        session,
        event_type="content.draft.created",
        entity_type="content_draft",
        entity_id=str(draft.id),
        summary="Draft created",
        details={"idea_id": idea.id, "platform": payload.platform},
    )
    session.commit()
    session.refresh(draft)
    return draft


@router.post("/drafts/{draft_id}/check", response_model=QualityCheckResponse)
def check_draft_quality(
    draft_id: int, session: Session = Depends(get_db)
) -> QualityCheckResponse:
    draft = session.get(ContentDraft, draft_id)
    if draft is None:
        raise HTTPException(status_code=404, detail="Draft not found")

    strategy = get_strategy(session)
    qc = evaluate_draft_quality(draft.body, draft.platform, draft.variant_type, strategy)
    draft.quality_score = qc.score
    draft.warnings = qc.warnings
    session.commit()
    return QualityCheckResponse(score=qc.score, warnings=qc.warnings)


@router.post("/drafts/{draft_id}/transition", response_model=ContentDraftData)
def transition_draft(
    draft_id: int, payload: ContentStatusUpdate, session: Session = Depends(get_db)
) -> ContentDraft:
    draft = session.get(ContentDraft, draft_id)
    if draft is None:
        raise HTTPException(status_code=404, detail="Draft not found")

    new_status = _validate_status(payload.status)

    # Invalidate approval if status is reverted or edited
    draft.status = new_status
    record_audit_event(
        session,
        event_type="content.draft.transitioned",
        entity_type="content_draft",
        entity_id=str(draft.id),
        summary="Draft status updated",
        details={"status": draft.status},
    )
    session.commit()
    session.refresh(draft)
    return draft


@router.put("/drafts/{draft_id}", response_model=ContentDraftData)
def update_draft(
    draft_id: int, payload: DraftUpdateRequest, session: Session = Depends(get_db)
) -> ContentDraft:
    draft = session.get(ContentDraft, draft_id)
    if draft is None:
        raise HTTPException(status_code=404, detail="Draft not found")

    if payload.title is not None:
        draft.title = payload.title
    if payload.image_path is not None:
        draft.image_path = payload.image_path
    if payload.experiment_id is not None:
        draft.experiment_id = payload.experiment_id
    if payload.experiment_variant is not None:
        draft.experiment_variant = payload.experiment_variant
    if payload.body is not None:
        draft.body = payload.body
        
        # If the body changes, we should invalidate approval
        if draft.status in {"approved", "scheduled"}:
            draft.status = "draft"
            
    draft.version += 1

    record_audit_event(
        session,
        event_type="content.draft.updated",
        entity_type="content_draft",
        entity_id=str(draft.id),
        summary="Draft edited",
        details={"version": draft.version, "status": draft.status},
    )
    session.commit()
    session.refresh(draft)
    return draft


@router.post("/drafts/{draft_id}/image", response_model=ContentDraftData)
async def upload_draft_image(
    draft_id: int,
    response: Response,
    file: Annotated[UploadFile, File(...)],
    session: Annotated[Session, Depends(get_db)],
) -> ContentDraft:
    draft = session.get(ContentDraft, draft_id)
    if draft is None:
        raise HTTPException(status_code=404, detail="Draft not found")

    allowed_extensions = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
    ext = Path(file.filename or "").suffix.lower()
    if ext not in allowed_extensions:
        raise HTTPException(
            status_code=415,
            detail="Upload a JPEG, PNG, GIF, or WebP image.",
        )
    filename = f"{uuid.uuid4()}{ext}"
    workspace_id = session.info["workspace_id"]
    storage_path = f"{workspace_id}/{filename}"
    file_bytes = await file.read()
    storage_mode = "supabase"
    storage_notice = "Image uploaded to Supabase."

    try:
        supabase = get_supabase()
    except Exception:
        logger.exception("Could not initialize Supabase Storage client for image upload.")
        supabase = None
        storage_mode = "local_fallback"
        storage_notice = (
            "Supabase upload failed; redirecting to local storage. "
            "Image was saved locally."
        )

    if supabase:
        try:
            supabase.storage.from_("images").upload(
                path=storage_path,
                file=file_bytes,
                file_options={"content-type": file.content_type},
            )
            draft.image_path = f"supabase://{storage_path}"
        except Exception:
            logger.exception(
                "Supabase image upload failed for draft %s; falling back to local storage.",
                draft.id,
            )
            storage_mode = "local_fallback"
            storage_notice = (
                "Supabase upload failed; redirecting to local storage. "
                "Image was saved locally."
            )
    else:
        if storage_mode != "local_fallback":
            storage_mode = "local"
            storage_notice = (
                "Supabase is not configured; image was saved to local storage."
            )

    if storage_mode != "supabase":
        filepath = Path("data/uploads") / workspace_id / filename
        try:
            await asyncio.to_thread(filepath.parent.mkdir, parents=True, exist_ok=True)
            await asyncio.to_thread(filepath.write_bytes, file_bytes)
        except OSError as exc:
            logger.exception("Could not save draft image to local storage.")
            raise HTTPException(
                status_code=500,
                detail="Image upload failed and the local-storage fallback could not save it.",
            ) from exc
        draft.image_path = f"local://{storage_path}"

    response.headers["X-Image-Storage"] = storage_mode
    response.headers["X-Image-Notice"] = storage_notice

    record_audit_event(
        session,
        event_type="content.draft.image_uploaded",
        entity_type="content_draft",
        entity_id=str(draft.id),
        summary="Draft image uploaded",
        details={"image_path": draft.image_path},
    )
    session.commit()
    session.refresh(draft)
    return draft


@router.get("/drafts/{draft_id}/image")
async def read_draft_image(
    draft_id: int,
    session: Annotated[Session, Depends(get_db)],
) -> Response:
    draft = session.get(ContentDraft, draft_id)
    if draft is None or not draft.image_path:
        raise HTTPException(status_code=404, detail="Draft image not found.")

    try:
        image_bytes, _filename, content_type = await load_draft_image(
            draft.image_path,
            expected_workspace_id=draft.workspace_id,
        )
    except DraftImageError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return Response(
        content=image_bytes,
        media_type=content_type,
        headers={"Cache-Control": "private, no-store"},
    )


@router.post("/drafts/{draft_id}/publish-manual", response_model=ContentDraftData)
def publish_manual(
    draft_id: int, session: Annotated[Session, Depends(get_db)]
) -> ContentDraft:
    draft = session.get(ContentDraft, draft_id)
    if draft is None:
        raise HTTPException(status_code=404, detail="Draft not found")

    if draft.status != "approved":
        raise HTTPException(
            status_code=400,
            detail="Only approved drafts can be published manually",
        )

    if draft.platform not in {"x", "linkedin"}:
        raise HTTPException(
            status_code=400,
            detail="Manual publishing is supported only for X and LinkedIn.",
        )

    settings = session.scalar(select(AppSettings).limit(1)) or AppSettings(
        release_level="observe", publishing_enabled=False
    )
    connection = session.query(OAuthConnection).filter_by(platform=draft.platform).first()
    if not connection or not connection.encrypted_tokens:
        raise HTTPException(
            status_code=409,
            detail=f"Connect {draft.platform.capitalize()} in Settings first.",
        )
    decision = evaluate_action(
        ActionType.API_PUBLISH,
        PolicyContext(
            release_level=ReleaseLevel.parse(settings.release_level),
            publishing_enabled=settings.publishing_enabled,
            approved=True,
            official_api=True,
            explicit_user_request=True,
        ),
    )
    if not decision.allowed:
        raise HTTPException(status_code=403, detail=decision.reason)
    try:
        if draft.platform == "x":
            access_token = asyncio.run(get_valid_x_access_token(connection, session))
            platform_post_id = asyncio.run(
                XService().publish_post(access_token, draft.body, draft.image_path)
            )
        else:
            if not connection.encrypted_tokens:
                raise HTTPException(
                    status_code=409, detail="Connect LinkedIn in Settings first."
                )
            if connection.expires_at and connection.expires_at <= datetime.now(UTC).replace(
                tzinfo=None
            ):
                raise HTTPException(
                    status_code=401,
                    detail="LinkedIn access token expired. Reconnect LinkedIn.",
                )
            platform_post_id = asyncio.run(
                LinkedInService().publish_post(
                    decrypt_token(connection.encrypted_tokens),
                    draft.body,
                    draft.image_path,
                )
            )
    except XAPIError as exc:
        status_code = exc.status_code if exc.status_code in {401, 403, 429} else 502
        raise HTTPException(status_code=status_code, detail=str(exc)) from exc
    except httpx.HTTPStatusError as exc:
        status_code = exc.response.status_code
        if status_code not in {401, 403, 429}:
            status_code = 502
        raise HTTPException(
            status_code=status_code,
            detail=f"{draft.platform.capitalize()} rejected the publish request.",
        ) from exc
    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Could not reach {draft.platform.capitalize()}. Try again shortly.",
        ) from exc
    except XCredentialError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except TokenEncryptionError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except DraftImageError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except OSError as exc:
        raise HTTPException(
            status_code=422,
            detail="The draft image could not be read. Re-upload it and try again.",
        ) from exc

    draft.status = "published"
    pub = PlatformPublication(
        draft_id=draft.id,
        platform=draft.platform,
        platform_post_id=platform_post_id,
        platform_post_url=(
            f"https://x.com/i/status/{platform_post_id}" if draft.platform == "x" else ""
        ),
        status="published",
    )
    session.add(pub)

    record_audit_event(
        session,
        event_type="content.draft.published",
        entity_type="content_draft",
        entity_id=str(draft.id),
        summary=f"Draft published to {draft.platform}",
        details={"platform": draft.platform, "post_id": platform_post_id},
    )
    session.commit()
    session.refresh(draft)
    return draft


@router.post("/drafts/{draft_id}/confirm-x-manual")
def confirm_x_manual_publication(
    draft_id: int,
    payload: ManualXPublicationRequest,
    session: Annotated[Session, Depends(get_db)],
) -> dict:
    draft = session.get(ContentDraft, draft_id)
    if draft is None:
        raise HTTPException(status_code=404, detail="Draft not found")
    if draft.platform != "x":
        raise HTTPException(
            status_code=400,
            detail="Manual link confirmation is currently supported only for X drafts.",
        )

    existing = session.query(PlatformPublication).filter_by(draft_id=draft.id).first()
    if existing:
        raise HTTPException(
            status_code=409,
            detail="This draft already has a recorded publication.",
        )
    if draft.status != "approved":
        raise HTTPException(status_code=400, detail="Only approved X drafts can be confirmed.")

    try:
        parsed_url = urlsplit(payload.post_url.strip())
        host = (parsed_url.hostname or "").lower()
        port = parsed_url.port
        match = re.fullmatch(
            r"/(?:[^/]+/status|i/status|i/web/status)/(\d+)/?",
            parsed_url.path,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Enter a valid X post URL.") from exc

    if (
        parsed_url.scheme != "https"
        or host not in {"x.com", "www.x.com", "twitter.com", "www.twitter.com"}
        or port not in {None, 443}
        or parsed_url.username is not None
        or parsed_url.password is not None
        or not match
    ):
        raise HTTPException(
            status_code=422,
            detail="Enter a post URL from x.com or twitter.com, such as https://x.com/username/status/123.",
        )

    post_id = match.group(1)
    post_already_linked = (
        session.query(PlatformPublication)
        .filter_by(platform="x", platform_post_id=post_id)
        .first()
    )
    if post_already_linked:
        raise HTTPException(
            status_code=409,
            detail="This X post is already linked to a publication.",
        )
    canonical_url = f"https://x.com/i/status/{post_id}"
    settings = session.scalar(select(AppSettings).limit(1)) or AppSettings(
        release_level="observe", publishing_enabled=False
    )
    decision = evaluate_action(
        ActionType.PREPARE_MANUAL_PUBLISH,
        PolicyContext(
            release_level=ReleaseLevel.parse(settings.release_level),
            publishing_enabled=settings.publishing_enabled,
            approved=True,
            explicit_user_request=True,
        ),
    )
    if not decision.allowed:
        raise HTTPException(status_code=403, detail=decision.reason)

    publication = PlatformPublication(
        draft_id=draft.id,
        platform="x",
        platform_post_id=post_id,
        platform_post_url=canonical_url,
        status="manual_confirmed",
    )
    draft.status = "published"
    session.add(publication)
    record_audit_event(
        session,
        event_type="content.draft.manually_published",
        entity_type="content_draft",
        entity_id=str(draft.id),
        summary="X post manually confirmed by user",
        details={"platform": "x", "post_id": post_id, "post_url": canonical_url},
    )
    session.commit()
    session.refresh(publication)
    return {
        "draft_id": draft.id,
        "draft_status": draft.status,
        "platform": publication.platform,
        "platform_post_id": publication.platform_post_id,
        "platform_post_url": publication.platform_post_url,
        "status": publication.status,
        "published_at": publication.published_at,
    }
