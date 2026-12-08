from datetime import datetime, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.models import (
    ContentDraft,
    ContentIdea,
    ContentPillar,
    PlatformPublication,
    PublicationMetricSnapshot,
    Workspace,
)
from app.services.weekly_report import build_weekly_report


def _publication_with_snapshot(
    session: Session,
    *,
    as_of: datetime,
    title: str,
    platform: str,
    post_id: str,
    checkpoint: str,
    impressions: int,
    reactions: int,
    recorded_at: datetime,
    is_late: bool = False,
) -> None:
    pillar = ContentPillar(name="Practical education")
    session.add(pillar)
    session.flush()
    idea = ContentIdea(title=title, pillar_id=pillar.id)
    session.add(idea)
    session.flush()
    draft = ContentDraft(
        idea_id=idea.id,
        platform=platform,
        variant_type="post",
        title=title,
    )
    session.add(draft)
    session.flush()
    publication = PlatformPublication(
        draft_id=draft.id,
        platform=platform,
        platform_post_id=post_id,
        status="published",
        published_at=as_of - timedelta(days=14),
    )
    session.add(publication)
    session.flush()
    session.add(
        PublicationMetricSnapshot(
            publication_id=publication.id,
            checkpoint=checkpoint,
            impressions=impressions,
            reactions=reactions,
            comments=0,
            reposts=0,
            clicks=0,
            recorded_at=recorded_at,
            is_late=is_late,
        )
    )


def test_weekly_report_uses_recent_snapshot_updates_without_mixing_checkpoints():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    as_of = datetime(2026, 1, 8, 12)

    with Session(engine) as session:
        workspace = Workspace(owner_user_id="weekly-test-user")
        session.add(workspace)
        session.commit()
        session.info["workspace_id"] = workspace.id
        _publication_with_snapshot(
            session,
            as_of=as_of,
            title="Seven-day post",
            platform="x",
            post_id="x-7d",
            checkpoint="7d",
            impressions=500,
            reactions=50,
            recorded_at=as_of - timedelta(days=1),
        )
        _publication_with_snapshot(
            session,
            as_of=as_of,
            title="Twenty-four-hour post",
            platform="x",
            post_id="x-24h",
            checkpoint="24h",
            impressions=100,
            reactions=10,
            recorded_at=as_of - timedelta(days=1),
        )
        _publication_with_snapshot(
            session,
            as_of=as_of,
            title="Late seven-day post",
            platform="x",
            post_id="x-late",
            checkpoint="7d",
            impressions=1000,
            reactions=100,
            recorded_at=as_of - timedelta(days=1),
            is_late=True,
        )
        _publication_with_snapshot(
            session,
            as_of=as_of,
            title="Old metric update",
            platform="linkedin",
            post_id="linkedin-old",
            checkpoint="7d",
            impressions=9000,
            reactions=900,
            recorded_at=as_of - timedelta(days=8),
        )
        session.commit()

        report = build_weekly_report(session, as_of)

        assert report.total_impressions == 1500
        assert report.total_reactions == 150
        assert report.top_post_id == "x-late"
        assert "24h, x: 1 publications updated; 100 impressions" in report.insights_text
        assert "7d, x: 2 publications updated; 1500 impressions" in report.insights_text
        assert "1 late-entered" in report.insights_text
        assert "Old metric update" not in report.insights_text
        assert "Snapshot update window:" in report.insights_text


def test_weekly_report_explains_when_no_snapshots_were_updated():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        workspace = Workspace(owner_user_id="weekly-empty-test-user")
        session.add(workspace)
        session.commit()
        session.info["workspace_id"] = workspace.id
        report = build_weekly_report(session, datetime(2026, 1, 8, 12))

        assert report.total_impressions == 0
        assert report.total_reactions == 0
        assert report.top_post_id is None
        assert "No publication metric snapshots were recorded or edited" in report.insights_text
