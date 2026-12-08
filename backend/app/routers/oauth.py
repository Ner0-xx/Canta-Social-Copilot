import hashlib
import logging
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.auth import verify_jwt
from app.config import get_settings
from app.db import get_db, get_unscoped_db
from app.models import OAuthAuthorizationState, OAuthConnection
from app.services.linkedin import LinkedInService
from app.services.token_crypto import TokenEncryptionError, decrypt_token, encrypt_token
from app.services.x_oauth import refresh_x_connection
from app.services.x_service import XService

settings = get_settings()
logger = logging.getLogger(__name__)
router = APIRouter(prefix="/oauth", tags=["oauth"])
SUPPORTED_PLATFORMS = {"linkedin", "x"}
AUTHORIZATION_STATE_TTL = timedelta(minutes=10)


class OAuthStatusResponse(BaseModel):
    connected: bool
    platform: str
    account_name: str | None = None
    expires_at: datetime | None = None
    token_expired: bool = False
    refresh_token_available: bool = False


class OAuthLoginResponse(BaseModel):
    authorization_url: str


def _frontend_redirect(**query: str) -> RedirectResponse:
    frontend_origin = settings.frontend_origin.split(",")[0].strip().rstrip("/")
    return RedirectResponse(
        f"{frontend_origin}/settings?{urlencode(query)}",
        status_code=303,
    )


def _hash_state(state: str) -> str:
    return hashlib.sha256(state.encode("utf-8")).hexdigest()


@router.get("/{platform}/status", response_model=OAuthStatusResponse)
def get_oauth_status(
    platform: str,
    session: Annotated[Session, Depends(get_db)],
    _user: Annotated[object, Depends(verify_jwt)],
) -> OAuthStatusResponse:
    if platform not in SUPPORTED_PLATFORMS:
        raise HTTPException(status_code=400, detail="Unsupported platform")

    conn = session.scalar(select(OAuthConnection).where(OAuthConnection.platform == platform))
    if not conn:
        return OAuthStatusResponse(connected=False, platform=platform)

    is_expired = bool(
        conn.expires_at
        and conn.expires_at < datetime.now(UTC).replace(tzinfo=None)
    )
    return OAuthStatusResponse(
        connected=True,
        platform=platform,
        account_name=conn.account_name,
        expires_at=conn.expires_at,
        token_expired=is_expired,
        refresh_token_available=bool(conn.encrypted_refresh_token),
    )


@router.post("/x/refresh", response_model=OAuthStatusResponse)
async def refresh_x_oauth(
    session: Annotated[Session, Depends(get_db)],
    _user: Annotated[object, Depends(verify_jwt)],
) -> OAuthStatusResponse:
    connection = session.scalar(
        select(OAuthConnection)
        .where(OAuthConnection.platform == "x")
        .with_for_update()
    )
    if not connection:
        raise HTTPException(status_code=404, detail="No X account is connected.")

    try:
        await refresh_x_connection(connection, session)
    except Exception as exc:
        logger.warning("Failed to refresh X access token: %s", exc)
        raise HTTPException(
            status_code=502,
            detail=(
                "Could not refresh the X connection. Reconnect X if it does not recover."
            ),
        ) from exc

    return OAuthStatusResponse(
        connected=True,
        platform="x",
        account_name=connection.account_name,
        expires_at=connection.expires_at,
        token_expired=False,
        refresh_token_available=bool(connection.encrypted_refresh_token),
    )


@router.delete("/{platform}")
def disconnect_oauth(
    platform: str,
    session: Annotated[Session, Depends(get_db)],
    _user: Annotated[object, Depends(verify_jwt)],
) -> dict[str, bool | str]:
    if platform not in SUPPORTED_PLATFORMS:
        raise HTTPException(status_code=400, detail="Unsupported platform")

    connection = session.scalar(
        select(OAuthConnection).where(OAuthConnection.platform == platform)
    )
    if connection:
        session.delete(connection)
        session.commit()

    return {"disconnected": True, "platform": platform}


@router.post("/{platform}/login", response_model=OAuthLoginResponse)
def oauth_login(
    platform: str,
    session: Annotated[Session, Depends(get_db)],
    _user: Annotated[object, Depends(verify_jwt)],
) -> OAuthLoginResponse:
    if platform not in SUPPORTED_PLATFORMS:
        raise HTTPException(status_code=400, detail="Unsupported platform")

    backend_base_url = settings.backend_base_url.rstrip("/")
    redirect_uri = f"{backend_base_url}/api/oauth/{platform}/callback"
    state = secrets.token_urlsafe(32)
    verifier: str | None = None

    if platform == "linkedin":
        authorization_url = LinkedInService().get_authorization_url(
            redirect_uri=redirect_uri,
            state=state,
        )
    else:
        x_service = XService()
        verifier = x_service.generate_pkce_verifier()
        challenge = x_service.generate_pkce_challenge(verifier)
        authorization_url = x_service.get_authorization_url(
            redirect_uri=redirect_uri,
            state=state,
            code_challenge=challenge,
        )

    session.execute(
        delete(OAuthAuthorizationState).where(
            OAuthAuthorizationState.expires_at
            < datetime.now(UTC).replace(tzinfo=None)
        )
    )
    try:
        encrypted_verifier = encrypt_token(verifier) if verifier else None
    except TokenEncryptionError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    session.add(
        OAuthAuthorizationState(
            state_hash=_hash_state(state),
            workspace_id=session.info["workspace_id"],
            platform=platform,
            encrypted_pkce_verifier=encrypted_verifier,
            expires_at=datetime.now(UTC).replace(tzinfo=None) + AUTHORIZATION_STATE_TTL,
        )
    )
    session.commit()
    return OAuthLoginResponse(authorization_url=authorization_url)


@router.get("/{platform}/callback")
async def oauth_callback(
    platform: str,
    session: Annotated[Session, Depends(get_unscoped_db)],
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
) -> RedirectResponse:
    if platform not in SUPPORTED_PLATFORMS:
        raise HTTPException(status_code=400, detail="Unsupported platform")
    if not state:
        return _frontend_redirect(error="invalid_state")

    auth_state = session.scalar(
        select(OAuthAuthorizationState)
        .where(OAuthAuthorizationState.state_hash == _hash_state(state))
        .with_for_update()
    )
    now = datetime.now(UTC).replace(tzinfo=None)
    if (
        auth_state is None
        or auth_state.platform != platform
        or auth_state.expires_at <= now
    ):
        return _frontend_redirect(error="invalid_or_expired_state")

    workspace_id = auth_state.workspace_id
    encrypted_verifier = auth_state.encrypted_pkce_verifier
    session.delete(auth_state)
    session.commit()
    session.info["workspace_id"] = workspace_id

    if error:
        logger.info("OAuth authorization was declined or rejected for %s.", platform)
        return _frontend_redirect(error="authorization_failed", platform=platform)
    if not code:
        return _frontend_redirect(error="no_authorization_code", platform=platform)

    backend_base_url = settings.backend_base_url.rstrip("/")
    redirect_uri = f"{backend_base_url}/api/oauth/{platform}/callback"

    try:
        if platform == "linkedin":
            linkedin = LinkedInService()
            token_data = await linkedin.exchange_code_for_token(code, redirect_uri)
            access_token = token_data.get("access_token")
            expires_in = token_data.get("expires_in", 5184000)
            if not isinstance(access_token, str) or not access_token:
                raise ValueError("LinkedIn did not return an access token.")
            if not isinstance(expires_in, (int, float)) or expires_in <= 0:
                raise ValueError("LinkedIn did not return a valid token lifetime.")

            profile = await linkedin.get_user_profile(access_token)
            account_name = profile.get("name", "LinkedIn User")
            scopes = ["w_member_social", "openid", "profile", "email"]
            encrypted_refresh_token = None
        else:
            if not encrypted_verifier:
                return _frontend_redirect(error="pkce_state_missing", platform=platform)
            x_service = XService()
            verifier = decrypt_token(encrypted_verifier)
            token_data = await x_service.exchange_code_for_token(
                code, redirect_uri, verifier
            )
            access_token = token_data.get("access_token")
            expires_in = token_data.get("expires_in", 7200)
            if not isinstance(access_token, str) or not access_token:
                raise ValueError("X did not return an access token.")
            if not isinstance(expires_in, (int, float)) or expires_in <= 0:
                raise ValueError("X did not return a valid token lifetime.")

            profile = await x_service.get_user_profile(access_token)
            account_name = profile.get("username", "X User")
            scopes = list(x_service.AUTHORIZATION_SCOPES)
            refresh_token = token_data.get("refresh_token")
            encrypted_refresh_token = (
                encrypt_token(refresh_token)
                if isinstance(refresh_token, str) and refresh_token
                else None
            )

        connection = session.scalar(
            select(OAuthConnection)
            .where(OAuthConnection.platform == platform)
            .with_for_update()
        )
        if connection is None:
            connection = OAuthConnection(platform=platform)
            session.add(connection)

        connection.account_name = account_name
        connection.encrypted_tokens = encrypt_token(access_token)
        connection.scopes = scopes
        connection.expires_at = now + timedelta(seconds=expires_in)
        connection.encrypted_refresh_token = encrypted_refresh_token
        session.commit()
        return _frontend_redirect(success="1", platform=platform)
    except Exception:
        session.rollback()
        logger.exception("OAuth token exchange failed for %s.", platform)
        return _frontend_redirect(error="token_exchange_failed", platform=platform)
