from urllib.parse import parse_qs, urlparse

from app.models import OAuthAuthorizationState, OAuthConnection
from app.routers import oauth as oauth_router
from app.services.token_crypto import decrypt_token


def _session(client):
    return client.app.state.test_session_factory()


def test_linkedin_oauth_callback_saves_only_the_initiating_workspace(
    client, monkeypatch
):
    def authorization_url(self, redirect_uri, state):
        return f"https://linkedin.example/authorize?state={state}"

    async def exchange_code(self, code, redirect_uri):
        assert code == "linkedin-code"
        return {"access_token": "linkedin-access", "expires_in": 3600}

    async def user_profile(self, access_token):
        assert access_token == "linkedin-access"
        return {"name": "LinkedIn Member"}

    monkeypatch.setattr(
        oauth_router.LinkedInService, "get_authorization_url", authorization_url
    )
    monkeypatch.setattr(
        oauth_router.LinkedInService, "exchange_code_for_token", exchange_code
    )
    monkeypatch.setattr(
        oauth_router.LinkedInService, "get_user_profile", user_profile
    )

    start = client.post("/api/oauth/linkedin/login")
    assert start.status_code == 200
    state = parse_qs(urlparse(start.json()["authorization_url"]).query)["state"][0]

    with _session(client) as session:
        auth_state = session.query(OAuthAuthorizationState).one()
        assert auth_state.workspace_id == client.app.state.test_workspace_id
        assert auth_state.platform == "linkedin"

    callback = client.get(
        "/api/oauth/linkedin/callback",
        params={"code": "linkedin-code", "state": state},
        follow_redirects=False,
    )
    assert callback.status_code == 303
    assert "success=1" in callback.headers["location"]

    with _session(client) as session:
        session.info["workspace_id"] = client.app.state.test_workspace_id
        connection = session.query(OAuthConnection).one()
        assert connection.account_name == "LinkedIn Member"
        assert decrypt_token(connection.encrypted_tokens) == "linkedin-access"
        assert session.query(OAuthAuthorizationState).count() == 0

    replay = client.get(
        "/api/oauth/linkedin/callback",
        params={"code": "linkedin-code", "state": state},
        follow_redirects=False,
    )
    assert "invalid_or_expired_state" in replay.headers["location"]


def test_x_oauth_callback_uses_workspace_bound_pkce_and_encrypts_tokens(
    client, monkeypatch
):
    verifier_values = []

    def authorization_url(self, redirect_uri, state, code_challenge):
        return f"https://x.example/authorize?state={state}&challenge={code_challenge}"

    monkeypatch.setattr(
        oauth_router.XService, "get_authorization_url", authorization_url
    )
    monkeypatch.setattr(
        oauth_router.XService,
        "generate_pkce_verifier",
        lambda self: "secret-verifier",
    )
    monkeypatch.setattr(
        oauth_router.XService,
        "generate_pkce_challenge",
        lambda self, verifier: "challenge-for-" + verifier,
    )

    async def exchange_code(self, code, redirect_uri, verifier):
        verifier_values.append(verifier)
        return {
            "access_token": "x-access",
            "refresh_token": "x-refresh",
            "expires_in": 3600,
        }

    async def user_profile(self, access_token):
        assert access_token == "x-access"
        return {"username": "x_member"}

    monkeypatch.setattr(
        oauth_router.XService, "exchange_code_for_token", exchange_code
    )
    monkeypatch.setattr(
        oauth_router.XService, "get_user_profile", user_profile
    )

    start = client.post("/api/oauth/x/login")
    assert start.status_code == 200
    authorization_url = urlparse(start.json()["authorization_url"])
    query = parse_qs(authorization_url.query)
    state = query["state"][0]
    assert query["challenge"] == ["challenge-for-secret-verifier"]

    with _session(client) as session:
        auth_state = session.query(OAuthAuthorizationState).one()
        assert auth_state.platform == "x"
        assert auth_state.workspace_id == client.app.state.test_workspace_id
        assert auth_state.encrypted_pkce_verifier != "secret-verifier"
        assert decrypt_token(auth_state.encrypted_pkce_verifier) == "secret-verifier"

    callback = client.get(
        "/api/oauth/x/callback",
        params={"code": "x-code", "state": state},
        follow_redirects=False,
    )
    assert callback.status_code == 303
    assert verifier_values == ["secret-verifier"]

    with _session(client) as session:
        session.info["workspace_id"] = client.app.state.test_workspace_id
        connection = session.query(OAuthConnection).one()
        assert connection.account_name == "x_member"
        assert decrypt_token(connection.encrypted_tokens) == "x-access"
        assert decrypt_token(connection.encrypted_refresh_token) == "x-refresh"

