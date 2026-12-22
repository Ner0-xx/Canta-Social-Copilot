def test_create_and_list_ideas(client) -> None:
    response = client.post(
        "/api/content/ideas",
        json={
            "title": "Launch a practical leadership thread",
            "summary": "A short idea about leading with calm under pressure.",
            "source_type": "rss",
            "source_ref": "https://example.com/leadership",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "idea"
    assert payload["title"] == "Launch a practical leadership thread"

    listing = client.get("/api/content/ideas")
    assert listing.status_code == 200
    assert any(item["id"] == payload["id"] for item in listing.json())


def test_ideas_and_drafts_support_compatible_pagination(client):
    from app.models import ContentDraft, ContentIdea

    with client.app.state.test_session_factory() as session:
        session.info["workspace_id"] = client.app.state.test_workspace_id
        idea = ContentIdea(title="Paged list test")
        other_idea = ContentIdea(title="Second paged list item")
        session.add_all([idea, other_idea])
        session.flush()
        drafts = [
            ContentDraft(
                idea_id=idea.id,
                platform=platform,
                title=f"Draft {index}",
                body="Draft content.",
            )
            for index, platform in enumerate(("x", "linkedin", "x"), start=1)
        ]
        session.add_all(drafts)
        session.commit()
        draft_ids = [draft.id for draft in drafts]

    first_ideas_page = client.get("/api/content/ideas?limit=1")
    first_idea = first_ideas_page.json()[0]
    second_ideas_page = client.get(
        "/api/content/ideas",
        params={"limit": 1, "cursor_id": first_idea["id"]},
    )
    assert first_ideas_page.status_code == second_ideas_page.status_code == 200
    assert first_idea["id"] != second_ideas_page.json()[0]["id"]
    assert len(client.get("/api/content/ideas").json()) == 2

    all_drafts = client.get("/api/content/drafts")
    first_drafts_page = client.get("/api/content/drafts?limit=2")
    last_first_page_draft = first_drafts_page.json()[-1]
    second_drafts_page = client.get(
        "/api/content/drafts",
        params={"limit": 2, "cursor_id": last_first_page_draft["id"]},
    )
    linkedin_page = client.get("/api/content/drafts?platform=linkedin&limit=1")
    invalid_cursor = client.get("/api/content/drafts?cursor_id=1")
    assert all_drafts.status_code == 200
    assert {draft["id"] for draft in all_drafts.json()} == set(draft_ids)
    assert [draft["id"] for draft in first_drafts_page.json()] == draft_ids[-1:-3:-1]
    assert [draft["id"] for draft in second_drafts_page.json()] == draft_ids[:1]
    assert [draft["platform"] for draft in linkedin_page.json()] == ["linkedin"]
    assert invalid_cursor.status_code == 422


def test_content_summary_keeps_overview_counts_without_loading_all_drafts(client):
    from datetime import datetime, timedelta

    from sqlalchemy import event

    from app.models import ContentDraft, ContentIdea, ScheduledJob

    with client.app.state.test_session_factory() as session:
        session.info["workspace_id"] = client.app.state.test_workspace_id
        idea = ContentIdea(title="Overview summary")
        session.add(idea)
        session.flush()
        drafts = [
            ContentDraft(
                idea_id=idea.id,
                platform="x",
                title=f"Overview draft {index}",
                body="Draft content.",
                status=status,
                warnings=warnings,
            )
            for index, (status, warnings) in enumerate(
                (
                    ("in_review", ["Needs review"]),
                    ("approved", []),
                    ("published", ["Already published"]),
                    ("rejected", ["Rejected"]),
                )
            )
        ]
        session.add_all(drafts)
        session.flush()
        now = datetime.now()
        session.add_all(
            [
                ScheduledJob(
                    draft_id=drafts[1].id,
                    platform="x",
                    scheduled_at=now + timedelta(hours=index + 1),
                    status="pending",
                )
                for index in range(4)
            ]
        )
        session.commit()

    engine = client.app.state.test_session_factory.kw["bind"]
    select_statements: list[str] = []

    def record_select(_connection, _cursor, statement, _parameters, _context, _many):
        if statement.lstrip().upper().startswith("SELECT"):
            select_statements.append(statement)

    event.listen(engine, "before_cursor_execute", record_select)
    try:
        response = client.get("/api/content/summary")
    finally:
        event.remove(engine, "before_cursor_execute", record_select)

    assert response.status_code == 200, response.text
    summary = response.json()
    assert summary["pending_review_count"] == 1
    assert summary["approved_count"] == 1
    assert summary["published_count"] == 1
    assert summary["attention_count"] == 1
    assert summary["upcoming_jobs_count"] == 4
    assert len(summary["upcoming_jobs"]) == 3
    assert summary["upcoming_jobs"][0]["title"] == "Overview draft 1"
    assert len(select_statements) == 2


def test_create_draft_and_transition_status(client) -> None:
    idea = client.post(
        "/api/content/ideas",
        json={
            "title": "Share a weekly systems tip",
            "summary": "A short idea for a recurring content series.",
            "source_type": "note",
            "source_ref": "personal-note",
        },
    ).json()

    draft = client.post(
        f"/api/content/ideas/{idea['id']}/drafts",
        json={
            "platform": "x",
            "title": "Weekly systems tip",
            "body": "Small systems make big teams calmer.",
        },
    )

    assert draft.status_code == 200
    draft_payload = draft.json()
    assert draft_payload["status"] == "draft"

    transition = client.post(
        f"/api/content/drafts/{draft_payload['id']}/transition",
        json={"status": "approved"},
    )

    assert transition.status_code == 200
    assert transition.json()["status"] == "approved"


def test_publication_checkpoint_metrics_are_upserted_and_late_posts_use_90d(client):
    from datetime import datetime, timedelta

    from app.db import get_db
    from app.models import ContentDraft, ContentIdea, PlatformPublication, PublicationMetricSnapshot

    generator = client.app.dependency_overrides[get_db]()
    session = next(generator)
    idea = ContentIdea(title="Analytics checkpoint", summary="A published post.")
    session.add(idea)
    session.flush()
    draft = ContentDraft(
        idea_id=idea.id,
        platform="linkedin",
        title="LinkedIn checkpoint post",
        body="Post text.",
        status="published",
    )
    session.add(draft)
    session.flush()
    publication = PlatformPublication(
        draft_id=draft.id,
        platform="linkedin",
        platform_post_id="urn:li:share:checkpoint-1",
        platform_post_url="https://www.linkedin.com/feed/update/urn:li:share:checkpoint-1",
        published_at=datetime.now() - timedelta(days=100),
    )
    session.add(publication)
    session.commit()
    publication_id = publication.id
    generator.close()

    first = client.put(
        f"/api/analytics/publications/{publication_id}/metrics",
        json={
            "checkpoint": "24h",
            "impressions": 1000,
            "reactions": 20,
            "comments": 4,
            "reposts": 3,
            "clicks": 7,
        },
    )
    assert first.status_code == 200
    assert first.json()["checkpoint"] == "90d"
    assert first.json()["is_late"] is True
    assert first.json()["impressions"] == 1000

    second = client.put(
        f"/api/analytics/publications/{publication_id}/metrics",
        json={
            "checkpoint": "7d",
            "impressions": 1200,
            "reactions": 30,
            "comments": 5,
            "reposts": 4,
            "clicks": 8,
        },
    )
    assert second.status_code == 200
    assert second.json()["checkpoint"] == "90d"
    assert second.json()["impressions"] == 1200

    generator = client.app.dependency_overrides[get_db]()
    session = next(generator)
    assert (
        session.query(PublicationMetricSnapshot)
        .filter_by(publication_id=publication_id)
        .count()
        == 1
    )
    generator.close()

    listed = client.get("/api/analytics/publications?platform=linkedin&search=checkpoint")
    assert listed.status_code == 200
    page = listed.json()
    assert page["total"] == 1
    assert page["items"][0]["metrics"]["90d"]["impressions"] == 1200
    assert "24h" not in page["items"][0]["metrics"]
    assert client.post("/api/analytics/import/csv").status_code == 404


def test_analytics_aggregates_metrics_in_database_with_bounded_query_count(client):
    from sqlalchemy import event

    from app.models import (
        AABExperiment,
        ContentDraft,
        ContentIdea,
        ContentPillar,
        PlatformPublication,
        PublicationMetricSnapshot,
    )

    session_factory = client.app.state.test_session_factory
    with session_factory() as session:
        session.info["workspace_id"] = client.app.state.test_workspace_id
        pillar = ContentPillar(name="Practical leadership")
        idea = ContentIdea(title="Analytics idea", pillar_id=None)
        experiment = AABExperiment(name="Opening line test", hypothesis="A performs better.")
        session.add_all([pillar, idea, experiment])
        session.flush()
        idea.pillar_id = pillar.id

        for variant, impressions, reactions in (
            ("A", 500, 25),
            ("A", 300, 15),
            ("B", 200, 10),
        ):
            draft = ContentDraft(
                idea_id=idea.id,
                platform="x",
                title=f"Variant {variant}",
                body="Test post.",
                experiment_id=experiment.id,
                experiment_variant=variant,
            )
            session.add(draft)
            session.flush()
            publication = PlatformPublication(
                draft_id=draft.id,
                platform="x",
                platform_post_id=f"post-{draft.id}",
                status="published",
            )
            session.add(publication)
            session.flush()
            session.add(
                PublicationMetricSnapshot(
                    publication_id=publication.id,
                    checkpoint="7d",
                    impressions=impressions,
                    reactions=reactions,
                )
            )
        session.commit()

    engine = session_factory.kw["bind"]
    select_statements: list[str] = []

    def record_select(_connection, _cursor, statement, _parameters, _context, _many):
        if statement.lstrip().upper().startswith("SELECT"):
            select_statements.append(statement)

    event.listen(engine, "before_cursor_execute", record_select)
    try:
        dashboard_response = client.get("/api/analytics/dashboard?checkpoint=7d&platform=x")
        experiments_response = client.get("/api/analytics/experiments")
    finally:
        event.remove(engine, "before_cursor_execute", record_select)

    assert dashboard_response.status_code == 200
    dashboard = dashboard_response.json()
    assert dashboard["total_impressions"] == 1000
    assert dashboard["total_reactions"] == 50
    assert len(dashboard["top_posts"]) == 3
    assert dashboard["top_posts"][0]["impressions"] == 500
    assert dashboard["pillar_performance"] == [
        {"name": "Practical leadership", "impressions": 1000, "reactions": 50}
    ]

    assert experiments_response.status_code == 200
    experiment_data = experiments_response.json()[0]
    assert experiment_data["metrics"] == {
        "A · x": {"impressions": 800, "reactions": 40, "posts": 2},
        "B · x": {"impressions": 200, "reactions": 10, "posts": 1},
    }
    assert len(select_statements) == 5
