import asyncio
from datetime import datetime, timedelta

import pytest
from sqlalchemy import select


def _insert_source_item(client, title="Practical research source"):
    session_factory = client.app.state.test_session_factory
    workspace_id = client.app.state.test_workspace_id
    from app.models import SourceItem

    with session_factory() as session:
        session.info["workspace_id"] = workspace_id
        item = SourceItem(
            title=title,
            content="Practical evidence about thoughtful social content and useful examples.",
            content_hash=f"hash-{title}",
            url="https://example.com/article",
            canonical_url="https://example.com/article",
        )
        session.add(item)
        session.commit()
        return item.id


def _mock_research_report(evidence):
    evidence_id = evidence[0]["id"]
    return {
        "summary": "The source supports a practical content direction.",
        "findings": [
            {
                "statement": "The source emphasizes practical examples.",
                "evidence_ids": [evidence_id],
                "limitation": "One source is not enough to establish audience performance.",
            }
        ],
        "recommendations": [
            {
                "title": "Explain one practical lesson",
                "rationale": "It follows the source's supported emphasis.",
                "draft_brief": "Create an original post explaining one practical lesson.",
                "evidence_ids": [evidence_id],
                "confidence": "low",
            }
        ],
    }


def test_research_run_saves_valid_citations_and_recommendation_as_idea(
    client, monkeypatch
):
    from app.models import ContentIdea, ResearchRun
    from app.routers import research as research_router

    source_id = _insert_source_item(client)
    captured = {}

    async def fake_generate(question, evidence, performance, memory, feedback, strategy):
        captured["question"] = question
        captured["evidence"] = evidence
        captured["strategy"] = strategy
        return _mock_research_report(evidence)

    monkeypatch.setattr(
        research_router.llm_service, "generate_research_report", fake_generate
    )
    response = client.post(
        "/api/research/runs",
        json={
            "question": "What practical content lessons can I use?",
            "source_item_ids": [source_id],
        },
    )

    assert response.status_code == 200, response.text
    result = response.json()
    assert result["findings"][0]["evidence_ids"] == [
        f"source-item-{source_id}"
    ]
    assert captured["question"] == "What practical content lessons can I use?"
    assert captured["evidence"][0]["kind"] == "user-added-source"

    idea_response = client.post(
        f"/api/research/runs/{result['id']}/recommendations/0/idea"
    )
    assert idea_response.status_code == 200, idea_response.text
    with client.app.state.test_session_factory() as session:
        session.info["workspace_id"] = client.app.state.test_workspace_id
        idea = session.get(ContentIdea, idea_response.json()["idea_id"])
        saved_run = session.get(ResearchRun, result["id"])
        assert idea.source_type == "research_agent"
        assert idea.citations[0]["id"] == f"source-item-{source_id}"
        assert saved_run.evidence_catalog[0]["id"] == f"source-item-{source_id}"


def test_research_rejects_missing_evidence_and_unselected_workspace_sources(client):
    response = client.post(
        "/api/research/runs",
        json={"question": "What should I learn from this?", "source_item_ids": [9999]},
    )
    assert response.status_code == 404

    no_evidence = client.post(
        "/api/research/runs",
        json={"question": "What should I learn from this?"},
    )
    assert no_evidence.status_code == 422


def test_tavily_search_returns_bounded_http_evidence_and_rejects_unsafe_urls(monkeypatch):
    from app.services.web_search import TavilySearchService

    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "results": [
                    {
                        "title": "Useful source",
                        "url": "https://example.com/article",
                        "content": f"  {'Supported web evidence. ' * 60} ",
                        "published_date": "2026-12-01",
                    },
                    {
                        "title": "Unsafe link",
                        "url": "javascript:alert(1)",
                        "content": "This must not become a citation.",
                    },
                    {
                        "title": "Credential link",
                        "url": "https://user:pass@example.com/",
                        "content": "This must not become a citation either.",
                    },
                ]
            }

    class FakeClient:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, url, json):
            captured["url"] = url
            captured["payload"] = json
            return FakeResponse()

    monkeypatch.setattr("app.services.web_search.httpx.AsyncClient", FakeClient)
    evidence = asyncio.run(TavilySearchService("test-key").search("research question"))

    assert captured["url"] == "https://api.tavily.com/search"
    assert captured["payload"]["api_key"] == "test-key"
    assert captured["payload"]["query"] == "research question"
    assert captured["payload"]["search_depth"] == "basic"
    assert captured["payload"]["max_results"] == 5
    assert evidence == [
        {
            "id": "web-search-1",
            "kind": "web-search-result",
            "title": "Useful source",
            "url": "https://example.com/article",
            "excerpt": "Supported web evidence. " * 41 + "Supported web ev",
            "published_at": "2026-12-01",
        }
    ]
    assert len(evidence[0]["excerpt"]) == 1000


def test_tavily_search_requires_backend_api_key():
    from app.services.web_search import TavilySearchService, WebSearchError

    with pytest.raises(WebSearchError, match="TAVILY_API_KEY") as error:
        asyncio.run(TavilySearchService("").search("research question"))

    assert error.value.status_code == 503


def test_research_run_can_use_web_results_without_workspace_sources(client, monkeypatch):
    from app.routers import research as research_router

    captured = {}

    class FakeTavilySearchService:
        is_configured = True

        async def search(self, query):
            captured["query"] = query
            return [
                {
                    "id": "web-search-1",
                    "kind": "web-search-result",
                    "title": "Research source",
                    "url": "https://example.com/research",
                    "excerpt": "Evidence from the public web.",
                    "published_at": "2026-12-01",
                }
            ]

    async def fake_generate(question, evidence, *_args):
        captured["question"] = question
        captured["evidence"] = evidence
        return _mock_research_report(evidence)

    monkeypatch.setattr(research_router, "TavilySearchService", FakeTavilySearchService)
    monkeypatch.setattr(research_router.llm_service, "generate_research_report", fake_generate)

    response = client.post(
        "/api/research/runs",
        json={
            "question": "What evidence supports this topic?",
            "include_web_search": True,
        },
    )

    assert response.status_code == 200, response.text
    result = response.json()
    assert captured["query"] == "What evidence supports this topic?"
    assert captured["question"] == captured["query"]
    assert captured["evidence"][0]["kind"] == "web-search-result"
    assert result["evidence_catalog"][0]["url"] == "https://example.com/research"


def test_web_search_status_reports_provider_configuration(client, monkeypatch):
    from app.routers import research as research_router

    class ConfiguredSearch:
        is_configured = True

    monkeypatch.setattr(research_router, "TavilySearchService", ConfiguredSearch)

    response = client.get("/api/research/web-search/status")

    assert response.status_code == 200
    assert response.json() == {"available": True}


def test_research_validates_citations_returned_by_provider(client, monkeypatch):
    from app.routers import research as research_router

    source_id = _insert_source_item(client, "Citation validation source")

    async def fake_generate(*_args):
        report = _mock_research_report([{"id": "not-in-evidence"}])
        return report

    monkeypatch.setattr(
        research_router.llm_service, "generate_research_report", fake_generate
    )
    response = client.post(
        "/api/research/runs",
        json={
            "question": "What practical content lessons can I use?",
            "source_item_ids": [source_id],
        },
    )
    assert response.status_code == 502


def test_workspace_memory_is_editable_and_feedback_is_retrieved(client, monkeypatch):
    from app.routers import research as research_router
    from app.services.research_agent import build_research_evidence

    source_id = _insert_source_item(client, "Memory feedback source")
    saved = client.put(
        "/api/research/memory",
        json={"content": "Prefer concise practical examples."},
    )
    assert saved.status_code == 200
    assert saved.json()["content"] == "Prefer concise practical examples."

    async def fake_generate(*_args):
        return _mock_research_report([{"id": f"source-item-{source_id}"}])

    monkeypatch.setattr(
        research_router.llm_service, "generate_research_report", fake_generate
    )
    run = client.post(
        "/api/research/runs",
        json={
            "question": "What practical content lessons can I use?",
            "source_item_ids": [source_id],
        },
    ).json()
    feedback_response = client.put(
        f"/api/research/runs/{run['id']}/feedback",
        json={"rating": "useful", "note": "The example was relevant."},
    )
    assert feedback_response.status_code == 200

    with client.app.state.test_session_factory() as session:
        session.info["workspace_id"] = client.app.state.test_workspace_id
        evidence, _, memory, feedback = build_research_evidence(
            session,
            "practical content",
            [source_id],
            False,
        )
        assert evidence
        assert memory == "Prefer concise practical examples."
        assert feedback == ["Rating: useful; note: The example was relevant."]


def test_x_sync_persists_only_connected_users_own_posts(client, monkeypatch):
    from app.models import OAuthConnection, ResearchPost, ResearchPostMetricSnapshot
    from app.routers import research as research_router

    with client.app.state.test_session_factory() as session:
        session.info["workspace_id"] = client.app.state.test_workspace_id
        session.add(
            OAuthConnection(
                platform="x",
                account_name="owner",
                encrypted_tokens="mock-encrypted-token",
            )
        )
        session.commit()

    async def fake_get_token(_connection, _session):
        return "mock-access-token"

    class FakeXService:
        async def get_current_user(self, _token):
            return {"id": "owner-account-id", "username": "owner", "name": "Owner"}

        async def get_own_posts(self, _token, _account_id, _limit):
            return [
                {
                    "id": "own-post-1",
                    "text": "My own useful post",
                    "created_at": "2026-12-01T10:00:00Z",
                    "public_metrics": {
                        "like_count": 12,
                        "reply_count": 2,
                        "retweet_count": 1,
                        "untrusted_field": 999,
                    }
                }
            ]

    monkeypatch.setattr(research_router, "get_valid_x_access_token", fake_get_token)
    monkeypatch.setattr(research_router, "XService", FakeXService)
    response = client.post("/api/research/x/sync")
    assert response.status_code == 200, response.text
    assert response.json()["posts_observed"] == 1

    with client.app.state.test_session_factory() as session:
        session.info["workspace_id"] = client.app.state.test_workspace_id
        post = session.scalar(select(ResearchPost))
        snapshot = session.scalar(select(ResearchPostMetricSnapshot))
        assert post.platform_post_id == "own-post-1"
        assert post.post_url == "https://x.com/owner/status/own-post-1"
        assert snapshot.metrics == {
            "like_count": 12,
            "reply_count": 2,
            "retweet_count": 1,
        }
        assert snapshot.expires_at - snapshot.observed_at == timedelta(days=365)


def test_x_sync_batches_existing_post_lookup_for_many_posts(client, monkeypatch):
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import event

    from app.models import OAuthConnection, ResearchPost, ResearchPostMetricSnapshot
    from app.routers import research as research_router

    session_factory = client.app.state.test_session_factory
    sync_time = datetime.now(UTC).replace(tzinfo=None)
    with session_factory() as session:
        session.info["workspace_id"] = client.app.state.test_workspace_id
        existing_post = ResearchPost(
            platform="x",
            platform_post_id="batch-post-0",
            text="Old text",
            last_observed_at=sync_time - timedelta(hours=1),
            expires_at=sync_time + timedelta(days=365),
        )
        session.add_all(
            [
                existing_post,
                OAuthConnection(
                    platform="x",
                    account_name="owner",
                    encrypted_tokens="mock-encrypted-token",
                ),
            ]
        )
        session.commit()
        existing_post_id = existing_post.id

    async def fake_get_token(_connection, _session):
        return "mock-access-token"

    class FakeXService:
        async def get_current_user(self, _token):
            return {"id": "owner-account-id", "username": "owner", "name": "Owner"}

        async def get_own_posts(self, _token, _account_id, _limit):
            return [
                {
                    "id": f"batch-post-{index}",
                    "text": f"Post {index}",
                    "public_metrics": {"like_count": index},
                }
                for index in range(25)
            ]

    monkeypatch.setattr(research_router, "get_valid_x_access_token", fake_get_token)
    monkeypatch.setattr(research_router, "XService", FakeXService)
    engine = session_factory.kw["bind"]
    select_statements: list[str] = []

    def record_select(_connection, _cursor, statement, _parameters, _context, _many):
        if statement.lstrip().upper().startswith("SELECT"):
            select_statements.append(statement)

    event.listen(engine, "before_cursor_execute", record_select)
    try:
        response = client.post("/api/research/x/sync")
    finally:
        event.remove(engine, "before_cursor_execute", record_select)

    assert response.status_code == 200, response.text
    assert response.json()["posts_observed"] == 25
    assert len(select_statements) <= 6
    with session_factory() as session:
        session.info["workspace_id"] = client.app.state.test_workspace_id
        posts = session.scalars(select(ResearchPost)).all()
        snapshots = session.scalars(select(ResearchPostMetricSnapshot)).all()
        assert len(posts) == len(snapshots) == 25
        synced_existing = next(
            post for post in posts if post.platform_post_id == "batch-post-0"
        )
        assert synced_existing.id == existing_post_id
        assert synced_existing.text == "Post 0"


def test_x_research_sync_has_user_triggered_cooldown(client, monkeypatch):
    from datetime import UTC, datetime

    from app.models import ResearchPost

    session_factory = client.app.state.test_session_factory
    with session_factory() as session:
        session.info["workspace_id"] = client.app.state.test_workspace_id
        session.add(
            ResearchPost(
                platform="x",
                platform_post_id="recent-sync",
                last_observed_at=datetime.now(UTC).replace(tzinfo=None),
                expires_at=datetime.now(UTC).replace(tzinfo=None) + timedelta(days=365),
            )
        )
        session.commit()

    response = client.post("/api/research/x/sync")
    assert response.status_code == 429


def test_empty_x_sync_still_persists_cooldown(client, monkeypatch):
    from app.models import OAuthConnection
    from app.routers import research as research_router

    with client.app.state.test_session_factory() as session:
        session.info["workspace_id"] = client.app.state.test_workspace_id
        session.add(
            OAuthConnection(
                platform="x",
                account_name="owner",
                encrypted_tokens="mock-encrypted-token",
            )
        )
        session.commit()

    async def fake_get_token(_connection, _session):
        return "mock-access-token"

    class EmptyXService:
        async def get_current_user(self, _token):
            return {"id": "owner-account-id", "username": "owner", "name": "Owner"}

        async def get_own_posts(self, _token, _account_id, _limit):
            return []

    monkeypatch.setattr(research_router, "get_valid_x_access_token", fake_get_token)
    monkeypatch.setattr(research_router, "XService", EmptyXService)
    first_response = client.post("/api/research/x/sync")
    assert first_response.status_code == 200
    assert first_response.json()["posts_observed"] == 0

    second_response = client.post("/api/research/x/sync")
    assert second_response.status_code == 429


def test_deleting_x_research_data_removes_dependent_reports_and_citations(client):
    from app.models import (
        ContentIdea,
        ResearchFeedback,
        ResearchPost,
        ResearchPostMetricSnapshot,
        ResearchRun,
    )

    with client.app.state.test_session_factory() as session:
        session.info["workspace_id"] = client.app.state.test_workspace_id
        post = ResearchPost(
            platform="x",
            platform_post_id="delete-me",
            post_url="https://x.com/owner/status/delete-me",
            text="My own post",
            expires_at=datetime.now() + timedelta(days=365),
        )
        session.add(post)
        session.flush()
        run = ResearchRun(
            question="What did my post demonstrate?",
            summary="A research summary.",
            findings=[],
            recommendations=[],
            evidence_catalog=[
                {"id": f"x-post-{post.id}", "title": "My X post", "url": post.post_url}
            ],
            expires_at=datetime.now() + timedelta(days=365),
        )
        session.add(run)
        session.flush()
        session.add_all(
            [
                ResearchPostMetricSnapshot(
                    research_post_id=post.id,
                    metrics={"like_count": 1},
                    expires_at=datetime.now() + timedelta(days=365),
                ),
                ResearchFeedback(run_id=run.id, rating="useful", note=""),
                ContentIdea(
                    title="Keep this idea",
                    summary="The source citation should remain.",
                    citations=[
                        {"id": f"x-post-{post.id}", "title": "My X post"},
                        {"id": "source-item-2", "title": "An independent source"},
                    ],
                ),
            ]
        )
        session.commit()

    response = client.delete("/api/research/x/data")
    assert response.status_code == 200
    assert response.json() == {
        "deleted": True,
        "posts_deleted": 1,
        "research_runs_deleted": 1,
    }

    with client.app.state.test_session_factory() as session:
        session.info["workspace_id"] = client.app.state.test_workspace_id
        assert session.scalar(select(ResearchPost)) is None
        assert session.scalar(select(ResearchPostMetricSnapshot)) is None
        assert session.scalar(select(ResearchRun)) is None
        assert session.scalar(select(ResearchFeedback)) is None
        idea = session.scalar(select(ContentIdea))
        assert idea.citations == [{"id": "source-item-2", "title": "An independent source"}]
