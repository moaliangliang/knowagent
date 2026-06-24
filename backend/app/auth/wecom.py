"""WeCom (企业微信) OAuth login and account binding routes.

Two authentication flows:
1. **Login** (扫码登录): User scans QR → WeCom redirects to callback → auto-create/find user → set JWT cookie
2. **Bind** (绑定已有账号): Authenticated user binds their account to a WeCom identity

Usage:
    from app.auth.wecom import router as wecom_router
    app.include_router(wecom_router, prefix="/api/auth/wecom")
"""
import uuid
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import RedirectResponse, JSONResponse
from sqlalchemy.orm import Session

from app.auth.deps import require_auth
from app.auth.utils import create_jwt, serialize_user
from app.config import settings
from app.db.models import User
from app.db.session import get_db
from app.wecom.client import WeComClient

router = APIRouter()


def _get_client() -> WeComClient | None:
    """Return a WeComClient if configured, else None."""
    if not settings.wecom_corp_id or not settings.wecom_corp_secret or not settings.wecom_agent_id:
        return None
    return WeComClient(settings.wecom_corp_id, settings.wecom_agent_id, settings.wecom_corp_secret)


@router.get("/login")
async def wecom_login(
    redirect: str = Query("/chat", description="Frontend path to redirect after login"),
):
    """Step 1: Redirect user to WeCom QR code scanning page.

    After scanning, WeCom redirects to the callback URL with an auth code.
    """
    if not settings.wecom_oauth_enabled:
        return JSONResponse(
            status_code=501,
            content={"error": "WeCom OAuth not enabled", "detail": "Set WECOM_OAUTH_ENABLED=true and WECOM_CORP_ID/WECOM_CORP_SECRET"},
        )

    client = _get_client()
    if not client:
        return JSONResponse(
            status_code=501,
            content={"error": "WeCom not configured", "detail": "Set WECOM_CORP_ID, WECOM_AGENT_ID, WECOM_CORP_SECRET"},
        )

    callback_url = settings.wecom_oauth_callback_url or f"{settings.platform_url}/api/auth/wecom/callback"
    oauth_url = WeComClient.get_oauth_url(
        corpid=settings.wecom_corp_id,
        agentid=settings.wecom_agent_id,
        redirect_uri=callback_url,
        state=redirect,
    )
    return RedirectResponse(url=oauth_url)


@router.get("/callback")
async def wecom_callback(
    code: str = Query("", description="Auth code from WeCom"),
    state: str = Query("/chat", description="Original redirect path"),
    db: Session = Depends(get_db),
):
    """Step 2: WeCom redirects here after user scans QR code.

    Exchanges auth code for UserId, finds or creates a user account,
    sets JWT cookie, and redirects to the frontend.
    """
    if not code:
        return _redirect_with_error("未获取到授权码", state)

    client = _get_client()
    if not client:
        return _redirect_with_error("企业微信未配置", state)

    try:
        user_info = client.get_user_id_by_code(code)
    except Exception as e:
        return _redirect_with_error(f"企业微信登录失败: {e}", state)

    wecom_userid = user_info.get("UserId")
    if not wecom_userid:
        return _redirect_with_error("未获取到企业微信用户 ID", state)

    # Find or create user by wecom_userid
    user = db.query(User).filter(User.wecom_userid == wecom_userid).first()
    if not user:
        # Auto-create a new user account
        user = User(
            username=f"wecom_{wecom_userid}",
            display_name=wecom_userid,
            wecom_userid=wecom_userid,
            role="user",
            is_active=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)

    if not user.is_active:
        return _redirect_with_error("账号已被停用", state)

    token = create_jwt(str(user.id), user.role, user.display_name or user.username)
    frontend_url = _safe_redirect_url(state)
    resp = RedirectResponse(url=frontend_url)
    resp.set_cookie(
        key="session",
        value=token,
        httponly=True,
        samesite="lax",
        domain=settings.cookie_domain or None,
        max_age=24 * 3600,
    )
    return resp


@router.post("/bind")
async def wecom_bind(
    code: str = Query(..., description="Auth code from WeCom OAuth"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_auth),
):
    """Bind the currently authenticated user to a WeCom account.

    The frontend should first redirect the user through WeCom OAuth to get a code,
    then POST this code to bind it to the current user account.
    """
    client = _get_client()
    if not client:
        raise HTTPException(status_code=501, detail="企业微信未配置")

    try:
        user_info = client.get_user_id_by_code(code)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"获取企业微信用户信息失败: {e}")

    wecom_userid = user_info.get("UserId")
    if not wecom_userid:
        raise HTTPException(status_code=400, detail="未获取到企业微信用户 ID")

    # Check if another user already bound this WeCom account
    existing = db.query(User).filter(
        User.wecom_userid == wecom_userid,
        User.id != uuid.UUID(current_user["sub"]),
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail="该企业微信账号已被其他用户绑定")

    user = db.query(User).filter(User.id == uuid.UUID(current_user["sub"])).first()
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")

    user.wecom_userid = wecom_userid
    db.commit()

    return {"status": "ok", "user": serialize_user(user)}


def _safe_redirect_url(path: str) -> str:
    """Build a safe frontend URL from a path."""
    if not path or path.startswith("http"):
        return path or settings.platform_url
    clean = path.lstrip("/")
    return f"{settings.platform_url}/{clean}"


def _redirect_with_error(message: str, fallback_path: str) -> RedirectResponse:
    """Redirect to frontend with an error parameter."""
    url = _safe_redirect_url(fallback_path)
    separator = "&" if "?" in url else "?"
    return RedirectResponse(url=f"{url}{separator}wecom_error={quote(message)}")
