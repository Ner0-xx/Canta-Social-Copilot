import os

os.environ["DATABASE_URL"] = "sqlite:///:memory:"

from cryptography.fernet import Fernet

os.environ["X_REFRESH_TOKEN_ENCRYPTION_KEY"] = Fernet.generate_key().decode("ascii")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # Register all models on Base.metadata
from app.auth import verify_jwt
from app.db import Base, get_db, get_unscoped_db
from app.main import app
from app.models import Workspace


@pytest.fixture
def client(monkeypatch) -> TestClient:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    testing_session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(engine)

    with testing_session() as session:
        workspace = Workspace(owner_user_id="test-user")
        session.add(workspace)
        session.commit()
        workspace_id = workspace.id
    app.state.test_session_factory = testing_session
    app.state.test_workspace_id = workspace_id

    def override_get_db():
        with testing_session() as session:
            session.info["workspace_id"] = workspace_id
            yield session

    def override_get_unscoped_db():
        with testing_session() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_unscoped_db] = override_get_unscoped_db
    app.dependency_overrides[verify_jwt] = lambda: {"sub": "test-user"}
    monkeypatch.setattr("app.main.restore_pending_scheduled_jobs", lambda: 0)
    monkeypatch.setattr("app.main.sync_all_active_sources", lambda: None)
    monkeypatch.setattr("app.main.purge_all_expired_research", lambda: None)
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
