import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db import Base, get_db
from app.models import ContentDraft, ContentIdea, OAuthConnection, Workspace


def test_orm_queries_and_foreign_keys_are_workspace_scoped():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        owner = Workspace(owner_user_id="owner")
        other = Workspace(owner_user_id="other")
        session.add_all([owner, other])
        session.commit()
        owner_id = owner.id
        other_id = other.id

    with Session(engine) as session:
        session.info["workspace_id"] = owner_id
        owner_idea = ContentIdea(title="Owner idea")
        session.add(owner_idea)
        session.commit()

    with Session(engine) as session:
        session.info["workspace_id"] = other_id
        other_idea = ContentIdea(title="Other idea")
        session.add(other_idea)
        session.commit()
        other_idea_id = other_idea.id

    with Session(engine) as session:
        session.info["workspace_id"] = owner_id
        assert [idea.title for idea in session.scalars(select(ContentIdea))] == [
            "Owner idea"
        ]
        assert session.get(ContentIdea, other_idea_id) is None

        with pytest.raises(RuntimeError, match="another workspace"):
            session.add(
                ContentDraft(
                    idea_id=other_idea_id,
                    platform="x",
                    title="Cross-workspace reference",
                )
            )
            session.flush()


def test_api_responses_and_oauth_status_are_private_to_workspace(client):
    session_factory = client.app.state.test_session_factory
    owner_workspace_id = client.app.state.test_workspace_id

    with session_factory() as session:
        other_workspace = Workspace(owner_user_id="other-test-user")
        session.add(other_workspace)
        session.commit()
        other_workspace_id = other_workspace.id

        session.info["workspace_id"] = owner_workspace_id
        owner_idea = ContentIdea(title="Owner-only idea")
        session.add(owner_idea)
        session.flush()
        owner_draft = ContentDraft(
            idea_id=owner_idea.id,
            platform="x",
            title="Owner-only draft",
        )
        session.add(owner_draft)
        session.add(
            OAuthConnection(
                platform="x",
                account_name="owner-account",
                encrypted_tokens="test-token",
            )
        )
        session.commit()
        owner_draft_id = owner_draft.id

    assert client.get("/api/content/ideas").json()[0]["title"] == "Owner-only idea"
    assert client.get("/api/oauth/x/status").json()["connected"] is True

    original_get_db = client.app.dependency_overrides[get_db]

    def override_other_workspace_db():
        with session_factory() as session:
            session.info["workspace_id"] = other_workspace_id
            yield session

    client.app.dependency_overrides[get_db] = override_other_workspace_db
    try:
        assert client.get("/api/content/ideas").json() == []
        assert client.get("/api/oauth/x/status").json()["connected"] is False
        summary = client.get("/api/content/summary").json()
        assert summary["pending_review_count"] == 0
        assert summary["approved_count"] == 0
        assert summary["published_count"] == 0
        assert summary["upcoming_jobs"] == []
        assert (
            client.post(f"/api/content/drafts/{owner_draft_id}/check").status_code
            == 404
        )
    finally:
        client.app.dependency_overrides[get_db] = original_get_db
