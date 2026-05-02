# Knowledge Agent Platform — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Complete enterprise AI Knowledge Agent platform with RAG chat, document processing, drawing recognition, BOM management, and multi-method authentication.

**Architecture:** FastAPI + LangGraph agent (DeepSeek) + pgvector for RAG, Celery workers for async processing, PyMuPDF for CAD-PDF parsing, Next.js frontend with SSR. Two-phase auth: built-in password (Phase 1) then WeCom scan (Phase 2).

**Tech Stack:** FastAPI 0.136 + Python 3.12, LangGraph 1.1 + LangChain, pgvector/pg16, Redis 7, Celery 5.5, Next.js 14 + React 18, PyMuPDF, openpyxl, bcrypt + PyJWT, Docker Compose

---

## File Map

### Completed Backend Modules

| File | Purpose |
|------|---------|
| `backend/app/main.py` | FastAPI app entry, CORS, router registration, startup events |
| `backend/app/config.py` | Pydantic Settings from `.env` |
| `backend/app/log.py` | Structured logging setup |
| `backend/app/celery_app.py` | Celery app with Redis broker |
| `backend/app/tasks.py` | Celery tasks: process_document, parse_drawing_task, parse_excel_bom_task |
| `backend/app/api/chat.py` | SSE streaming chat endpoint |
| `backend/app/api/documents.py` | Document upload, list, delete, reprocess |
| `backend/app/api/drawings.py` | Drawing CRUD, BOM tree, Excel import, scan |
| `backend/app/auth/password.py` | Password login, set-password, admin user CRUD |
| `backend/app/auth/router.py` | OIDC SSO login/logout/me |
| `backend/app/auth/deps.py` | require_auth/optional_auth/require_admin |
| `backend/app/auth/utils.py` | bcrypt hashing, JWT, invite tokens |
| `backend/app/agent/graph.py` | LangGraph StateGraph with agent↔tools loop |
| `backend/app/agent/nodes.py` | call_model (DeepSeek), execute_tools, should_continue |
| `backend/app/agent/state.py` | AgentState TypedDict |
| `backend/app/agent/tools.py` | knowledge_retrieve, web_search, calculator |
| `backend/app/db/models.py` | Document, Chunk, Conversation, Message, User, InviteToken |
| `backend/app/db/drawing_models.py` | Drawing, BOMItem |
| `backend/app/db/vector_store.py` | pgvector ChunkVector, similarity_search |
| `backend/app/db/session.py` | get_db() dependency |
| `backend/app/pipeline/document.py` | Extract → chunk dispatchers by extension |
| `backend/app/rag/chunker.py` | Markdown heading split + recursive split |
| `backend/app/rag/embedding.py` | jina-embeddings-v2-base-zh via fastembed |
| `backend/app/rag/retriever.py` | VectorRetriever |
| `backend/app/drawing/parser.py` | PDF title block + BOM extraction |
| `backend/app/drawing/excel_parser.py` | Excel BOM parser |
| `backend/app/drawing/matcher.py` | 3-stage part number matching |
| `backend/app/wecom/client.py` | WeCom API client with token management |
| `backend/app/wecom/notifier.py` | Regulation document notification |

### Completed Frontend Modules

| File | Purpose |
|------|---------|
| `frontend/app/chat/page.tsx` | SSE streaming chat with event-type tracking |
| `frontend/app/admin/page.tsx` | Document upload and status management |
| `frontend/app/drawings/page.tsx` | Drawing list, PDF upload, BOM tree view |
| `frontend/app/login/page.tsx` | Username + password login form |
| `frontend/app/invite/page.tsx` | Set password form for invite |
| `frontend/app/admin/users/page.tsx` | Admin user list, create, toggle |
| `frontend/components/Navbar.tsx` | Auth-aware navigation bar |
| `frontend/components/ChatMessage.tsx` | Message bubble with Markdown + citations |
| `frontend/components/ChatInput.tsx` | Auto-resize textarea |
| `frontend/components/DocumentList.tsx` | Document list with upload/delete/reprocess |
| `frontend/components/MarkdownContent.tsx` | Markdown renderer |
| `frontend/lib/api.ts` | Document + chat API client |
| `frontend/lib/auth-api.ts` | Auth API client |
| `frontend/lib/drawing-api.ts` | Drawing + BOM API client |
| `frontend/lib/fetch-utils.ts` | fetchWithTimeout + extractError |
| `frontend/lib/context/AuthContext.tsx` | Auth state provider |

### Completed Infrastructure

| File | Purpose |
|------|---------|
| `docker-compose.yml` | 5-service stack (postgres, redis, backend, worker, frontend) |
| `backend/Dockerfile` | Python 3.12-slim with gunicorn |
| `frontend/Dockerfile` | Node 20 multi-stage build |
| `backend/.dockerignore` | Exclude .env, tests, pycache |
| `deploy.sh` | One-command deployment with health polling |
| `package.sh` | Deployment archive generator |

---

## Phase 1: Built-in Password Auth (COMPLETE)

### Task 1: User + InviteToken models

**Files:**
- Modify: `backend/app/db/models.py`

**Status:** ✅ Complete. `User` model with username, password_hash, display_name, role, is_active, wecom_userid. `InviteToken` model with created_by, used_by, token, expires_at. Admin bootstrap on first startup (`admin`/`admin123`).

### Task 2: Auth utilities

**Files:**
- Create: `backend/app/auth/utils.py`

**Status:** ✅ Complete. `hash_password()`/`verify_password()` (bcrypt), `create_jwt()`/`decode_jwt()` (HS256, 24h), `generate_invite_token()` (48-byte URL-safe), `serialize_user()`.

### Task 3: Auth routes

**Files:**
- Create: `backend/app/auth/password.py`
- Modify: `backend/app/auth/deps.py`, `backend/app/main.py`

**Status:** ✅ Complete. Login, set-password, admin user CRUD, reset-invite. `require_auth`/`optional_auth`/`require_admin` dependencies with dev mode bypass.

### Task 4: Frontend auth API + context + Navbar

**Files:**
- Create: `frontend/lib/auth-api.ts`, `frontend/lib/context/AuthContext.tsx`, `frontend/components/Navbar.tsx`
- Modify: `frontend/app/layout.tsx`, `frontend/lib/api.ts`

**Status:** ✅ Complete. Auth API client, React context with user/loading/logout/refresh, Navbar with role display. Layout wraps with AuthProvider. All API calls use `credentials: "include"`.

### Task 5: Login page

**Files:**
- Create: `frontend/app/login/page.tsx`

**Status:** ✅ Complete. Username/password form, error display, redirect to `/chat` on success.

### Task 6: Invite page

**Files:**
- Create: `frontend/app/invite/page.tsx`

**Status:** ✅ Complete. Password set form with token from URL params, validation, confirmation, redirect to `/chat`.

### Task 7: Admin users page

**Files:**
- Create: `frontend/app/admin/users/page.tsx`

**Status:** ✅ Complete. User list table, create user form with invite link, toggle active/inactive, role badges.

### Task 8: Documentation

**Files:**
- Modify: `platform/CLAUDE.md`

**Status:** ✅ Complete. Auth system info added to CLAUDE.md.

---

## Phase 2: Enterprise WeChat Scan Login (PENDING)

**Requires:** Registered domain + HTTPS (WeCom API requirement)

**Files:**
- Create: `backend/app/auth/wecom.py` — WeCom OAuth callback, QR code login
- Create: `backend/app/auth/wecom_deps.py` — WeCom-specific auth dependencies
- Modify: `backend/app/auth/utils.py` — Add WeCom JWT payload helpers
- Modify: `backend/app/db/models.py` — WeCom binding methods if needed
- Modify: `backend/app/main.py` — Register WeCom auth router
- Modify: `backend/app/config.py` — WeCom OAuth config fields
- Modify: `frontend/app/login/page.tsx` — Add "企业微信登录" button
- Create: `frontend/lib/wecom-auth.ts` — WeCom auth API client

### Task P2-1: WeCom OAuth config

Add WeCom OAuth settings to `config.py`:
```python
wecom_oauth_enabled: bool = False
wecom_oauth_callback_url: str = ""
```

### Task P2-2: WeCom auth router

Create `backend/app/auth/wecom.py`:
```python
@router.get("/wecom/login")
async def wecom_login():
    """Redirect to WeCom QR code scan page."""
    # Build WeCom OAuth URL with redirect_uri
    # Return QR code URL

@router.get("/wecom/callback")
async def wecom_callback(code: str, state: str, db: Session = Depends(get_db)):
    """WeCom OAuth callback — exchange code for UserId, create JWT."""
    # Call WeCom API to get UserId
    # Find or create User by wecom_userid
    # Create JWT, set cookie, redirect to frontend

@router.post("/wecom/bind")
async def wecom_bind(wecom_code: str, user: dict = Depends(require_auth), db: Session = Depends(get_db)):
    """Bind WeCom account to existing user."""
    # Exchange code for UserId
    # Update user.wecom_userid
```

### Task P2-3: Frontend WeCom login button

Add to `frontend/app/login/page.tsx`:
```tsx
{wecomEnabled && (
  <div className="mt-4 border-t pt-4">
    <a href={`${API_BASE}/api/auth/wecom/login`}
       className="block w-full text-center bg-green-600 text-white py-2 rounded text-sm hover:bg-green-700">
      企业微信登录
    </a>
  </div>
)}
```

---

## Optimization: Large PDF OOM Fix (PENDING)

**Problem:** Documents with >3000 chunks exhaust fastembed/ONNX memory.

**Approach:** Process PDFs in page-range batches inside the subprocess, adding GC between batches.

### Task O-1: Batch PDF processing

Modify `backend/pipeline/document.py`: Add page-range processing for PDFs:

```python
import gc

def process_document(doc_id, file_path, filename):
    # ... existing code ...
    
    # For PDFs > 50 pages, process in batches
    if source_type == "pdf" and page_count > 50:
        for batch_start in range(0, page_count, 50):
            batch_end = min(batch_start + 50, page_count)
            text = extract_pdf_range(file_path, batch_start, batch_end)
            chunks = chunk_document(text, filename, "text")
            # embed and store
            gc.collect()
    else:
        # existing single-pass flow
        pass
```

---

## Tests

### Current Test Coverage (35 tests, all passing)

| File | Tests | Coverage |
|------|-------|----------|
| `tests/test_drawing/test_excel_parser.py` | 4 | Excel BOM parsing: basic, different headers, empty, auto-detect |
| `tests/test_drawing/test_matcher.py` | 8 | Part number matching: exact, prefix, normalized, no-match, empty, BOM matching |
| `tests/test_drawing/test_models.py` | 3 | Drawing/BOMItem CRUD, child linking |
| `tests/test_drawing/test_parser.py` | 6 | Title block detection, BOM header, row parsing |
| `tests/test_wecom/test_client.py` | 6 | Token caching, expiry, refresh, message send, retry |
| `tests/test_wecom/test_notifier.py` | 6 | Keyword matching, notification dispatch |

### Test Gaps (future)

| Area | What's missing |
|------|---------------|
| Auth | No tests for login, set-password, admin user CRUD |
| Chat | No tests for chat endpoint, SSE streaming |
| Documents | No tests for document upload, list, delete |
| Agent | No tests for agent graph, tool execution |
| RAG | No tests for chunking, embedding, retrieval |
| Docker | No CI/CD pipeline |

---

## Deployment

### Docker Compose

```bash
# Build and start all services
docker compose up -d --build

# Rebuild single service
docker compose up -d --build backend

# Logs
docker compose logs backend --tail 50 -f

# Health check
curl http://localhost:8000/health
```

### One-Click Deploy

```bash
bash deploy.sh
```

### Environment Variables (`.env`)

```
DEEPSEEK_API_KEY=sk-xxx
SEARCH_API_KEY=xxx                          # Azure Bing Search (optional)
JWT_SECRET_KEY=change-me-in-production       # JWT signing key
ADMIN_USERNAME=admin                         # Optional, default "admin"
ADMIN_PASSWORD=admin123                      # Optional, default "admin123"
WECOM_CORP_ID=xxx                            # WeCom (optional)
WECOM_AGENT_ID=1                             # WeCom
WECOM_CORP_SECRET=xxx                        # WeCom
WECOM_NOTIFY_ENABLED=true                    # WeCom
PLATFORM_URL=http://localhost:3000           # Public URL
OIDC_ISSUER=                                 # SSO (optional)
OIDC_CLIENT_ID=                              # SSO
OIDC_CLIENT_SECRET=                          # SSO
```

---

## Git History

| Phase | Commits | Description |
|-------|---------|-------------|
| Scaffold | ede0fe2, c25446b, 906ced1, 7e41e96 | Project scaffold, requirements, gitignore |
| RAG + Chat | (earlier) | Agent graph, document pipeline, vector store |
| Drawings | (earlier) | PDF parser, BOM, matcher, Celery tasks |
| WeCom | (earlier) | Client, notifier |
| Optimizations | (recent) | Web search, chat history limit, Docker healthchecks, error handling |
| Auth Phase 1 | 6fc480c, 0caff90, 3257564, 2d90c53, 1872f31, 27bba94, 555da65 | Full password auth system |
