from fastapi import HTTPException, Request, Depends

import app.auth.router as auth_router
from app.auth.utils import decode_jwt


def _is_dev_mode() -> bool:
    return not auth_router._oidc_configured


def _get_user_from_request(request: Request) -> dict | None:
    token = request.cookies.get("session") or request.headers.get("Authorization", "").replace("Bearer ", "")
    if token:
        payload = decode_jwt(token)
        if payload:
            return payload
    if _is_dev_mode():
        return {"sub": "00000000-0000-0000-0000-000000000001", "role": "admin", "name": "Dev User"}
    return None


async def require_auth(request: Request) -> dict:
    user = _get_user_from_request(request)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user


async def optional_auth(request: Request) -> dict | None:
    return _get_user_from_request(request)


def require_admin(admin: dict = Depends(require_auth)) -> dict:
    if admin.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin only")
    return admin
