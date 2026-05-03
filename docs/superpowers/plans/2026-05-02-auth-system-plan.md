# Auth System Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Built-in username/password authentication with admin invite flow (Phase 1 of auth system)

**Architecture:** New `User`/`InviteToken` models in `db/models.py`. Password auth routes in `auth/password.py` (login, set-password, admin user management). Existing OIDC router remains untouched — JWT utilities are shared. Frontend adds login/invoice/admin pages and Navbar with AuthContext.

**Tech Stack:** FastAPI + bcrypt + PyJWT + SQLAlchemy (backend); Next.js 14 + React Context (frontend)

---

## File Map

### Backend (modify)
| File | Change |
|------|--------|
| `backend/app/db/models.py` | Add `User`, `InviteToken` models; update `init_db()` for admin bootstrap |
| `backend/app/auth/deps.py` | Update dev bypass to check user table |
| `backend/app/main.py` | Register password auth router |
| `backend/requirements.txt` | Add `bcrypt` |

### Backend (create)
| File | Purpose |
|------|---------|
| `backend/app/auth/utils.py` | Password hashing, JWT creation/decode, invite token generation |
| `backend/app/auth/password.py` | Routes: login, set-password, admin user CRUD |

### Frontend (create)
| File | Purpose |
|------|---------|
| `frontend/lib/auth-api.ts` | Login, set-password, admin user API calls |
| `frontend/lib/context/AuthContext.tsx` | Auth state provider (user info, login/logout) |
| `frontend/components/Navbar.tsx` | Top nav: user name, role badge, logout |
| `frontend/app/login/page.tsx` | Username + password login form |
| `frontend/app/invite/page.tsx` | Set password form for invite |
| `frontend/app/admin/users/page.tsx` | Admin: user list, create, edit role/status |

### Frontend (modify)
| File | Change |
|------|--------|
| `frontend/app/layout.tsx` | Wrap with AuthContext, add Navbar |
| `frontend/lib/api.ts` | Add `credentials: "include"` to all fetch calls |

---

### Task 1: Backend models — User + InviteToken

**Files:**
- Modify: `backend/app/db/models.py`

- [ ] **Step 1: Add User and InviteToken models**

Add to `backend/app/db/models.py` after the existing `Message` class:

```python
import secrets
from datetime import datetime, timezone, timedelta


class User(Base):
    __tablename__ = "users"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    username = Column(String(100), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    display_name = Column(String(100), default="")
    role = Column(String(20), default="user")  # admin, user
    is_active = Column(Boolean, default=True)
    wecom_userid = Column(String(100), nullable=True)
    created_at = Column(DateTime, default=datetime.now(timezone.utc))


class InviteToken(Base):
    __tablename__ = "invite_tokens"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    created_by = Column(UUID(as_uuid=True), nullable=False)
    used_by = Column(UUID(as_uuid=True), nullable=True)
    token = Column(String(64), unique=True, nullable=False, index=True)
    expires_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.now(timezone.utc))
```

- [ ] **Step 2: Update init_db() for admin bootstrap**

Replace the existing `init_db()`:

```python
def init_db():
    Base.metadata.create_all(bind=engine)
    _bootstrap_admin()


def _bootstrap_admin():
    session = SessionLocal()
    try:
        if session.query(User).count() == 0:
            from app.auth.utils import hash_password
            username = os.environ.get("ADMIN_USERNAME", "admin")
            password = os.environ.get("ADMIN_PASSWORD", "admin123")
            admin = User(
                username=username,
                password_hash=hash_password(password),
                display_name="Administrator",
                role="admin",
            )
            session.add(admin)
            session.commit()
    finally:
        session.close()
```

Also add `import os` at the top of models.py if not already there.

- [ ] **Step 3: Run existing tests to verify no regression**

Run: `cd backend && python -m pytest tests/ -v`
Expected: 35 passed

- [ ] **Step 4: Commit**

```bash
git add backend/app/db/models.py
git commit -m "feat: add User and InviteToken models with admin bootstrap"
```

---

### Task 2: Backend auth utilities

**Files:**
- Create: `backend/app/auth/utils.py`

- [ ] **Step 1: Write utility functions**

```python
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt
import jwt

from app.config import settings

JWT_SECRET = settings.jwt_secret_key
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_HOURS = 24


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode(), password_hash.encode())


def create_jwt(user_id: str, role: str, display_name: str) -> str:
    payload = {
        "sub": user_id,
        "role": role,
        "name": display_name,
        "exp": datetime.now(timezone.utc) + timedelta(hours=JWT_EXPIRE_HOURS),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def decode_jwt(token: str) -> Optional[dict]:
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.PyJWTError:
        return None


def generate_invite_token() -> str:
    return secrets.token_urlsafe(48)


def serialize_user(user) -> dict:
    return {
        "id": str(user.id),
        "username": user.username,
        "display_name": user.display_name,
        "role": user.role,
        "is_active": user.is_active,
        "wecom_userid": user.wecom_userid,
        "created_at": user.created_at.isoformat() if user.created_at else "",
    }
```

- [ ] **Step 2: Run a quick import check**

Run: `cd backend && python -c "from app.auth.utils import hash_password, verify_password; h = hash_password('test'); assert verify_password('test', h); print('OK')"`
Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add backend/app/auth/utils.py
git commit -m "feat: add auth utilities (password hashing, JWT, invite tokens)"
```

---

### Task 3: Backend auth routes — login, set-password, admin user management

**Files:**
- Create: `backend/app/auth/password.py`
- Modify: `backend/app/main.py`
- Modify: `backend/app/auth/deps.py`
- Modify: `backend/requirements.txt`

- [ ] **Step 1: Add bcrypt to requirements.txt**

Add to `backend/requirements.txt`:
```
bcrypt==4.2.1
```

- [ ] **Step 2: Create password.py with all routes**

```python
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import or_

from app.auth.deps import require_auth
from app.auth.utils import (
    hash_password, verify_password, create_jwt, decode_jwt,
    generate_invite_token, serialize_user,
)
from app.db.models import User, InviteToken
from app.db.session import get_db

router = APIRouter()


# --- Request/Response models ---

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


# --- Public routes ---

@router.post("/login")
def login(request: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == request.username).first()
    if not user or not verify_password(request.password, user.password_hash):
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="账号已被停用")

    token = create_jwt(str(user.id), user.role, user.display_name or user.username)
    resp = JSONResponse(content={
        "user": serialize_user(user),
        "token": token,
    })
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

    user = db.query(User).filter(User.id == invite.created_by).first()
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


# NOTE: `/me` and `/logout` routes are NOT duplicated here —
# the existing routes in auth/router.py already handle JWT cookie validation.
# Password auth JWT uses the same cookie name (`session`) and signing key,
# so they work with the existing endpoints.
# 
# We update the existing `/me` in auth/router.py to include `role` in its response
# (see Task 3 step 3 — update router.py).

# --- Admin routes ---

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
    db.commit()

    invite = InviteToken(
        created_by=uuid.UUID(admin["sub"]),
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
        token=generate_invite_token(),
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
    )
    db.add(invite)
    db.commit()

    invite_link = f"{settings.platform_url}/invite?token={invite.token}"
    return {"invite_link": invite_link}
```

Note: Add `import uuid` at the top of password.py.

- [ ] **Step 3: Update existing /me route in router.py to include role**

The current `router.py` has `@router.get("/me")` that returns the raw JWT payload. Password auth JWTs include a `role` field. Update the route:

```python
@router.get("/me")
def me(request: Request):
    """Return current user info, or 401."""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user
```

This already works because `get_current_user` returns the decoded JWT payload which now includes `role` (from password auth) or `email`/`avatar` (from OIDC auth). No code change needed — just confirm it works for both.

- [ ] **Step 4: Update deps.py to check user table for dev mode**

```python
from fastapi import HTTPException, Request

import app.auth.router as auth_router
from app.auth.utils import decode_jwt


def _is_dev_mode() -> bool:
    return not auth_router._oidc_configured


def _get_user_from_request(request: Request) -> dict | None:
    """Try JWT cookie first, then fall back to dev dummy."""
    token = request.cookies.get("session") or request.headers.get("Authorization", "").replace("Bearer ", "")
    if token:
        payload = decode_jwt(token)
        if payload:
            return payload
    if _is_dev_mode():
        return {"sub": "dev-user", "role": "admin", "name": "Dev User"}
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
```

- [ ] **Step 4: Register routes in main.py**

Add import and include:
```python
from app.auth.password import router as password_auth_router
```
After the existing `app.include_router(auth_router, prefix="/api/auth")`, add:
```python
app.include_router(password_auth_router, prefix="/api/auth")
```

- [ ] **Step 5: Run tests**

Run: `cd backend && python -m pytest tests/ -v`
Expected: 35 passed (new routes don't break existing)

- [ ] **Step 6: Commit**

```bash
git add backend/app/auth/password.py backend/app/auth/deps.py backend/app/main.py backend/requirements.txt
git commit -m "feat: add password auth routes (login, set-password, admin user management)"
```

---

### Task 4: Frontend auth API + context + Navbar

**Files:**
- Create: `frontend/lib/auth-api.ts`
- Create: `frontend/lib/context/AuthContext.tsx`
- Create: `frontend/components/Navbar.tsx`
- Modify: `frontend/app/layout.tsx`
- Modify: `frontend/lib/api.ts`

- [ ] **Step 1: Create auth-api.ts**

```typescript
const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export interface User {
  id: string;
  username: string;
  display_name: string;
  role: string;
  is_active: boolean;
  created_at: string;
}

export async function login(username: string, password: string): Promise<{ user: User; token: string }> {
  const res = await fetch(`${API_BASE}/api/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
    credentials: "include",
  });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new Error((data as any).detail || "登录失败");
  }
  return res.json();
}

export async function setPassword(token: string, password: string): Promise<{ user: User; token: string }> {
  const res = await fetch(`${API_BASE}/api/auth/set-password`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token, password }),
    credentials: "include",
  });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new Error((data as any).detail || "设置密码失败");
  }
  return res.json();
}

export async function getMe(): Promise<User> {
  const res = await fetch(`${API_BASE}/api/auth/me`, { credentials: "include" });
  if (!res.ok) throw new Error("Not authenticated");
  return res.json();
}

export async function logout(): Promise<void> {
  await fetch(`${API_BASE}/api/auth/logout`, {
    method: "POST",
    credentials: "include",
  });
}

// Admin API
export async function adminListUsers(): Promise<User[]> {
  const res = await fetch(`${API_BASE}/api/auth/admin/users`, { credentials: "include" });
  if (!res.ok) throw new Error("Failed to fetch users");
  return res.json();
}

export async function adminCreateUser(data: { username: string; display_name?: string; role?: string }): Promise<{ user: User; invite_link: string }> {
  const res = await fetch(`${API_BASE}/api/auth/admin/users`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
    credentials: "include",
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as any).detail || "创建用户失败");
  }
  return res.json();
}

export async function adminUpdateUser(id: string, data: { display_name?: string; role?: string; is_active?: boolean }): Promise<User> {
  const res = await fetch(`${API_BASE}/api/auth/admin/users/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
    credentials: "include",
  });
  if (!res.ok) throw new Error("Failed to update user");
  return res.json();
}
```

- [ ] **Step 2: Create AuthContext.tsx**

```tsx
"use client";
import React, { createContext, useContext, useEffect, useState } from "react";
import { User, getMe, logout as apiLogout } from "@/lib/auth-api";

interface AuthContextType {
  user: User | null;
  loading: boolean;
  logout: () => Promise<void>;
  refresh: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType>({
  user: null,
  loading: true,
  logout: async () => {},
  refresh: async () => {},
});

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  const refresh = async () => {
    try {
      const u = await getMe();
      setUser(u);
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    refresh();
  }, []);

  const logout = async () => {
    await apiLogout();
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, loading, logout, refresh }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
```

- [ ] **Step 3: Create Navbar.tsx**

```tsx
"use client";
import Link from "next/link";
import { useAuth } from "@/lib/context/AuthContext";

export default function Navbar() {
  const { user, loading, logout } = useAuth();

  return (
    <nav className="bg-white border-b border-gray-200 px-4 py-2 flex items-center justify-between">
      <div className="flex items-center gap-6">
        <Link href="/chat" className="font-semibold text-lg text-blue-600">
          Knowledge Agent
        </Link>
        <Link href="/chat" className="text-sm text-gray-600 hover:text-gray-900">聊天</Link>
        <Link href="/admin" className="text-sm text-gray-600 hover:text-gray-900">文档管理</Link>
        <Link href="/drawings" className="text-sm text-gray-600 hover:text-gray-900">图纸管理</Link>
        {user?.role === "admin" && (
          <Link href="/admin/users" className="text-sm text-gray-600 hover:text-gray-900">用户管理</Link>
        )}
      </div>
      <div className="flex items-center gap-3">
        {loading ? (
          <span className="text-sm text-gray-400">加载中...</span>
        ) : user ? (
          <>
            <span className="text-sm text-gray-700">
              {user.display_name || user.username}
              <span className="ml-1 text-xs text-gray-400">
                ({user.role === "admin" ? "管理员" : "用户"})
              </span>
            </span>
            <button onClick={logout} className="text-sm text-red-500 hover:text-red-700">
              退出
            </button>
          </>
        ) : (
          <Link href="/login" className="text-sm text-blue-600 hover:text-blue-800">登录</Link>
        )}
      </div>
    </nav>
  );
}
```

- [ ] **Step 4: Update layout.tsx to wrap with AuthProvider and add Navbar**

```tsx
import type { Metadata } from "next";
import "./globals.css";
import { AuthProvider } from "@/lib/context/AuthContext";
import Navbar from "@/components/Navbar";

export const metadata: Metadata = {
  title: "Knowledge Agent",
  description: "Enterprise AI Knowledge Assistant",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="zh-CN">
      <body className="min-h-screen bg-gray-50">
        <AuthProvider>
          <Navbar />
          <main className="max-w-5xl mx-auto p-4">{children}</main>
        </AuthProvider>
      </body>
    </html>
  );
}
```

- [ ] **Step 5: Update api.ts to add `credentials: "include"`**

The frontend needs to send cookies with all API requests. Update the `sendMessage` function (and other functions) to include `credentials: "include"`:

In each fetch call in `api.ts`, add `credentials: "include"` to the options. For example:

```typescript
export async function sendMessage(message: string, conversationId?: string) {
  const response = await fetch(`${API_BASE}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, conversation_id: conversationId }),
    credentials: "include",
  });
  ...
}
```

Apply the same to: `uploadDocument`, `listDocuments`, `deleteDocument`, `reprocessDocument`.

- [ ] **Step 6: Build check**

Run: `cd frontend && npx next build 2>&1 | tail -20`
Expected: Build succeeds (may have type errors to fix)

- [ ] **Step 7: Commit**

```bash
git add frontend/lib/auth-api.ts frontend/lib/context/AuthContext.tsx frontend/components/Navbar.tsx frontend/app/layout.tsx frontend/lib/api.ts
git commit -m "feat: add frontend auth API, context, and Navbar"
```

---

### Task 5: Frontend login page

**Files:**
- Create: `frontend/app/login/page.tsx`

- [ ] **Step 1: Create login page**

```tsx
"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { login } from "@/lib/auth-api";
import { useAuth } from "@/lib/context/AuthContext";

export default function LoginPage() {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const router = useRouter();
  const { refresh } = useAuth();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await login(username, password);
      await refresh();
      router.push("/chat");
    } catch (err: any) {
      setError(err.message || "登录失败");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex items-center justify-center min-h-[60vh]">
      <form onSubmit={handleSubmit} className="bg-white p-8 rounded-lg shadow-md w-full max-w-sm">
        <h1 className="text-xl font-bold mb-6 text-center">登录</h1>
        {error && <p className="text-red-500 text-sm mb-4">{error}</p>}
        <input
          type="text"
          placeholder="用户名"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          className="w-full border border-gray-300 rounded px-3 py-2 mb-4 text-sm"
          required
        />
        <input
          type="password"
          placeholder="密码"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          className="w-full border border-gray-300 rounded px-3 py-2 mb-4 text-sm"
          required
        />
        <button
          type="submit"
          disabled={loading}
          className="w-full bg-blue-600 text-white py-2 rounded text-sm hover:bg-blue-700 disabled:opacity-50"
        >
          {loading ? "登录中..." : "登录"}
        </button>
      </form>
    </div>
  );
}
```

- [ ] **Step 2: Build check**

Run: `cd frontend && npx next build 2>&1 | tail -20`
Expected: Build succeeds

- [ ] **Step 3: Commit**

```bash
git add frontend/app/login/page.tsx
git commit -m "feat: add login page"
```

---

### Task 6: Frontend invite page

**Files:**
- Create: `frontend/app/invite/page.tsx`

- [ ] **Step 1: Create invite page**

```tsx
"use client";
import { useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { setPassword } from "@/lib/auth-api";
import { useAuth } from "@/lib/context/AuthContext";

export default function InvitePage() {
  const searchParams = useSearchParams();
  const token = searchParams.get("token") || "";
  const [password, setPw] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const router = useRouter();
  const { refresh } = useAuth();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    if (password.length < 6) {
      setError("密码至少6位");
      return;
    }
    if (password !== confirm) {
      setError("两次密码不一致");
      return;
    }
    setLoading(true);
    try {
      await setPassword(token, password);
      await refresh();
      router.push("/chat");
    } catch (err: any) {
      setError(err.message || "设置密码失败");
    } finally {
      setLoading(false);
    }
  };

  if (!token) {
    return (
      <div className="flex items-center justify-center min-h-[60vh]">
        <p className="text-gray-500">邀请链接无效</p>
      </div>
    );
  }

  return (
    <div className="flex items-center justify-center min-h-[60vh]">
      <form onSubmit={handleSubmit} className="bg-white p-8 rounded-lg shadow-md w-full max-w-sm">
        <h1 className="text-xl font-bold mb-2 text-center">设置密码</h1>
        <p className="text-sm text-gray-500 mb-6 text-center">请输入密码完成账号激活</p>
        {error && <p className="text-red-500 text-sm mb-4">{error}</p>}
        <input
          type="password"
          placeholder="密码（至少6位）"
          value={password}
          onChange={(e) => setPw(e.target.value)}
          className="w-full border border-gray-300 rounded px-3 py-2 mb-4 text-sm"
          required
        />
        <input
          type="password"
          placeholder="确认密码"
          value={confirm}
          onChange={(e) => setConfirm(e.target.value)}
          className="w-full border border-gray-300 rounded px-3 py-2 mb-4 text-sm"
          required
        />
        <button
          type="submit"
          disabled={loading}
          className="w-full bg-blue-600 text-white py-2 rounded text-sm hover:bg-blue-700 disabled:opacity-50"
        >
          {loading ? "设置中..." : "激活账号"}
        </button>
      </form>
    </div>
  );
}
```

- [ ] **Step 2: Build check**

Run: `cd frontend && npx next build 2>&1 | tail -20`
Expected: Build succeeds

- [ ] **Step 3: Commit**

```bash
git add frontend/app/invite/page.tsx
git commit -m "feat: add invite page for password setup"
```

---

### Task 7: Frontend admin users page

**Files:**
- Create: `frontend/app/admin/users/page.tsx`

- [ ] **Step 1: Create admin users page**

```tsx
"use client";
import { useEffect, useState } from "react";
import { User, adminListUsers, adminCreateUser, adminUpdateUser } from "@/lib/auth-api";
import { useAuth } from "@/lib/context/AuthContext";

export default function AdminUsersPage() {
  const { user } = useAuth();
  const [users, setUsers] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const [showCreate, setShowCreate] = useState(false);
  const [newUsername, setNewUsername] = useState("");
  const [newDisplayName, setNewDisplayName] = useState("");
  const [newRole, setNewRole] = useState("user");
  const [inviteLink, setInviteLink] = useState("");
  const [error, setError] = useState("");

  const fetchUsers = async () => {
    try {
      setLoading(true);
      const data = await adminListUsers();
      setUsers(data);
    } catch {
      setError("无法加载用户列表");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (user?.role === "admin") fetchUsers();
    else setLoading(false);
  }, [user]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      const result = await adminCreateUser({ username: newUsername, display_name: newDisplayName, role: newRole });
      setInviteLink(result.invite_link);
      setNewUsername("");
      setNewDisplayName("");
      setNewRole("user");
      await fetchUsers();
    } catch (err: any) {
      setError(err.message || "创建失败");
    }
  };

  const handleToggleActive = async (u: User) => {
    try {
      await adminUpdateUser(u.id, { is_active: !u.is_active });
      await fetchUsers();
    } catch {
      setError("更新失败");
    }
  };

  if (user?.role !== "admin") {
    return <p className="text-gray-500 text-center mt-10">仅管理员可访问</p>;
  }

  if (loading) return <p className="text-gray-400 text-center mt-10">加载中...</p>;

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-xl font-bold">用户管理</h1>
        <button
          onClick={() => setShowCreate(!showCreate)}
          className="bg-blue-600 text-white px-4 py-2 rounded text-sm hover:bg-blue-700"
        >
          创建用户
        </button>
      </div>

      {error && <p className="text-red-500 text-sm mb-4">{error}</p>}

      {showCreate && (
        <form onSubmit={handleCreate} className="bg-white p-4 rounded-lg shadow mb-6">
          <h2 className="font-semibold mb-3">创建新用户</h2>
          <div className="grid grid-cols-3 gap-3 mb-3">
            <input
              type="text"
              placeholder="用户名"
              value={newUsername}
              onChange={(e) => setNewUsername(e.target.value)}
              className="border border-gray-300 rounded px-3 py-2 text-sm"
              required
            />
            <input
              type="text"
              placeholder="显示名称（可选）"
              value={newDisplayName}
              onChange={(e) => setNewDisplayName(e.target.value)}
              className="border border-gray-300 rounded px-3 py-2 text-sm"
            />
            <select
              value={newRole}
              onChange={(e) => setNewRole(e.target.value)}
              className="border border-gray-300 rounded px-3 py-2 text-sm"
            >
              <option value="user">用户</option>
              <option value="admin">管理员</option>
            </select>
          </div>
          <button type="submit" className="bg-green-600 text-white px-4 py-2 rounded text-sm hover:bg-green-700">
            创建
          </button>
          {inviteLink && (
            <div className="mt-3 p-2 bg-green-50 border border-green-200 rounded text-sm">
              <p className="font-medium mb-1">邀请链接：</p>
              <code className="text-xs break-all">{inviteLink}</code>
              <button
                onClick={() => { navigator.clipboard.writeText(inviteLink); }}
                className="ml-2 text-blue-600 hover:text-blue-800"
              >
                复制
              </button>
            </div>
          )}
        </form>
      )}

      <div className="bg-white rounded-lg shadow overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-gray-50">
            <tr>
              <th className="text-left px-4 py-2">用户名</th>
              <th className="text-left px-4 py-2">显示名称</th>
              <th className="text-left px-4 py-2">角色</th>
              <th className="text-left px-4 py-2">状态</th>
              <th className="text-left px-4 py-2">创建时间</th>
              <th className="text-left px-4 py-2">操作</th>
            </tr>
          </thead>
          <tbody>
            {users.map((u) => (
              <tr key={u.id} className="border-t border-gray-100">
                <td className="px-4 py-2">{u.username}</td>
                <td className="px-4 py-2">{u.display_name}</td>
                <td className="px-4 py-2">
                  <span className={`text-xs px-2 py-0.5 rounded ${u.role === "admin" ? "bg-purple-100 text-purple-700" : "bg-gray-100 text-gray-700"}`}>
                    {u.role === "admin" ? "管理员" : "用户"}
                  </span>
                </td>
                <td className="px-4 py-2">
                  <span className={`text-xs px-2 py-0.5 rounded ${u.is_active ? "bg-green-100 text-green-700" : "bg-red-100 text-red-700"}`}>
                    {u.is_active ? "激活" : "未激活"}
                  </span>
                </td>
                <td className="px-4 py-2 text-gray-500">{u.created_at?.slice(0, 10)}</td>
                <td className="px-4 py-2">
                  <button
                    onClick={() => handleToggleActive(u)}
                    className="text-sm text-blue-600 hover:text-blue-800"
                  >
                    {u.is_active ? "停用" : "启用"}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
```

- [ ] **Step 2: Build check**

Run: `cd frontend && npx next build 2>&1 | tail -20`
Expected: Build succeeds

- [ ] **Step 3: Commit**

```bash
git add frontend/app/admin/users/page.tsx
git commit -m "feat: add admin users management page"
```

---

### Task 8: Update CLAUDE.md and verify full stack

**Files:**
- Modify: `platform/CLAUDE.md`

- [ ] **Step 1: Update CLAUDE.md with auth system info**

Add a section under the auth module entry:
```
| `auth/password.py` | Login, set-password, admin user CRUD — JWT cookie auth |
| `auth/utils.py` | bcrypt password hashing, JWT create/decode, invite tokens |
| `auth/deps.py` | require_auth/optional_auth/require_admin dependencies |
```

Also add the User and InviteToken models info to the db/models entry.

- [ ] **Step 2: Rebuild and verify**

```bash
docker compose up -d --build backend
sleep 3
curl -s http://localhost:8000/health | jq .
# Expected: {"status":"ok","database":"connected"}
```

- [ ] **Step 3: Verify dev-mode auth bypass still works**

```bash
curl -s -X POST http://localhost:8000/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"admin123"}' | jq .
# Expected: 200 with user object and token
```

- [ ] **Step 4: Commit**

```bash
git add platform/CLAUDE.md
git commit -m "docs: update CLAUDE.md with auth system info"
```
