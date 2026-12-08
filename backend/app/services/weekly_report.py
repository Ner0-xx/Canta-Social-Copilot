import logging
from collections import defaultdict
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.models import (
    ContentDraft,
    ContentIdea,
    ContentPillar,
    PlatformPublication,
    PublicationMetricSnapshot,
    WeeklyReport,
)

logger = logging.getLogger(__name__)

CHECKPOINTS = ("24h", "7d", "30d", "90d")
PLATFORMS = ("x", "linkedin")
REPORT_WINDOW = timedelta(days=7)
MIN_COMPARISON_POSTS = 3


def _as_utc_naive(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value
    return value.astimezone(UTC).replace(tzinfo=None)


def _interactions(row) -> int:
    return row.reactions + row.comments + row.reposts + row.clicks


def _rate(impressions: int, interactions: int) -> str:
    if impressions == 0:
        return "not available (no impressions recorded)"
    return f"{interactions / impressions:.2%}"


def _build_report_text(rows, start_time: datetime, end_time: datetime) -> str:
    lines = [
        "Weekly analytics report",
        f"Snapshot update window: {start_time.isoformat()} UTC to {end_time.isoformat()} UTC.",
        "Each entry is the latest saved cumulative snapshot for its checkpoint that was "
        "recorded or edited during this window. Checkpoints and platforms are kept separate; "
        "late entries are shown but excluded from supported comparisons.",
        "Tracked interactions equal reactions + comments + reposts + clicks. "
        "Interaction rate is tracked interactions divided by impressions.",
    ]
    if not rows:
        lines.append(
            "No publication metric snapshots were recorded or edited in this window. "
            "There is not enough new measurement evidence to identify performance trends."
        )
        return "\n".join(lines)

    by_checkpoint_platform: dict[tuple[str, str], list] = defaultdict(list)
    by_format: dict[tuple[str, str, str], list] = defaultdict(list)
    by_pillar: dict[tuple[str, str, str], list] = defaultdict(list)
    for row in rows:
        platform = row.platform.lower()
        by_checkpoint_platform[(row.checkpoint, platform)].append(row)
        by_format[(row.checkpoint, platform, row.variant_type or "post")].append(row)
        if row.pillar_name:
            by_pillar[(row.checkpoint, platform, row.pillar_name)].append(row)

    lines.append("Snapshot totals by checkpoint and platform:")
    for checkpoint in CHECKPOINTS:
        for platform in PLATFORMS:
            group = by_checkpoint_platform.get((checkpoint, platform), [])
            if not group:
                continue
            impressions = sum(row.impressions for row in group)
            interactions = sum(_interactions(row) for row in group)
            late = sum(row.is_late for row in group)
            lines.append(
                f"- {checkpoint}, {platform}: {len(group)} publications updated; "
                f"{impressions} impressions; {interactions} tracked interactions; "
                f"aggregate interaction rate {_rate(impressions, interactions)}; "
                f"{late} late-entered."
            )

    for label, grouped in (("format", by_format), ("content pillar", by_pillar)):
        lines.append(f"Comparable {label} groups (same platform and checkpoint):")
        for checkpoint in CHECKPOINTS:
            for platform in PLATFORMS:
                candidates = []
                for (group_checkpoint, group_platform, name), group in grouped.items():
                    if group_checkpoint != checkpoint or group_platform != platform:
                        continue
                    impressions = sum(row.impressions for row in group)
                    interactions = sum(_interactions(row) for row in group)
                    late = sum(row.is_late for row in group)
                    rate = _rate(impressions, interactions)
                    lines.append(
                        f"- {checkpoint}, {platform}, {name}: {len(group)} publications; "
                        f"{impressions} impressions; {interactions} tracked interactions; "
                        f"interaction rate {rate}; {late} late-entered."
                    )
                    if (
                        len(group) >= MIN_COMPARISON_POSTS
                        and late == 0
                        and impressions > 0
                    ):
                        candidates.append(
                            (name, interactions / impressions, len(group), rate)
                        )
                if len(candidates) >= 2:
                    best = max(candidates, key=lambda candidate: candidate[1])
                    weakest = min(candidates, key=lambda candidate: candidate[1])
                    lines.append(
                        f"- Directional {label} signal for {platform} at {checkpoint}: "
                        f"{best[0]} is highest ({best[3]}, {best[2]} publications); "
                        f"{weakest[0]} is lowest ({weakest[3]}, {weakest[2]} publications)."
                    )

    seven_day_rows = [
        row for row in rows if row.checkpoint == "7d" and row.impressions > 0
    ]
    if seven_day_rows:
        top = max(seven_day_rows, key=lambda row: row.impressions)
        lines.append(
            f"Highest-impression 7-day snapshot in this update window: "
            f"{top.platform} — {top.title or 'Untitled post'} "
            f"({top.impressions} impressions). This is an impressions ranking, "
            "not a cross-platform engagement winner."
        )

    comparable_count = sum(
        1
        for group in by_checkpoint_platform.values()
        if len(group) >= MIN_COMPARISON_POSTS
    )
    if comparable_count == 0:
        lines.append(
            "Next step: continue recording comparable checkpoint metrics. No group in this "
            "window reached the minimum of three publications for a supported comparison."
        )
    else:
        lines.append(
            "Use the group comparisons as directional evidence only; observational results "
            "do not establish causation."
        )
    lines.append(
        "Audience-question themes, engagement opportunities, and AI-generated post ideas "
        "are not inferred by this metrics-only report."
    )
    return "\n".join(lines)


def build_weekly_report(
    session: Session, as_of: datetime | None = None
) -> WeeklyReport:
    end_time = _as_utc_naive(as_of or datetime.now(UTC))
    start_time = end_time - REPORT_WINDOW
    rows = session.execute(
        select(
            PublicationMetricSnapshot.checkpoint,
            PublicationMetricSnapshot.impressions,
            PublicationMetricSnapshot.reactions,
            PublicationMetricSnapshot.comments,
            PublicationMetricSnapshot.reposts,
            PublicationMetricSnapshot.clicks,
            PublicationMetricSnapshot.is_late,
            PlatformPublication.platform,
            PlatformPublication.platform_post_id,
            ContentDraft.variant_type,
            ContentDraft.title,
            ContentPillar.name.label("pillar_name"),
        )
        .join(
            PlatformPublication,
            PublicationMetricSnapshot.publication_id == PlatformPublication.id,
        )
        .join(ContentDraft, PlatformPublication.draft_id == ContentDraft.id)
        .join(ContentIdea, ContentDraft.idea_id == ContentIdea.id)
        .outerjoin(ContentPillar, ContentIdea.pillar_id == ContentPillar.id)
        .where(
            PublicationMetricSnapshot.recorded_at >= start_time,
            PublicationMetricSnapshot.recorded_at <= end_time,
            PlatformPublication.status.in_(("published", "manual_confirmed")),
        )
        .order_by(PublicationMetricSnapshot.checkpoint, PlatformPublication.platform)
    ).all()

    seven_day_rows = [row for row in rows if row.checkpoint == "7d"]
    top_seven_day_row = (
        max(seven_day_rows, key=lambda row: row.impressions)
        if seven_day_rows
        else None
    )
    report = WeeklyReport(
        week_start=start_time,
        week_end=end_time,
        total_impressions=sum(row.impressions for row in seven_day_rows),
        total_reactions=sum(row.reactions for row in seven_day_rows),
        top_post_id=(
            top_seven_day_row.platform_post_id or None if top_seven_day_row else None
        ),
        insights_text=_build_report_text(rows, start_time, end_time),
    )
    session.add(report)
    session.commit()
    session.refresh(report)
    return report


def generate_weekly_report() -> None:
    with SessionLocal() as bootstrap_session:
        bootstrap_session.info["is_worker"] = True
        workspace_ids = bootstrap_session.connection().execute(
            text("SELECT id FROM workspaces ORDER BY id")
        ).scalars().all()

    for workspace_id in workspace_ids:
        with SessionLocal() as session:
            session.info["workspace_id"] = workspace_id
            session.info["is_worker"] = True
            report = build_weekly_report(session)
        logger.info(
            "Weekly snapshot report generated for workspace %s: ID %s",
            workspace_id,
            report.id,
        )
