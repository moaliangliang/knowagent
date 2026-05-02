"""OIDC SSO login/logout routes.

Usage:
  from app.auth.router import router as auth_router
  app.include_router(auth_router, prefix="/api/auth")
"""
import json
import os
from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt
from authlib.integrations.starlette_client import OAuth
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from starlette.middleware.sessions import SessionMiddleware

from app.config import settings

router = APIRouter()

JWT_SECRET = settings.jwt_secret_key
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_HOURS = 24

oauth = OAuth()

_initialized = False
_oidc_configured = True  # will be set to False if OIDC env vars are missing


def init_auth(app):
    """Register SessionMiddleware and OIDC client on the FastAPI app."""
    global _initialized
    if _initialized:
        return
    _initialized = True

    # SessionMiddleware stores OIDC state in an encrypted cookie
    app.add_middleware(SessionMiddleware, secret_key=JWT_SECRET)

    issuer = os.environ.get("OIDC_ISSUER", "")
    client_id = os.environ.get("OIDC_CLIENT_ID", "")
    client_secret = os.environ.get("OIDC_CLIENT_SECRET", "")

    global _oidc_configured
    if client_id and client_secret and issuer:
        _oidc_configured = True
        oauth.register(
            name="sso",
            server_metadata_url=f"{issuer}/.well-known/openid-configuration",
            client_id=client_id,
            client_secret=client_secret,
            client_kwargs={"scope": os.environ.get("OIDC_SCOPE", "openid email profile")},
        )
        return True
    _oidc_configured = False
    return False


def _create_jwt(user_info: dict) -> str:
    payload = {
        "sub": user_info.get("sub", ""),
        "name": user_info.get("name", ""),
        "email": user_info.get("email", ""),
        "avatar": user_info.get("picture", ""),
        "exp": datetime.now(timezone.utc) + timedelta(hours=JWT_EXPIRE_HOURS),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def _decode_jwt(token: str) -> Optional[dict]:
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.PyJWTError:
        return None


def get_current_user(request: Request) -> Optional[dict]:
    """Extract current user from JWT cookie or Authorization header."""
    token = request.cookies.get("session") or request.headers.get("Authorization", "").replace("Bearer ", "")
    if not token:
        return None
    return _decode_jwt(token)


@router.get("/login")
async def login(request: Request):
    """Redirect to OIDC provider login page."""
    redirect_uri = str(request.base_url) + "api/auth/callback"
    client = oauth.create_client("sso")
    if not client:
        return JSONResponse(
            status_code=501,
            content={"error": "SSO not configured", "detail": "Set OIDC_ISSUER, OIDC_CLIENT_ID, OIDC_CLIENT_SECRET"},
        )
    return await client.authorize_redirect(request, redirect_uri)


@router.get("/callback")
async def callback(request: Request):
    """OIDC callback — exchange code for tokens, create session, redirect to frontend."""
    client = oauth.create_client("sso")
    if not client:
        raise HTTPException(status_code=501, detail="SSO not configured")

    token = await client.authorize_access_token(request)
    user_info = token.get("userinfo") or token.get("id_token") or {}

    if isinstance(user_info, str):
        user_info = json.loads(user_info)

    session_token = _create_jwt(user_info)

    frontend_url = os.environ.get("FRONTEND_URL", "http://localhost:3000")
    resp = RedirectResponse(url=frontend_url)
    resp.set_cookie(
        key="session",
        value=session_token,
        httponly=True,
        samesite="lax",
        max_age=JWT_EXPIRE_HOURS * 3600,
    )
    return resp


@router.get("/me")
def me(request: Request):
    """Return current user info, or 401."""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user


@router.post("/logout")
async def logout():
    """Clear session cookie."""
    resp = JSONResponse(content={"ok": True})
    resp.delete_cookie("session")
    return resp
