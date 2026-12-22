def test_strategy_round_trip(client) -> None:
    payload = {
        "brand": {
            "display_name": "Ada Example",
            "account_purpose": "Share practical engineering leadership lessons.",
            "biography": "Builder and engineering leader.",
            "expertise": ["engineering leadership", "developer tools"],
            "offers": ["consulting"],
            "business_goals": ["grow a trusted professional audience"],
            "sensitive_topics": ["private client information"],
            "required_disclosures": [],
        },
        "voice": {
            "tone": ["clear", "warm", "specific"],
            "preferred_vocabulary": ["practical"],
            "avoided_vocabulary": ["guru"],
            "formatting_preferences": "Short paragraphs.",
            "call_to_action_style": "Ask a genuine question when useful.",
            "writing_examples": ["A representative writing example."],
        },
        "audiences": [
            {
                "name": "Engineering managers",
                "description": "First-line and senior managers.",
                "needs": ["better team systems"],
                "interests": ["leadership"],
                "desired_action": "Join a thoughtful discussion",
            }
        ],
        "pillars": [
            {
                "name": "Engineering leadership",
                "description": "Lessons from building healthy teams.",
                "target_percentage": 100,
                "example_topics": ["planning", "feedback"],
            }
        ],
    }

    response = client.put("/api/strategy", json=payload)
    assert response.status_code == 200
    assert response.json()["brand"]["display_name"] == "Ada Example"

    saved = client.get("/api/strategy")
    assert saved.status_code == 200
    assert saved.json()["pillars"][0]["target_percentage"] == 100

    audit = client.get("/api/audit-events")
    assert audit.status_code == 200
    assert audit.json()[0]["event_type"] == "strategy.updated"


def test_partial_pillar_allocation_can_be_saved_during_editing(client) -> None:
    response = client.put(
        "/api/strategy",
        json={
            "brand": {},
            "voice": {},
            "audiences": [],
            "pillars": [
                {
                    "name": "One incomplete pillar",
                    "target_percentage": 60,
                }
            ],
        },
    )

    assert response.status_code == 200
    assert response.json()["pillars"][0]["target_percentage"] == 60


def test_empty_strategy_sections_can_be_autosaved_while_being_filled(client) -> None:
    response = client.put(
        "/api/strategy",
        json={"brand": {}, "voice": {}, "audiences": [{}], "pillars": [{}]},
    )

    assert response.status_code == 200
    assert response.json()["audiences"][0]["name"] == ""
    assert response.json()["pillars"][0]["name"] == ""


def test_repeated_strategy_saves_preserve_child_ids_and_idea_links(client) -> None:
    from app.models import ContentIdea

    payload = {
        "brand": {},
        "voice": {},
        "audiences": [{"name": "Audience"}],
        "pillars": [{"name": "Pillar", "target_percentage": 60}],
    }
    initial = client.put("/api/strategy", json=payload)
    assert initial.status_code == 200
    audience_id = initial.json()["audiences"][0]["id"]
    pillar_id = initial.json()["pillars"][0]["id"]

    session_factory = client.app.state.test_session_factory
    with session_factory() as session:
        session.info["workspace_id"] = client.app.state.test_workspace_id
        idea = ContentIdea(
            title="Linked idea",
            summary="The strategy references this idea.",
            audience_id=audience_id,
            pillar_id=pillar_id,
        )
        session.add(idea)
        session.commit()
        idea_id = idea.id

    payload["audiences"][0].update({"id": audience_id, "description": "Updated"})
    payload["pillars"][0].update({"id": pillar_id, "description": "Updated"})
    updated = client.put("/api/strategy", json=payload)

    assert updated.status_code == 200
    assert updated.json()["audiences"][0]["id"] == audience_id
    assert updated.json()["pillars"][0]["id"] == pillar_id
    with session_factory() as session:
        session.info["workspace_id"] = client.app.state.test_workspace_id
        idea = session.get(ContentIdea, idea_id)
        assert idea.audience_id == audience_id
        assert idea.pillar_id == pillar_id

    payload["audiences"] = []
    payload["pillars"] = []
    removed = client.put("/api/strategy", json=payload)

    assert removed.status_code == 200
    with session_factory() as session:
        session.info["workspace_id"] = client.app.state.test_workspace_id
        idea = session.get(ContentIdea, idea_id)
        assert idea.audience_id is None
        assert idea.pillar_id is None

