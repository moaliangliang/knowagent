import uuid
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth.deps import require_auth, optional_auth
from app.auth.utils import (
    hash_password, verify_password, create_jwt, decode_jwt,
    generate_invite_token, serialize_user,
)
from app.db.models import Organization, User, InviteToken, user_group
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
    org_id: str | None = None

class AdminUpdateUserRequest(BaseModel):
    display_name: str | None = None
    role: str | None = None
    is_active: bool | None = None
    org_id: str | None = None


@router.get("/me")
def get_current_user(
    db: Session = Depends(get_db),
    user: dict = Depends(require_auth),
):
    # Dev mode: return synthetic admin user
    if user.get("sub") == "00000000-0000-0000-0000-000000000001":
        return {
            "id": "00000000-0000-0000-0000-000000000001",
            "username": "admin",
            "display_name": "Dev Admin",
            "role": "admin",
            "is_active": True,
        }
    u = db.query(User).filter(User.id == user["sub"]).first()
    if not u:
        raise HTTPException(status_code=404, detail="User not found")
    return serialize_user(u)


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
        domain=".knowagent.com.cn",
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
        key="session", value=token, httponly=True, samesite="lax", domain=".knowagent.com.cn", max_age=24 * 3600,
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

    # Attach group_ids for each user
    user_group_map = {}
    if users:
        rows = db.execute(
            user_group.select().where(
                user_group.c.user_id.in_([u.id for u in users])
            )
        ).fetchall()
        for row in rows:
            user_group_map.setdefault(str(row.user_id), []).append(str(row.group_id))

    result = []
    for u in users:
        ud = serialize_user(u)
        ud["group_ids"] = user_group_map.get(str(u.id), [])

        # Include org path
        if u.org_id:
            org = db.query(Organization).filter(Organization.id == u.org_id).first()
            if org:
                ud["org_name"] = org.name
                # Build path to root
                path_parts = [org.name]
                parent = org
                while parent.parent_id:
                    parent = db.query(Organization).filter(Organization.id == parent.parent_id).first()
                    if parent:
                        path_parts.append(parent.name)
                    else:
                        break
                ud["org_path"] = " / ".join(reversed(path_parts))
        result.append(ud)
    return result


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
    org_id = uuid.UUID(req.org_id) if req.org_id else None
    if req.org_id and not db.query(Organization).filter(Organization.id == org_id).first():
        raise HTTPException(status_code=404, detail="Organization not found")

    user = User(
        username=req.username,
        password_hash=hash_password(random_pw),
        display_name=req.display_name or req.username,
        role=req.role,
        is_active=False,
        org_id=org_id,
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
    if req.org_id is not None:
        if req.org_id == "":
            user.org_id = None
        else:
            org = db.query(Organization).filter(Organization.id == req.org_id).first()
            if not org:
                raise HTTPException(status_code=404, detail="Organization not found")
            user.org_id = uuid.UUID(req.org_id)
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
