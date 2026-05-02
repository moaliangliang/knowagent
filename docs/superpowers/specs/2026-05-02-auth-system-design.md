# Auth System Design

> **Phase 1:** Built-in username/password auth with admin invite flow
> **Phase 2:** Enterprise WeChat (企业微信) scan login (requires domain + HTTPS)

## Architecture

```
User → Login Page → POST /api/auth/login → JWT cookie → Frontend (Navbar shows user/role)

Admin → Admin Users Page → POST /api/admin/users → Invite link → User sets password
```

**Approach:** Unified `User` model handles all auth methods. WeCom binding is a field (`wecom_userid`) on the same model. Two-phase delivery: password auth first, WeCom scan second.

## User Model

```python
class User(Base):
    __tablename__ = "users"
    id = Column(UUID, primary_key=True, default=uuid.uuid4)
    username = Column(String(100), unique, nullable=False)
    password_hash = Column(String(255), nullable=False)
    display_name = Column(String(100), default="")
    role = Column(String(20), default="user")        # "admin" | "user"
    is_active = Column(Boolean, default=True)
    wecom_userid = Column(String(100), nullable=True) # Phase 2
    created_at = Column(DateTime, default=datetime.now(timezone.utc))

class InviteToken(Base):
    __tablename__ = "invite_tokens"
    id = Column(UUID, primary_key=True, default=uuid.uuid4)
    created_by = Column(UUID, nullable=False)
    used_by = Column(UUID, nullable=True)
    token = Column(String(64), unique, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime, nullable=True)
```

## API Endpoints

### Auth (public)
| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/auth/login` | Username + password → JWT cookie |
| POST | `/api/auth/set-password` | Accept invite: token + password → auto login |
| GET | `/api/auth/me` | Current user info (extend existing to include role) |
| POST | `/api/auth/logout` | Clear cookie (existing) |

### Admin (require_auth + role=admin)
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/admin/users` | List users |
| POST | `/api/admin/users` | Create user → returns invite link |
| PATCH | `/api/admin/users/{id}` | Update role / toggle active |

## Frontend Pages

- `/login` — Username + password form
- `/invite?token=xxx` — Set password form
- `/admin/users` — Admin: user list, create, edit role/status
- `Navbar` — Top nav with user name/role display, login/logout

Auth state managed via React Context (AuthContext) that checks `/api/auth/me` on mount.

## File Changes

### Backend (new)
- `app/auth/password.py` — All new routes: login, set-password, admin user management
- `app/auth/utils.py` — Password hashing (bcrypt), invite token generation

### Backend (modify)
- `app/db/models.py` — Add User, InviteToken models; update init_db() to create admin on first run
- `app/auth/deps.py` — Update dev bypass to check for User table existence
- `app/main.py` — Register new routers
- `requirements.txt` — Add `bcrypt`

### Frontend (new)
- `app/login/page.tsx`
- `app/invite/page.tsx`
- `app/admin/users/page.tsx`
- `components/Navbar.tsx`
- `lib/auth-api.ts`
- `lib/context/AuthContext.tsx`

## Admin Bootstrap

**First admin creation:** On startup, if `User` table has no records, auto-create a default admin:

```python
# In init_db() or startup event
if session.query(User).count() == 0:
    admin = User(username="admin", password_hash=hash_password("admin123"), role="admin")
    session.add(admin)
```

Credentials from env vars (`ADMIN_USERNAME`, `ADMIN_PASSWORD`) optional override. Default: `admin / admin123`.

When domain is ready:
- New `app/auth/wecom.py` — WeCom OAuth callback, QR code login
- User binds WeCom account (`wecom_userid`) to existing account
- Or: WeCom scan directly logs in if account already bound
- Frontend: add "企业微信登录" button to login page
