import asyncio
import json
from datetime import datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.auth import verify_jwt
from app.config import Settings
from app.db import get_db
from app.models import (
    ContentDraft,
    ContentIdea,
    ContentPillar,
    OAuthConnection,
    PlatformPublication,
    PublicationMetricSnapshot,
    ScheduledJob,
    Source,
    SourceItem,
)
from app.schemas import (
    AudienceSegmentData,
    BrandProfileData,
    ContentPillarData,
    StrategyData,
    VoiceProfileData,
)
from app.services import source_sync
from app.services.content_intelligence import build_performance_context
from app.services.ingestion import compute_content_hash
from app.services.llm import IdeaGenerationError, LLMGenerationError, LLMService
from app.services.quality import evaluate_draft_quality


def test_content_hash_deduplication():
    hash1 = compute_content_hash("  Sample Text Content  ")
    hash2 = compute_content_hash("sample text content")
    assert hash1 == hash2


def test_content_prompts_prioritize_african_and_nigerian_readers_without_fake_citations():
    llm = LLMService(Settings(inference_provider="openai"))

    ideas_prompt = llm._build_ideas_prompt("Source title", "Source content.", None)
    drafts_prompt = llm._build_drafts_prompt(
        "Idea title", "Idea summary.", "Proposed angle.", None
    )

    for prompt in (ideas_prompt, drafts_prompt):
        assert "especially Nigerians" in prompt
        assert "without" in prompt and "monolith" in prompt
        assert "Write out the full meaning" in prompt
        assert "Do not claim to have researched external" in prompt
        assert "invent source names" in prompt

    assert "exactly 5 distinct" in ideas_prompt
    assert "strong, truthful hook" in drafts_prompt


def test_content_prompts_use_brand_identity_and_avoid_conflicting_promotion():
    llm = LLMService(Settings(inference_provider="openai"))
    strategy = StrategyData(
        brand=BrandProfileData(
            display_name="Canta",
            account_purpose="Help Nigerian creators grow their own audience.",
            offers=["Creator strategy workshops"],
            business_goals=["Grow workshop enrollment"],
        )
    )

    ideas_prompt = llm._build_ideas_prompt("Source title", "Source content.", strategy)
    drafts_prompt = llm._build_drafts_prompt(
        "Idea title", "Idea summary.", "Proposed angle.", strategy
    )

    for prompt in (ideas_prompt, drafts_prompt):
        assert "Help Nigerian creators grow their own audience." in prompt
        assert "Creator strategy workshops" in prompt
        assert "Grow workshop enrollment" in prompt
        assert "direction for discussion" in prompt or "starting point for discussion" in prompt
        assert "another builder" in prompt
        assert "when that would conflict with this identity" in prompt
        assert "urge readers to use or buy its product" in prompt


def test_research_report_uses_strategy_and_rejects_unknown_citations(monkeypatch):
    async def _test():
        llm = LLMService(Settings(inference_provider="openai"))
        evidence = [
            {
                "id": "source-item-1",
                "kind": "user-added-source",
                "title": "A useful source",
                "url": "https://example.com/source",
                "excerpt": "Evidence about practical examples.",
            }
        ]
        report = {
            "summary": "The evidence supports one practical direction.",
            "findings": [
                {
                    "statement": "The source includes practical examples.",
                    "evidence_ids": ["source-item-1"],
                    "limitation": "It does not establish audience performance.",
                }
            ],
            "recommendations": [
                {
                    "title": "Explain a practical example",
                    "rationale": "This follows the evidence.",
                    "draft_brief": "Create an original explanation.",
                    "evidence_ids": ["source-item-1"],
                    "confidence": "low",
                }
            ],
        }
        strategy = StrategyData(
            brand=BrandProfileData(account_purpose="Help creators learn practical skills.")
        )
        captured_prompt = ""

        async def fake_call(prompt):
            nonlocal captured_prompt
            captured_prompt = prompt
            return json.dumps(report)

        monkeypatch.setattr(llm, "_call_openai_compatible", fake_call)
        result = await llm.generate_research_report(
            "How can I explain this?",
            evidence,
            "",
            "",
            [],
            strategy,
        )
        assert result == report
        assert "Help creators learn practical skills." in captured_prompt
        assert '"source-item-1"' in captured_prompt

        report["findings"][0]["evidence_ids"] = ["unknown-evidence"]
        with pytest.raises(LLMGenerationError, match="invalid or missing evidence"):
            await llm.generate_research_report(
                "How can I explain this?", evidence, "", "", [], strategy
            )

    asyncio.run(_test())


def test_idea_and_draft_prompts_use_complete_relevant_strategy_and_performance():
    llm = LLMService(Settings(inference_provider="openai"))
    strategy = StrategyData(
        brand=BrandProfileData(
            display_name="Canta",
            account_purpose="Help creators grow.",
            biography="A practical creator education brand.",
            expertise=["Audience development"],
            offers=["Creator workshops"],
            business_goals=["Grow workshop enrollment"],
            sensitive_topics=["Financial claims"],
            required_disclosures=["Disclose sponsored partnerships"],
        ),
        voice=VoiceProfileData(
            tone=["Warm", "Direct"],
            preferred_vocabulary=["practical"],
            avoided_vocabulary=["guaranteed"],
            formatting_preferences="Use short paragraphs.",
            call_to_action_style="Invite one thoughtful response.",
            writing_examples=["Start with the problem readers recognize."],
        ),
        audiences=[
            AudienceSegmentData(
                id=7,
                name="Nigerian creators",
                description="Independent creators building a business.",
                needs=["Practical distribution advice"],
                interests=["Audience growth"],
                desired_action="Try one small experiment",
            )
        ],
        pillars=[
            ContentPillarData(
                id=9,
                name="Creator growth",
                description="Useful, evidence-led growth advice.",
                target_percentage=60,
                example_topics=["Audience retention"],
            ),
            ContentPillarData(
                id=10,
                name="Brand building",
                target_percentage=40,
            ),
        ],
    )
    performance = "Best-supported X format: thread; 4 posts."
    ideas_prompt = llm._build_ideas_prompt(
        "Source title", "Source content.", strategy, performance
    )
    drafts_prompt = llm._build_drafts_prompt(
        "Idea title", "Idea summary.", "Proposed angle.", strategy, performance
    )

    for prompt in (ideas_prompt, drafts_prompt):
        for detail in (
            "A practical creator education brand.",
            "Audience development",
            "Creator workshops",
            "Grow workshop enrollment",
            "Financial claims",
            "Disclose sponsored partnerships",
            "practical",
            "guaranteed",
            "Start with the problem readers recognize.",
            "Practical distribution advice",
            "Audience growth",
            "Try one small experiment",
            "ID: 7",
            "Useful, evidence-led growth advice.",
            "60%",
            "Audience retention",
            "ID: 9",
            performance,
        ):
            assert detail in prompt

    assert "Use short paragraphs." not in ideas_prompt
    assert "Invite one thoughtful response." not in ideas_prompt
    assert "Use short paragraphs." in drafts_prompt
    assert "Invite one thoughtful response." in drafts_prompt
    assert '"pillar_id"' in ideas_prompt and '"audience_id"' in ideas_prompt


def test_performance_context_uses_recent_linked_posts_and_latest_metrics(client):
    now = datetime.now()
    generator = client.app.dependency_overrides[get_db]()
    session = next(generator)
    winning_pillar = ContentPillar(name="Practical education")
    other_pillar = ContentPillar(name="Industry commentary")
    session.add_all([winning_pillar, other_pillar])
    session.flush()
    winning_idea = ContentIdea(
        title="Clear advice",
        summary="A useful angle.",
        pillar_id=winning_pillar.id,
    )
    other_idea = ContentIdea(
        title="Industry trends",
        summary="A different angle.",
        pillar_id=other_pillar.id,
    )
    session.add_all([winning_idea, other_idea])
    session.flush()

    for index in range(3):
        thread = ContentDraft(
            idea_id=winning_idea.id,
            platform="x",
            variant_type="thread",
            title=f"Useful thread {index}",
            body="A clear, practical example for readers.",
        )
        post = ContentDraft(
            idea_id=other_idea.id,
            platform="x",
            variant_type="post",
            title=f"Industry post {index}",
            body="A short industry observation.",
        )
        session.add_all([thread, post])
        session.flush()
        thread_id = f"thread-{index}"
        post_id = f"post-{index}"
        thread_publication = PlatformPublication(
            draft_id=thread.id,
            platform="x",
            platform_post_id=thread_id,
            published_at=now - timedelta(days=index + 1),
        )
        post_publication = PlatformPublication(
            draft_id=post.id,
            platform="x",
            platform_post_id=post_id,
            published_at=now - timedelta(days=index + 1),
        )
        session.add_all([thread_publication, post_publication])
        session.flush()
        session.add_all(
            [
                PublicationMetricSnapshot(
                    publication_id=thread_publication.id,
                    checkpoint="7d",
                    impressions=100,
                    reactions=20,
                    recorded_at=now - timedelta(hours=1),
                ),
                PublicationMetricSnapshot(
                    publication_id=post_publication.id,
                    checkpoint="7d",
                    impressions=100,
                    reactions=1,
                    recorded_at=now - timedelta(hours=1),
                ),
            ]
        )

    expired_draft = ContentDraft(
        idea_id=winning_idea.id,
        platform="x",
        variant_type="thread",
        title="Old thread",
        body="Out-of-window high performer.",
    )
    session.add(expired_draft)
    session.flush()
    expired_publication = PlatformPublication(
        draft_id=expired_draft.id,
        platform="x",
        platform_post_id="old-thread",
        published_at=now - timedelta(days=100),
    )
    session.add(expired_publication)
    session.flush()
    session.add_all(
        [
            PublicationMetricSnapshot(
                publication_id=expired_publication.id,
                checkpoint="7d",
                impressions=100,
                reactions=99,
                recorded_at=now,
            ),
        ]
    )
    session.commit()

    context = build_performance_context(session, as_of=now)
    generator.close()

    assert "last 90 days" in context
    assert "7d, x, thread: 3 posts" in context
    assert "7d, x, post: 3 posts" in context
    assert "Best-supported x format at 7d: thread" in context
    assert "Best-supported x pillar at 7d: Practical education" in context
    assert "Useful thread 0" in context
    assert "Old thread" not in context


def test_draft_image_upload_falls_back_to_local_storage_with_status(
    client: TestClient, monkeypatch, tmp_path
):
    from app.routers import content as content_router

    monkeypatch.chdir(tmp_path)

    idea = client.post(
        "/api/content/ideas",
        json={"title": "Image upload test", "summary": "Test image persistence."},
    ).json()
    draft = client.post(
        f"/api/content/ideas/{idea['id']}/drafts",
        json={
            "platform": "linkedin",
            "title": "Image upload test",
            "body": "A test post.",
        },
    ).json()

    class FailingStorage:
        def from_(self, _bucket):
            return self

        def upload(self, **_kwargs):
            raise RuntimeError("Storage policy denied upload")

    class FailingSupabase:
        storage = FailingStorage()

    monkeypatch.setattr(content_router, "get_supabase", lambda: FailingSupabase())
    response = client.post(
        f"/api/content/drafts/{draft['id']}/image",
        files={"file": ("sample.png", b"image-bytes", "image/png")},
    )

    assert response.status_code == 200, response.text
    assert response.headers["x-image-storage"] == "local_fallback"
    assert response.headers["x-image-notice"] == (
        "Supabase upload failed; redirecting to local storage. Image was saved locally."
    )
    saved_draft = response.json()
    assert saved_draft["image_path"].startswith("local://")
    workspace_id, filename = saved_draft["image_path"].removeprefix("local://").split("/")
    image_file = tmp_path / "data" / "uploads" / workspace_id / filename
    assert image_file.read_bytes() == b"image-bytes"

    image_response = client.get(f"/api/content/drafts/{draft['id']}/image")
    assert image_response.status_code == 200
    assert image_response.headers["content-type"] == "image/png"
    assert image_response.headers["cache-control"] == "private, no-store"
    assert image_response.content == b"image-bytes"

    wrong_workspace_path = f"local://another-workspace/{filename}"
    client.put(
        f"/api/content/drafts/{draft['id']}",
        json={"image_path": wrong_workspace_path},
    )
    assert client.get(f"/api/content/drafts/{draft['id']}/image").status_code == 404

    from app.services import draft_image

    downloaded_paths = []

    class PrivateStorage:
        def from_(self, _bucket):
            return self

        def download(self, path):
            downloaded_paths.append(path)
            return b"private-cloud-image"

    class PrivateSupabase:
        storage = PrivateStorage()

    monkeypatch.setattr(draft_image, "get_supabase", lambda: PrivateSupabase())
    private_path = f"supabase://{workspace_id}/cloud-image.png"
    client.put(
        f"/api/content/drafts/{draft['id']}",
        json={"image_path": private_path},
    )
    private_image = client.get(f"/api/content/drafts/{draft['id']}/image")
    assert private_image.status_code == 200
    assert private_image.headers["content-type"] == "image/png"
    assert private_image.content == b"private-cloud-image"
    assert downloaded_paths == [f"{workspace_id}/cloud-image.png"]


def test_idea_generation_requires_ai_and_requests_five_ideas(monkeypatch):
    async def _test():
        llm = LLMService(Settings(inference_provider="template"))
        with pytest.raises(IdeaGenerationError) as error:
            await llm.generate_ideas("AI Trends 2026", "Content about recent advances in AI.")
        assert error.value.status_code == 503

        ai_llm = LLMService(Settings(inference_provider="openai"))
        response_ideas = [
            {
                "title": f"Idea {index}",
                "summary": "A source-grounded idea summary.",
                "proposed_angle": "A distinct angle.",
                "relevance_score": 85,
            }
            for index in range(5)
        ]

        async def fake_call(prompt):
            assert "exactly 5 distinct" in prompt
            return json.dumps(response_ideas)

        monkeypatch.setattr(ai_llm, "_call_openai_compatible", fake_call)
        ideas = await ai_llm.generate_ideas(
            "AI Trends 2026", "Content about recent advances in AI."
        )
        assert len(ideas) == 5

        async def invalid_call(_prompt):
            return "[]"

        monkeypatch.setattr(ai_llm, "_call_openai_compatible", invalid_call)
        with pytest.raises(IdeaGenerationError) as error:
            await ai_llm.generate_ideas(
                "AI Trends 2026", "Content about recent advances in AI."
            )
        assert error.value.status_code == 502

        async def failing_call(_prompt):
            raise RuntimeError("provider unavailable")

        monkeypatch.setattr(ai_llm, "_call_openai_compatible", failing_call)
        with pytest.raises(LLMGenerationError) as error:
            await ai_llm.generate_ideas("AI Trends 2026", "Content about recent advances in AI.")
        assert error.value.status_code == 502

        with pytest.raises(LLMGenerationError) as error:
            await llm.generate_draft_variants("AI Strategy", "How to use AI effectively.")
        assert error.value.status_code == 503

        draft_llm = LLMService(Settings(inference_provider="openai"))
        generated_drafts = {
            "x_post": "A developed, original X post.",
            "x_thread": ["Thread part one.", "Thread part two.", "Thread part three."],
            "linkedin_post": "A developed LinkedIn post with substantive explanation.",
        }

        async def fake_draft_call(prompt):
            assert "Do not copy the title" in prompt
            return json.dumps(generated_drafts)

        monkeypatch.setattr(draft_llm, "_call_openai_compatible", fake_draft_call)
        assert await draft_llm.generate_draft_variants(
            "AI Strategy", "How to use AI effectively."
        ) == generated_drafts

        async def invalid_draft_call(_prompt):
            return '{"x_post": "only a partial draft"}'

        monkeypatch.setattr(draft_llm, "_call_openai_compatible", invalid_draft_call)
        with pytest.raises(LLMGenerationError) as error:
            await draft_llm.generate_draft_variants("AI Strategy", "How to use AI effectively.")
        assert error.value.status_code == 502

        async def failing_draft_call(_prompt):
            raise RuntimeError("provider unavailable")

        monkeypatch.setattr(draft_llm, "_call_openai_compatible", failing_draft_call)
        with pytest.raises(LLMGenerationError) as error:
            await draft_llm.generate_draft_variants("AI Strategy", "How to use AI effectively.")
        assert error.value.status_code == 502

    asyncio.run(_test())


def test_llm_provider_errors_distinguish_timeout_and_unavailable_model(monkeypatch):
    llm = LLMService(Settings(inference_provider="openai"))

    async def timed_out(_prompt):
        raise httpx.ReadTimeout("provider response timed out")

    monkeypatch.setattr(llm, "_call_openai_compatible", timed_out)

    async def check_timeout():
        with pytest.raises(LLMGenerationError) as error:
            await llm.generate_ideas("AI Trends", "Source content.")
        assert error.value.status_code == 504
        assert "timed out after 180 seconds" in str(error.value)

    asyncio.run(check_timeout())

    request = httpx.Request("POST", "https://provider.example/v1/chat/completions")
    response = httpx.Response(503, request=request)
    unavailable_error = httpx.HTTPStatusError(
        "Provider unavailable", request=request, response=response
    )

    async def unavailable(_prompt):
        raise unavailable_error

    monkeypatch.setattr(llm, "_call_openai_compatible", unavailable)

    async def check_unavailable():
        with pytest.raises(LLMGenerationError) as error:
            await llm.generate_ideas("AI Trends", "Source content.")
        assert error.value.status_code == 503
        assert "currently unavailable" in str(error.value)

    asyncio.run(check_unavailable())


def test_llm_request_timeout_is_180_seconds(monkeypatch):
    timeouts = []

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": "ok"}}], "response": "ok"}

    class FakeAsyncClient:
        def __init__(self, *, timeout):
            timeouts.append(timeout)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, *_args, **_kwargs):
            return FakeResponse()

    monkeypatch.setattr("app.services.llm.httpx.AsyncClient", FakeAsyncClient)
    result = asyncio.run(
        LLMService(Settings(inference_provider="openai"))._call_openai_compatible("prompt")
    )
    ollama_result = asyncio.run(
        LLMService(Settings(inference_provider="ollama"))._call_ollama("prompt")
    )

    assert result == "ok"
    assert ollama_result == "ok"
    assert timeouts == [180.0, 180.0]


def test_quality_evaluator():
    res_good = evaluate_draft_quality("Insightful post on AI productivity.", "x", "post")
    assert res_good.score == 1.0
    assert len(res_good.warnings) == 0

    long_body = "x" * 300
    res_long = evaluate_draft_quality(long_body, "x", "post")
    assert res_long.score < 1.0
    assert any("exceeds X 280-character limit" in w for w in res_long.warnings)


def test_sources_api(client: TestClient):
    resp = client.post(
        "/api/sources",
        json={
            "name": "My Tech Note",
            "source_type": "note",
            "uri_or_content": "This is a note about building localized AI copilot tools.",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["name"] == "My Tech Note"

    # List sources
    resp_list = client.get("/api/sources")
    assert resp_list.status_code == 200
    assert len(resp_list.json()) >= 1

    # List source items
    resp_items = client.get("/api/sources/items")
    assert resp_items.status_code == 200
    assert len(resp_items.json()) >= 1


def test_delete_source_removes_its_ingested_items_but_preserves_ideas(client: TestClient):
    source_response = client.post(
        "/api/sources",
        json={
            "name": "Delete me",
            "source_type": "note",
            "uri_or_content": "This source will be deleted.",
        },
    )
    assert source_response.status_code == 200
    source_id = source_response.json()["id"]

    generator = client.app.dependency_overrides[get_db]()
    session = next(generator)
    session.add(
        ContentIdea(
            title="Idea retained",
            summary="Created from the source before deletion",
            source_type="generated",
            source_ref="Delete me",
        )
    )
    session.commit()
    generator.close()

    response = client.delete(f"/api/sources/{source_id}")

    assert response.status_code == 200
    assert response.json()["deleted_items"] == 1
    assert client.get("/api/sources").json() == []
    assert client.get("/api/sources/items").json() == []
    assert client.get("/api/content/ideas").json()[0]["title"] == "Idea retained"
    assert client.delete(f"/api/sources/{source_id}").status_code == 404


def test_scheduled_source_sync_continues_after_a_source_failure(client: TestClient, monkeypatch):
    generator = client.app.dependency_overrides[get_db]()
    session = next(generator)
    working_source = Source(
        name="Working note",
        source_type="note",
        uri_or_content="Fresh material",
        status="active",
    )
    failing_source = Source(
        name="Retry me",
        source_type="url",
        uri_or_content="https://example.invalid",
        status="active",
    )
    session.add_all([working_source, failing_source])
    session.commit()
    test_session_factory = sessionmaker(
        bind=session.get_bind(),
        autoflush=False,
        expire_on_commit=False,
    )
    working_id = working_source.id
    failing_id = failing_source.id
    generator.close()
    monkeypatch.setattr(source_sync, "SessionLocal", test_session_factory)

    class FakeIngestion:
        async def process_source(self, source):
            if source.id == failing_id:
                raise RuntimeError("Temporary fetch failure")
            return [
                {
                    "title": "Fresh material",
                    "author": "User Note",
                    "url": "",
                    "canonical_url": "",
                    "content": "Fresh material",
                    "content_hash": compute_content_hash("Fresh material"),
                    "published_at": datetime.now(),
                }
            ]

    monkeypatch.setattr(source_sync, "ingestion_service", FakeIngestion())

    asyncio.run(source_sync.sync_all_active_sources())

    generator = client.app.dependency_overrides[get_db]()
    session = next(generator)
    assert session.get(Source, working_id).last_fetched_at is not None
    assert session.query(SourceItem).filter_by(source_id=working_id).count() == 1
    assert session.get(Source, failing_id).status == "error"
    generator.close()


def test_idea_and_draft_generation_api(client: TestClient, monkeypatch):
    from app.routers import content as content_router

    async def fake_generate_ideas(*args):
        assert len(args) == 4
        assert "No per-checkpoint metrics" in args[3]
        return [
            {
                "title": f"Idea {index}",
                "summary": "A generated summary.",
                "proposed_angle": "A distinct perspective.",
                "relevance_score": 85,
            }
            for index in range(5)
        ]

    async def fake_generate_drafts(*args):
        assert len(args) == 5
        assert "No per-checkpoint metrics" in args[4]
        return {
            "x_post": "A developed, original X post.",
            "x_thread": ["Thread part one.", "Thread part two.", "Thread part three."],
            "linkedin_post": "A developed LinkedIn post with substantive explanation.",
        }

    monkeypatch.setattr(content_router.llm_service, "generate_ideas", fake_generate_ideas)
    monkeypatch.setattr(
        content_router.llm_service, "generate_draft_variants", fake_generate_drafts
    )

    # Generate ideas from topic
    gen_ideas_resp = client.post(
        "/api/content/ideas/generate",
        json={
            "topic_title": "Local LLMs in 2026",
            "topic_content": "Running LLMs on consumer hardware.",
        },
    )
    assert gen_ideas_resp.status_code == 200
    ideas = gen_ideas_resp.json()
    assert len(ideas) == 5
    idea_id = ideas[0]["id"]

    # Generate draft variants for idea
    gen_drafts_resp = client.post(f"/api/content/ideas/{idea_id}/generate-drafts")
    assert gen_drafts_resp.status_code == 200
    drafts = gen_drafts_resp.json()
    assert len(drafts) == 3

    # Check quality of draft
    draft_id = drafts[0]["id"]
    check_resp = client.post(f"/api/content/drafts/{draft_id}/check")
    assert check_resp.status_code == 200
    assert "score" in check_resp.json()

    # Removing an idea hides it from the inbox while retaining associated drafts.
    remove_resp = client.delete(f"/api/content/ideas/{idea_id}")
    assert remove_resp.status_code == 200
    assert remove_resp.json() == {"archived": True}
    assert all(item["id"] != idea_id for item in client.get("/api/content/ideas").json())
    assert client.post(f"/api/content/ideas/{idea_id}/generate-drafts").status_code == 409
    drafts_after_removal = client.get("/api/content/drafts")
    assert drafts_after_removal.status_code == 200
    assert len(drafts_after_removal.json()) == 3
    assert all(draft["idea_id"] == idea_id for draft in drafts_after_removal.json())


def test_draft_generation_provider_error_does_not_create_drafts(client: TestClient, monkeypatch):
    from app.routers import content as content_router

    idea_response = client.post(
        "/api/content/ideas",
        json={"title": "AI strategy", "summary": "An idea summary."},
    )
    assert idea_response.status_code == 200
    idea_id = idea_response.json()["id"]

    async def provider_failure(*_args):
        raise LLMGenerationError("The AI provider could not generate drafts.")

    monkeypatch.setattr(content_router.llm_service, "generate_draft_variants", provider_failure)

    response = client.post(f"/api/content/ideas/{idea_id}/generate-drafts")
    assert response.status_code == 502
    assert "could not generate drafts" in response.json()["detail"]
    assert client.get("/api/content/drafts").json() == []
    listed_idea = next(
        idea for idea in client.get("/api/content/ideas").json() if idea["id"] == idea_id
    )
    assert listed_idea["status"] == "idea"


def test_delete_unpublished_draft_and_block_pending_or_published(client: TestClient):
    from app.models import ContentDraft

    idea = client.post(
        "/api/content/ideas",
        json={"title": "Deletion test", "summary": "An idea for testing."},
    ).json()
    created_drafts = []
    for platform in ("x", "linkedin", "x", "linkedin"):
        response = client.post(
            f"/api/content/ideas/{idea['id']}/drafts",
            json={"platform": platform, "title": "Test draft", "body": "Draft body."},
        )
        assert response.status_code == 200
        created_drafts.append(response.json()["id"])

    session_generator = client.app.dependency_overrides[get_db]()
    session = next(session_generator)
    session.add(
        ScheduledJob(
            draft_id=created_drafts[0],
            platform="x",
            scheduled_at=datetime.now() + timedelta(hours=1),
            status="cancelled",
        )
    )
    session.add(
        PlatformPublication(
            draft_id=created_drafts[1],
            platform="linkedin",
            platform_post_id="published-post-1",
        )
    )
    session.get(ContentDraft, created_drafts[1]).status = "published"
    session.commit()
    session_generator.close()

    # Cancelled schedule history does not make an unpublished draft undeletable.
    delete_cancelled_schedule_draft = client.delete(
        f"/api/content/drafts/{created_drafts[0]}"
    )
    assert delete_cancelled_schedule_draft.status_code == 200
    assert delete_cancelled_schedule_draft.json() == {"deleted": True}

    # Active schedules and publication history must remain protected.
    session_generator = client.app.dependency_overrides[get_db]()
    session = next(session_generator)
    session.add(
        ScheduledJob(
            draft_id=created_drafts[2],
            platform="x",
            scheduled_at=datetime.now() + timedelta(hours=1),
            status="pending",
        )
    )
    session.commit()
    session_generator.close()

    pending_delete = client.delete(f"/api/content/drafts/{created_drafts[2]}")
    assert pending_delete.status_code == 409
    assert "pending schedule" in pending_delete.json()["detail"]

    published_delete = client.delete(f"/api/content/drafts/{created_drafts[1]}")
    assert published_delete.status_code == 409
    assert "unpublished drafts" in published_delete.json()["detail"]

    # An unpublished draft without active schedule history can be removed after approval.
    approved = client.post(
        f"/api/content/drafts/{created_drafts[3]}/transition",
        json={"status": "approved"},
    )
    assert approved.status_code == 200
    approved_delete = client.delete(f"/api/content/drafts/{created_drafts[3]}")
    assert approved_delete.status_code == 200


def test_idea_generation_returns_clear_error_without_ai(client: TestClient, monkeypatch):
    from app.routers import content as content_router

    async def no_ai_configured(*_args):
        raise IdeaGenerationError(
            "AI-only idea generation is enabled, but no supported AI provider is configured.",
            status_code=503,
        )

    monkeypatch.setattr(content_router.llm_service, "generate_ideas", no_ai_configured)
    response = client.post(
        "/api/content/ideas/generate",
        json={"topic_title": "AI Trends", "topic_content": "Source content."},
    )
    assert response.status_code == 503
    assert "no supported AI provider is configured" in response.json()["detail"]


def test_disconnect_oauth_requires_auth_and_removes_connection(client: TestClient):
    session_generator = client.app.dependency_overrides[get_db]()
    session = next(session_generator)
    session.add(OAuthConnection(platform="x", account_name="example", encrypted_tokens="token"))
    session.commit()
    session_generator.close()

    auth_override = client.app.dependency_overrides.pop(verify_jwt)
    try:
        unauthorized = client.delete("/api/oauth/x")
        assert unauthorized.status_code == 401
    finally:
        client.app.dependency_overrides[verify_jwt] = auth_override

    try:
        response = client.delete("/api/oauth/x", headers={"Authorization": "Bearer test-token"})
        assert response.status_code == 200
        assert response.json() == {"disconnected": True, "platform": "x"}

        status_response = client.get("/api/oauth/x/status")
        assert status_response.status_code == 200
        assert status_response.json()["connected"] is False
    finally:
        client.app.dependency_overrides[verify_jwt] = auth_override


def test_oauth_status_keeps_saved_connection_visible_when_token_expires(client: TestClient):
    session_generator = client.app.dependency_overrides[get_db]()
    session = next(session_generator)
    session.add(
        OAuthConnection(
            platform="linkedin",
            account_name="example",
            encrypted_tokens="token",
            expires_at=datetime.now() - timedelta(hours=1),
        )
    )
    session.commit()
    session_generator.close()

    response = client.get("/api/oauth/linkedin/status")
    assert response.status_code == 200
    assert response.json()["connected"] is True
    assert response.json()["token_expired"] is True
