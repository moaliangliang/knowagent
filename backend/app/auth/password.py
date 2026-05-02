import uuid
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth.deps import require_auth
from app.auth.utils import (
    hash_password, verify_password, create_jwt, decode_jwt,
    generate_invite_token, serialize_user,
)
from app.db.models import User, InviteToken
from app.db.session import get_db
from app.config import settings

router = APIRouter()


class LoginRequest(BaseModel):
    username: str
    password: str

class SetPasswordRequest(BaseModel):
    token: str
    password: str

class AdminCreateUserRequest(BaseModel):
    username: str
    display_name: str = ""
    role: str = "user"

class AdminUpdateUserRequest(BaseModel):
    display_name: str | None = None
    role: str | None = None
    is_active: bool | None = None


@router.post("/login")
def login(request: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == request.username).first()
    if not user or not verify_password(request.password, user.password_hash):
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="账号已被停用")

    token = create_jwt(str(user.id), user.role, user.display_name or user.username)
    resp = JSONResponse(content={"user": serialize_user(user), "token": token})
    resp.set_cookie(
        key="session",
        value=token,
        httponly=True,
        samesite="lax",
        max_age=24 * 3600,
    )
    return resp


@router.post("/set-password")
def set_password(request: SetPasswordRequest, db: Session = Depends(get_db)):
    invite = db.query(InviteToken).filter(
        InviteToken.token == request.token,
        InviteToken.used_at.is_(None),
        InviteToken.expires_at > datetime.now(timezone.utc),
    ).first()
    if not invite:
        raise HTTPException(status_code=400, detail="邀请链接无效或已过期")

    if len(request.password) < 6:
        raise HTTPException(status_code=400, detail="密码至少6位")

    user = db.query(User).filter(User.id == invite.used_by).first()
    if not user:
        raise HTTPException(status_code=400, detail="邀请用户不存在")

    user.password_hash = hash_password(request.password)
    user.is_active = True
    invite.used_at = datetime.now(timezone.utc)
    invite.used_by = user.id
    db.commit()

    token = create_jwt(str(user.id), user.role, user.display_name or user.username)
    resp = JSONResponse(content={"user": serialize_user(user), "token": token})
    resp.set_cookie(
        key="session", value=token, httponly=True, samesite="lax", max_age=24 * 3600,
    )
    return resp


@router.get("/admin/users")
def admin_list_users(
    db: Session = Depends(get_db),
    admin: dict = Depends(require_auth),
):
    if admin.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin only")
    users = db.query(User).order_by(User.created_at.desc()).all()
    return [serialize_user(u) for u in users]


@router.post("/admin/users")
def admin_create_user(
    req: AdminCreateUserRequest,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_auth),
):
    if admin.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin only")

    existing = db.query(User).filter(User.username == req.username).first()
    if existing:
        raise HTTPException(status_code=409, detail="用户名已存在")

    random_pw = generate_invite_token()[:12]
    user = User(
        username=req.username,
        password_hash=hash_password(random_pw),
        display_name=req.display_name or req.username,
        role=req.role,
        is_active=False,
    )
    db.add(user)
    db.flush()

    invite = InviteToken(
        created_by=uuid.UUID(admin["sub"]),
        used_by=user.id,
        token=generate_invite_token(),
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
    )
    db.add(invite)
    db.commit()

    invite_link = f"{settings.platform_url}/invite?token={invite.token}"
    return {
        "user": serialize_user(user),
        "invite_link": invite_link,
    }


@router.patch("/admin/users/{user_id}")
def admin_update_user(
    user_id: str,
    req: AdminUpdateUserRequest,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_auth),
):
    if admin.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin only")

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if req.display_name is not None:
        user.display_name = req.display_name
    if req.role is not None:
        user.role = req.role
    if req.is_active is not None:
        user.is_active = req.is_active
    db.commit()
    return serialize_user(user)


@router.post("/admin/users/{user_id}/reset-invite")
def admin_reset_invite(
    user_id: str,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_auth),
):
    if admin.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin only")

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    invite = InviteToken(
        created_by=uuid.UUID(admin["sub"]),
        used_by=user.id,
        token=generate_invite_token(),
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
    )
    db.add(invite)
    db.commit()

    invite_link = f"{settings.platform_url}/invite?token={invite.token}"
    return {"invite_link": invite_link}
