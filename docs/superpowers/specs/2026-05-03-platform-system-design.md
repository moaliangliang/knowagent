# Knowledge Agent Platform — System Design

> Enterprise AI Knowledge Agent: RAG system with document ingestion, chat Q&A, engineering drawing recognition, and team auth.

## Architecture Overview

```
User → Next.js UI (SSR, Tailwind, TypeScript)
         │
         ├─ /chat       (SSE stream) ─→ FastAPI + LangGraph Agent
         │                                ├─ call_model (DeepSeek via OpenAI SDK)
         │                                └─ execute_tools (knowledge_retrieve, web_search, calculator)
         │                                     └─ VectorRetriever → pgvector
         ├─ /admin      (documents)    ─→ Upload → Subprocess → Extract → Chunk → Embed → Store
         ├─ /admin/groups              ─→ Group CRUD + membership management
         ├─ /admin/organizations       ─→ Organization management
         ├─ /drawings   (PDF/BOM)      ─→ Celery worker → Parse title block + BOM → Match drawings
         │                              └── Windchill sync → XML config → REST API → Auto import
         ├─ /login      (password)     ─→ JWT cookie → AuthContext → Navbar
         └─ /invite     (token)        ─→ Set password → Activate account

Services: postgres:16 (pgvector) + redis:7 + backend (FastAPI, gunicorn) + worker (Celery) + frontend (Next.js) + Windchill (external)
Auth:     OIDC SSO (Phase 0) + Built-in password login (Phase 1) + WeCom scan (Phase 2, pending)
PLM:      Windchill REST API sync (XML configured)
```

## Tech Stack

| Layer | Technology | Version |
|-------|-----------|---------|
| Backend framework | FastAPI + Python 3.12 | 0.136.1 |
| ASGI server | Gunicorn + uvicorn worker | 4 workers |
| ORM | SQLAlchemy 2.0 | 2.0.49 |
| Database | PostgreSQL 16 + pgvector | — |
| Cache / broker | Redis 7 | — |
| Agent framework | LangGraph | 1.1.10 |
| LLM provider | DeepSeek Chat (via OpenAI SDK) | — |
| Embedding | fastembed (bge-small-en-v1.5) | 384d |
| Task queue | Celery 5.5 | Redis broker |
| Frontend | Next.js 14 + React 18 + Tailwind 3 | — |
| Auth | bcrypt + PyJWT + Authlib | — |
| Drawing parser | PyMuPDF (fitz) | — |
| BOM parser | openpyxl | — |
| Container | Docker Compose | 5 services |

---

## Backend Modules

### `api/` — HTTP API Routes

#### `chat.py` — SSE Streaming Chat
`POST /api/chat`

```
Request:  { message: str, conversation_id?: str }
Response: SSE stream with events: thinking → token → done | error
```

- Requires `require_auth` (JWT)
- On first message: creates `Conversation` with title from first 50 chars
- Loads last 50 messages as LangChain history (`HumanMessage`/`AIMessage`)
- Calls `agent_graph.ainvoke()` via LangGraph
- Saves assistant response to DB
- Error event on any exception (caught in generator)

#### `documents.py` — Document Management

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| POST | `/api/documents/upload` | require_auth | Upload file (max 15MB), creates Document, spawns subprocess |
| GET | `/api/documents` | require_auth | List documents (skip/limit pagination) |
| DELETE | `/api/documents/{id}` | require_auth | Delete document + vectors + file |
| POST | `/api/documents/{id}/reprocess` | require_auth | Clear vectors, reprocess via Celery |

Upload flow:
1. Save file to `uploads/` with UUID filename
2. Create `Document` record (status: `pending`)
3. Spawn `subprocess.Popen([python, -m, scripts.process_document, doc_id, path, filename])`
4. Return document ID immediately (async)

#### `drawings.py` — Drawing & BOM Management

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| POST | `/api/drawings/upload` | optional_auth | Upload PDF, dispatch `parse_drawing_task` |
| POST | `/api/drawings/bom/upload` | optional_auth | Upload Excel BOM, match to drawings |
| GET | `/api/drawings` | optional_auth | List drawings (skip/limit) |
| GET | `/api/drawings/{id}` | optional_auth | Get single drawing |
| GET | `/api/drawings/{id}/bom` | optional_auth | Flat BOM item list |
| GET | `/api/drawings/{id}/bom/tree` | optional_auth | Recursive BOM tree (max depth 10, async) |
| POST | `/api/drawings/scan` | optional_auth | Scan uploads dir for unregistered PDFs |
| DELETE | `/api/drawings/{id}` | optional_auth | Delete drawing + BOM items |

BOM tree uses `asyncio.to_thread()` for synchronous DB recursion to avoid blocking.

Additional drawing endpoints:
| Method | Path | Auth | Description |
|--------|------|------|-------------|
| POST | `/api/drawings/folders` | optional_auth | Create drawing folder |
| GET | `/api/drawings/folders` | optional_auth | List drawing folders |
| POST | `/api/drawings/bom/upload` | optional_auth | Upload Excel BOM file |
| POST | `/api/drawings/scan` | optional_auth | Scan uploads dir for unregistered PDFs |

#### `groups.py` — User Group Management (admin only)

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/api/groups` | admin | List all groups |
| POST | `/api/groups` | admin | Create group |
| PUT | `/api/groups/{id}` | admin | Update group |
| DELETE | `/api/groups/{id}` | admin | Delete group |
| GET | `/api/groups/{id}/members` | admin | List group members |
| POST | `/api/groups/{id}/members` | admin | Add members to group |
| DELETE | `/api/groups/{id}/members/{user_id}` | admin | Remove member from group |

Groups control document-level permissions: documents with `permission=group` are only visible to members of the selected groups.

#### `organizations.py` — Organization Management (admin only)

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| POST | `/api/organizations` | admin | Create organization |
| GET | `/api/organizations` | admin | List organizations |
| GET | `/api/organizations/{id}` | admin | Get organization details |
| PUT | `/api/organizations/{id}` | admin | Update organization |
| DELETE | `/api/organizations/{id}` | admin | Delete organization |
| POST | `/api/organizations/{id}/members` | admin | Add members |

#### `windchill_sync.py` — Windchill PLM Integration (admin only)

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| POST | `/api/windchill/sync` | admin | Trigger full sync from Windchill |
| GET | `/api/windchill/config` | admin | View current Windchill config (password masked) |
| GET | `/api/windchill/status` | admin | Test Windchill server connection |

Windchill sync flow:
1. Load `windchill_config.xml` (or env override `WINDCHILL_CONFIG_PATH`)
2. Connect to Windchill REST API (`/servlet/rest/caddocuments`)
3. Query CAD documents from configured folders
4. Apply field mapping (XML config: `<field wc="number" platform="drawing_number"/>`)
5. Create/update `Drawing` records (dedup by `wc_id` / `drawing_number`)
6. Optionally fetch BOM via `/servlet/rest/parts/{id}/partBOM`
7. Create `BOMItem` records and link to existing drawings

---

### `auth/` — Authentication System

#### Three-layer auth dependencies (`deps.py`)

| Dependency | Returns on failure | Purpose |
|-----------|-------------------|---------|
| `require_auth` | 401 Unauthorized | Protected endpoints |
| `optional_auth` | `None` | Public endpoints with user-aware features |
| `require_admin` | 403 Forbidden | Admin-only endpoints |

Dev mode: when no OIDC env vars, `_is_dev_mode()` returns True, auto-returns dummy admin user.

#### OIDC SSO (`router.py`)

- `init_auth(app)` — registers `SessionMiddleware`, configures OAuth client from env vars
- `GET /api/auth/login` — redirect to OIDC provider
- `GET /api/auth/callback` — OIDC callback, create JWT, set `session` cookie, redirect to frontend
- `GET /api/auth/me` — return JWT payload from cookie or `Authorization: Bearer` header
- `POST /api/auth/logout` — clear `session` cookie

#### Password Auth (`password.py`)

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| POST | `/api/auth/login` | public | Username + password → JWT cookie |
| POST | `/api/auth/set-password` | public | Invite token + password → activate user |
| GET | `/api/auth/admin/users` | admin | List all users |
| POST | `/api/auth/admin/users` | admin | Create user + generate invite link |
| PATCH | `/api/auth/admin/users/{id}` | admin | Update role / display_name / is_active |
| POST | `/api/auth/admin/users/{id}/reset-invite` | admin | Generate new invite link |

#### Utilities (`utils.py`)

| Function | Purpose |
|----------|---------|
| `hash_password(pw)` | bcrypt hash |
| `verify_password(pw, hash)` | bcrypt verify |
| `create_jwt(user_id, role, display_name)` | HS256 JWT, 24h expiry |
| `decode_jwt(token)` | JWT decode (returns None on failure) |
| `generate_invite_token()` | 48-byte URL-safe token |
| `serialize_user(user)` | ORM → dict |

---

### `agent/` — LangGraph Agent

#### State Graph

```
AgentState(TypedDict):
  messages: Annotated[list, add_messages]
  context: list[dict]
  sources: list[dict]

Graph:
  agent ──(continue)──→ tools ──→ agent (loop)
    │
    └──(end)──→ END
```

#### Nodes

**`call_model(state)`** — Core LLM call:
1. System prompt: enterprise knowledge assistant, instructed to use `knowledge_retrieve` and `web_search`
2. Convert LangChain messages → OpenAI format
3. Call DeepSeek via OpenAI SDK with tool definitions and `tool_choice="auto"`
4. Convert tool calls back to LangChain `AIMessage`

**`execute_tools(state)`** — Tool executor:
1. Extract tool_calls from last message
2. Lookup in `TOOL_MAP` and call with `fn(**fn_args)`
3. Each call wrapped in try-catch
4. Return `ToolMessage` objects

#### Tools (`tools.py`)

| Tool | Source | Configuration |
|------|--------|---------------|
| `knowledge_retrieve(query)` | `VectorRetriever` → pgvector | Built-in, 384d cosine similarity |
| `web_search(query, max_results)` | Azure Bing Search API v7 | Requires `SEARCH_API_KEY` |
| `calculator(expression)` | Python `eval` (sandboxed) | Built-in |

---

### `db/` — Data Layer

#### Models (`models.py`) — Single shared `SessionLocal`

| Table | Key Fields | Purpose |
|-------|-----------|---------|
| `documents` | id, filename, source_type, status, timestamps | Uploaded docs |
| `chunks` | id, document_id, content, metadata | Text chunks for RAG |
| `conversations` | id, title, timestamps | Chat sessions |
| `messages` | id, conversation_id, role, content, sources | Chat messages |
| `users` | id, username, password_hash, display_name, role, is_active, wecom_userid | Auth users |
| `invite_tokens` | id, created_by, used_by, token, expires_at, used_at | Invite flow |

#### Drawing Models (`drawing_models.py`) — Separate engine + `SessionLocal`

| Table | Key Fields | Purpose |
|-------|-----------|---------|
| `drawings` | id, filename, drawing_number, drawing_name, file_path, has_bom, page_count, status, source, version_info, description, wc_id | CAD drawings (source: windchill/local) |
| `bom_items` | id, drawing_id, child_drawing_id, item_no, part_number, part_name, quantity, material, remark, level | BOM entries |

**New fields on `drawings` (Windchill integration):**
- `source` — `""` (local upload) or `"windchill"` (synced from PLM)
- `version_info` — Windchill version string
- `description` — Drawing description
- `wc_id` — Windchill internal ID for deduplication

#### Group & Organization models (`models.py`)

| Table | Key Fields | Purpose |
|-------|-----------|---------|
| `user_group` | id, name, description | User groups for document permission |
| `user_group_member` | id, group_id, user_id | Group membership (many-to-many) |
| `organizations` | id, name, description | Multi-organization support |


#### Vector Store (`vector_store.py`) — Separate engine

| Table | Key Fields | Purpose |
|-------|-----------|---------|
| `chunk_vectors` | id, chunk_id, document_id, content, metadata, embedding(768d) | pgvector embeddings |

Index: `ivfflat` on `vector_cosine_ops` with 100 lists.

#### Session (`session.py`)

```python
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
```

#### Startup Initialization

```python
def startup():
    init_db()           # Create all tables + bootstrap admin
    init_vector_store() # Enable extension + create table + index
    init_drawing_db()   # Create drawing tables
    migrate_drawing_db() # Add Windchill columns (source, version_info, description, wc_id)
```

---

### `pipeline/document.py` — Document Processing Pipeline

Extractors by extension:
| Extension | Extractor | Library |
|-----------|-----------|---------|
| `.pdf` | `extract_text_from_pdf()` | PyMuPDF |
| `.docx` | `extract_text_from_docx()` | python-docx |
| `.md` | `extract_text_from_markdown()` | markdown → BeautifulSoup |
| `.html` | `extract_text_from_html()` | BeautifulSoup |
| `.txt` | raw text | Built-in |

Processing flow:
1. Set status = `processing`
2. Select extractor by extension
3. Extract text → chunk (`chunk_document`)
4. Batch embed (20 per batch via fastembed)
5. Store chunks + vectors
6. Set status = `ready` or `failed`

---

### `rag/` — Retrieval-Augmented Generation

#### Chunker (`chunker.py`)

| Strategy | Method | Fallback |
|----------|--------|---------|
| Markdown headings | `chunk_by_markdown_headers()` | Per-heading > 1500 → recursive split |
| Plain text | `chunk_by_recursive_split(1000, 200)` | Newline → period → character |

CRITICAL: recursive split must check `end == len(text)` to prevent infinite loop.

#### Embedding (`embedding.py`)
- Model: `jinaai/jina-embeddings-v2-base-zh` (768d)
- Batch: 20 passages per call
- Lazy-loaded singleton
- Preloaded at startup

#### Retriever (`retriever.py`)
- `VectorRetriever(Retriever)` — embed query → `similarity_search()` → return top-k
- `rewrite_query()` — pass-through (placeholder for multi-turn query rewriting)

---

### `drawing/` — Engineering Drawing Recognition

#### PDF Parser (`parser.py`)
- Target: CAD-exported vector PDFs (pages 1-2 only)
- Strategy: coordinate-based keyword detection
- Title block: bottom-right quadrant (x>60%, y>70%)
  - Keywords: `图号`, `图样代号`, `图名`, `名称`
- BOM table: above title block
  - Headers: `序号`, `代号`, `名称`, `数量`, `材料`, `备注`
  - Column assignment via x-coordinate midpoint within header boundaries

#### Excel BOM Parser (`excel_parser.py`)
- Auto-detect header row by column aliases
- Column aliases mapped: `图号|代号|零件号` → `part_number`, `名称|零件名称` → `part_name`, etc.

#### Matcher (`matcher.py`)
3-stage priority matching:
| Priority | Method | Example |
|----------|--------|---------|
| 1 (exact) | `part_number == filename_no_ext` | `A123` == `A123.pdf` |
| 2 (prefix) | `filename.startswith(part_number)` | `A123` in `A123_rev2.pdf` |
| 3 (normalized) | Strip separators, compare | `A-123` == `A123` |

---

### `wecom/` — WeCom Notification

| Component | Purpose |
|-----------|---------|
| `TokenManager` | Caches access token, refreshes 600s before expiry |
| `WeComClient` | Sends textcard messages via WeCom API, auto-retry on token expiry |
| `notifier.py` | Keywords (`制度`, `规章`) → notify `@all` on new regulation docs |

---

### `windchill/` — Windchill PLM Integration

| Component | Purpose |
|-----------|---------|
| `windchill_config.xml` | XML configuration file (connection, sync, field mapping) |
| `config.py` | XML config parser using `xml.etree.ElementTree` |
| `client.py` | Windchill REST API client (httpx, Basic Auth, CAD doc + BOM queries) |
| `sync.py` | Sync orchestrator: Windchill → platform Drawing + BOMItem tables |

**XML Configuration (`windchill_config.xml`):**

```xml
<windchill-config>
  <connection>
    <url>http://windchill:8080/Windchill</url>
    <auth type="basic">
      <username>api_user</username>
      <password>****</password>
    </auth>
    <timeout>30</timeout>
    <verify-ssl>true</verify-ssl>
  </connection>
  <sync>
    <drawing-folders>
      <folder>/Default/Engineering/Drawings</folder>
    </drawing-folders>
    <bom-view>设计</bom-view>
    <sync-bom>true</sync-bom>
    <default-folder>windchill</default-folder>
  </sync>
  <mapping>
    <drawing>
      <field wc="number" platform="drawing_number"/>
      <field wc="name" platform="drawing_name"/>
      <field wc="version" platform="version_info"/>
    </drawing>
    <bom>
      <field wc="partNumber" platform="part_number"/>
      <field wc="quantity" platform="quantity"/>
    </bom>
  </mapping>
</windchill-config>
```

**Windchill Client API calls:**

| Call | Endpoint | Purpose |
|------|----------|---------|
| Query CAD docs | `GET /servlet/rest/caddocuments?folder=...` | List drawings in folder |
| Get CAD doc | `GET /servlet/rest/caddocuments/{id}` | Single drawing details |
| Get part BOM | `GET /servlet/rest/parts/{id}/partBOM` | BOM structure |
| Health check | `GET /servlet/rest/` | Connection test |

**Sync flow:**
1. `POST /api/windchill/sync` (admin)
2. Load XML config → create `WindchillClient`
3. For each configured folder: query CAD documents
4. Deduplicate by `wc_id`, map fields per config
5. Create new `Drawing` records or update existing
6. If `sync-bom=true` and CAD doc has associated Part: fetch BOM
7. Create `BOMItem` records, link to child drawings via `match_drawing_number()`
8. Return sync statistics (created/updated/skipped/errors)

---

## Frontend Modules

### Auth Integration

```
layout.tsx
  └─ AuthProvider (context)
       └─ Navbar (user info, role badge, nav links)
            └─ <main> (page content)
```

- `AuthProvider` calls `getMe()` on mount → sets `user` or `null`
- `Navbar` shows: loading / user info (name + role) + logout / login link
- Admin-only: "用户管理" nav link
- All fetch calls use `fetchWithTimeout` (30s) + `credentials: "include"`

### Pages

| Path | Component | Auth Required | Description |
|------|-----------|---------------|-------------|
| `/` | redirect → `/chat` | — | — |
| `/chat` | `chat/page.tsx` | require_auth | SSE stream chat |
| `/admin` | `admin/page.tsx` | require_auth | Document upload + list (with folders, permissions) |
| `/admin/users` | `admin/users/page.tsx` | admin only | User management |
| `/admin/groups` | `admin/groups/page.tsx` | admin only | Group CRUD + membership |
| `/admin/organizations` | `admin/organizations/page.tsx` | admin only | Organization management |
| `/drawings` | `drawings/page.tsx` | optional_auth | Drawing list + BOM tree + folder management |
| `/login` | `login/page.tsx` | public | Password login form |
| `/invite` | `invite/page.tsx` | public | Set password via invite |

### Components

| Component | Purpose |
|-----------|---------|
| `Navbar.tsx` | Top nav with auth-aware rendering |
| `ChatMessage.tsx` | Message bubble with Markdown + citations |
| `ChatInput.tsx` | Auto-resize textarea, Enter/Shift+Enter |
| `DocumentList.tsx` | Document list with upload/delete/reprocess + folders + group permission picker |
| `MarkdownContent.tsx` | Markdown renderer (react-markdown + remark-gfm) |

### API Clients

| Module | Base | Auth | Features |
|--------|------|------|----------|
| `lib/api.ts` | `/api` | cookie | Document CRUD, chat SSE |
| `lib/auth-api.ts` | `/api/auth` | cookie | Login, set-password, admin users |
| `lib/drawing-api.ts` | `/api/drawings` | cookie | Drawing CRUD, BOM, scan, folders |
| `lib/group-api.ts` | `/api/groups` | cookie | Group CRUD + membership (admin) |
| `lib/organization-api.ts` | `/api/organizations` | cookie | Organization management (admin) |
| `lib/fetch-utils.ts` | — | — | `fetchWithTimeout` (30s), `extractError` |

---

## Infrastructure

### Docker Services

```yaml
services:
  postgres: pgvector/pgvector:pg16   # DB + vector
  redis:    redis:7-alpine            # Cache + broker
  backend:  gunicorn + uvicorn × 4   # FastAPI server
  worker:   celery --concurrency=1    # Async task worker
  frontend: Next.js SSR               # Web UI
```

All services: `restart: unless-stopped`

### Health Checks

| Service | Command | Start Period |
|---------|---------|--------------|
| postgres | `pg_isready -U postgres` | — |
| redis | `redis-cli ping` | — |
| backend | `curl -f http://localhost:8000/health` | 30s |

### Build

- `backend/.dockerignore` excludes `.env`, `__pycache__`, `tests/`, etc.
- `Dockerfile` pip install from `pypi.tuna.tsinghua.edu.cn` (China mirror)
- Dockerfile layer optimization: `requirements.txt` → pip install → `COPY app/ scripts/`

### Deployment

- `deploy.sh`: preflight checks → `.env` setup → docker compose up → health polling
- `package.sh`: create `platform-deploy.tar.gz` with all necessary files

---

## Data Flow

### Document Processing (with permissions)

```
Upload → POST /api/documents/upload {permission, group_ids, folder}
  → Save file to uploads/[{folder}/]
  → Create Document(status=pending, permission, group_ids, folder_path)
  → subprocess.Popen(scripts.process_document)
      → Extract text (PyMuPDF/python-docx/BeautifulSoup)
      → Chunk (markdown headings / recursive split)
      → Batch embed (fastembed, 20/batch)
      → Store chunks + vectors (pgvector)
      → Update status=ready
  → Return immediately
```

### Chat

```
POST /api/chat {message, conversation_id?}
  → require_auth (JWT)
  → Find/Create Conversation
  → Save user Message
  → Load last 50 messages as history
  → SSE event: thinking
  → agent_graph.ainvoke() → LLM call → tool loop
      → knowledge_retrieve / web_search / calculator
  → SSE event: token
  → Save assistant Message
  → SSE event: done {conversation_id}
```

### Drawing Recognition

```
Upload PDF → POST /api/drawings/upload
  → Save file
  → Create Drawing(status=parsing)
  → Celery task: parse_drawing_task
      → parse_drawing_pdf(max_pages=2)
          → detect_title_block() → drawing_number, drawing_name
          → detect_bom_header() → column mappings
          → parse_bom_rows() → BOM data
      → Update Drawing metadata
      → Create BOMItem for each row
      → match_drawing_number() for child links
      → Set status=parsed
```

---

## Known Limitations

| Issue | Cause | Workaround |
|-------|-------|------------|
| Large PDF OOM | >3000 chunks exhaust fastembed/ONNX memory | Split PDF before upload |
| Web search requires API key | Bing Search API v7 | Set `SEARCH_API_KEY` in .env |
| Docker Hub slow in China | Network restrictions | Registry mirrors in daemon.json |
| No WebSocket support | SSE only | Chat uses SSE, acceptable for Q&A |
| No user registration | Admin invite only | Intentional: controlled access |
| No file attachment in chat | Beyond scope | Chat is text-only |
| Windchill sync is manual trigger | No auto-schedule yet | POST /api/windchill/sync or crontab |
| Windchill config change requires restart | Loaded at module level | Set WINDCHILL_CONFIG_PATH env var |
