# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Architecture

Enterprise AI Knowledge Agent — RAG system with document ingestion, chat Q&A, and engineering drawing recognition.

```
User → Next.js UI ─┬─ /chat (SSE stream) → FastAPI + LangGraph Agent
                    │                          ├─ call_model (DeepSeek)
                    │                          └─ execute_tools (knowledge_retrieve, web_search, calculator)
                    │                              └─ VectorRetriever → pgvector
                    ├─ /admin (documents) → Extract → Chunk → Embed → Store
                    └─ /drawings (PDF) → Celery worker → Parse title block + BOM → Match drawings

Services: postgres:16 (pgvector) + redis:7 + backend (FastAPI) + worker (Celery) + frontend (Next.js)
```

### Backend (`backend/app/`)

| Module | Key Entry Points |
|---|---|
| `api/chat.py` | `POST /api/chat` SSE streaming, saves messages to DB |
| `api/documents.py` | `POST /api/documents/upload` (spawns subprocess), `GET /api/documents` |
| `api/drawings.py` | `POST /api/drawings/upload`, BOM tree, Excel BOM import, scan |
| `agent/graph.py` | `StateGraph(AgentState)` with agent↔tools loop, compiled as `agent_graph` |
| `agent/nodes.py` | `call_model` (DeepSeek via OpenAI SDK), `execute_tools`, `should_continue` |
| `agent/tools.py` | `knowledge_retrieve`, `web_search` (placeholder), `calculator` |
| `agent/state.py` | `AgentState(TypedDict)` with `messages: Annotated[list, add_messages]` |
| `auth/router.py` | OIDC SSO login/logout/me, SessionMiddleware |
| `auth/password.py` | Password login, set-password, admin user CRUD — JWT cookie auth |
| `auth/utils.py` | bcrypt password hashing, JWT create/decode, invite tokens |
| `auth/deps.py` | require_auth/optional_auth/require_admin dependencies |
| `celery_app.py` | Celery app config (broker: Redis, JSON serializer) |
| `tasks.py` | `process_document`, `parse_drawing_task`, `parse_excel_bom_task` |
| `db/models.py` | Document, Chunk, Conversation, Message, User, InviteToken |
| `db/drawing_models.py` | Drawing, BOMItem — title block + BOM table storage |
| `db/vector_store.py` | pgvector `ChunkVector`, `similarity_search()` with cosine_distance |
| `pipeline/document.py` | extract→chunk dispatchers by extension (used by subprocess) |
| `drawing/parser.py` | PDF title block detection + BOM table extraction (PyMuPDF, coordinate-based) |
| `drawing/excel_parser.py` | Excel BOM file parser (openpyxl) |
| `drawing/matcher.py` | Part number matching (exact → prefix → normalized) |
| `rag/chunker.py` | Markdown heading split + recursive char split fallback |
| `rag/embedding.py` | fastembed (local) `bge-small-en-v1.5`, batch_size=20 |
| `rag/retriever.py` | Abstract `Retriever` + `VectorRetriever` (embedding call inside) |

### Scripts

| Script | Purpose |
|---|---|
| `scripts/process_document.py` | Subprocess worker for document processing (isolates fastembed/ONNX memory) |
| `deploy.sh` | One-command deployment: env setup, build, start, health check |
| `package.sh` | Generate `platform-deploy.tar.gz` for distribution |

### Frontend (`frontend/`)

| File | Purpose |
|---|---|
| `app/chat/page.tsx` | SSE streaming chat with event-type tracking and CRLF handling |
| `app/admin/page.tsx` | Document upload and status management |
| `app/admin/users/page.tsx` | Admin user list, create, toggle active |
| `app/login/page.tsx` | Username + password login form |
| `app/invite/page.tsx` | Set password form for invite tokens |
| `app/drawings/page.tsx` | Drawing list, PDF upload, Excel BOM import, BOM tree view |
| `components/ChatMessage.tsx` | Message bubble with source citations |
| `components/ChatInput.tsx` | Auto-resize textarea, Enter/Shift+Enter |
| `components/DocumentList.tsx` | Upload area + status badges |
| `components/Navbar.tsx` | Top nav with user name/role display, login/logout |
| `lib/api.ts` | `sendMessage()`, `uploadDocument()`, `listDocuments()` |
| `lib/auth-api.ts` | Login, set-password, admin user API calls |
| `lib/context/AuthContext.tsx` | Auth state provider (user info, login/logout) |
| `lib/drawing-api.ts` | Drawing + BOM API client |

### Docker Services (`docker-compose.yml`)

| Service | Image | Purpose |
|---|---|---|
| `postgres` | `pgvector/pgvector:pg16` | DB + vector storage |
| `redis` | `redis:7-alpine` | Celery broker + cache |
| `backend` | local build (`./backend`) | FastAPI server (uvicorn) |
| `worker` | local build (`./backend`) | Celery worker (`--concurrency=1`) |
| `frontend` | local build (`./frontend`) | Next.js SSR |

## SSE Chat Flow

```
POST /api/chat {message, conversation_id?}
  → event: thinking (正在思考...)
  → event: token (response content)
  → event: error {"error": "..."}  (on failure)
  → event: done  {"conversation_id": "..."}
```

**CRITICAL — SSE line endings are `\r\n` (CRLF):** Strip `\r` from lines before matching event names:
```javascript
const line = rawLine.replace("\r", "");
if (line.startsWith("event: ")) { currentEvent = line.slice(7); ... }
```

## Critical Patterns

### Document processing runs in a subprocess
`POST /api/documents/upload` spawns a subprocess via `subprocess.Popen`:
```python
subprocess.Popen([sys.executable, "-m", "scripts.process_document",
    str(doc_id), file_path, file.filename], ...)
```
This isolates fastembed/ONNX Runtime memory from the main uvicorn process. The subprocess loads the model, processes the document, writes to DB, then exits — freeing all memory.

### Drawing PDF parsing only reads first 2 pages
Title block + BOM table are always on pages 1-2 (CAD-exported vector PDF). `parse_drawing_pdf(max_pages=2)` skips content pages entirely. Memory: ~KB per file, not MB.

### Drawing BOM uses two-stage strategy
- **Upload-time**: parse current drawing's title block + BOM only (fast, ~200ms)
- **Query-time**: recursive `get_bom_tree()` expands children on demand with `max_depth=10` loop guard

### Drawing → Part matching priority
`match_drawing_number()` uses 3-stage matching: exact → filename prefix → normalized (separators removed). Unmatched BOM items create `status=no_file` placeholder drawings.

### chunk_by_recursive_split must break at end of text
**CRITICAL**: The recursive chunker has an infinite loop bug if `end == len(text)` is not checked:
```python
if end == len(text):
    break
start = end - overlap
```
Without this, `start` resets to `len(text) - overlap` and the same final chunk is created repeatedly, consuming all memory. Always verify this guard exists.

### Batch embedding to prevent OOM
`embed_texts` processes chunks in batches of 20 to avoid ONNX Runtime allocating too much memory:
```python
for i in range(0, len(texts), batch_size):
    batch = texts[i : i + batch_size]
    results.extend(e.tolist() for e in model.embed(batch))
```

### ONNX Runtime environment variables
Must be set via `docker-compose.yml` (BEFORE onnxruntime is imported):
- `ORT_DISABLE_MEMORY_ARENA=1` — prevents unbounded memory growth
- `OMP_NUM_THREADS=2` — limits CPU threads

Setting them in Python is too late because onnxruntime is imported during module loading.

### LangChain ↔ DeepSeek API conversion
The agent graph uses LangChain message types internally, but DeepSeek expects OpenAI-format JSON.

### Tool errors must be caught
`execute_tools` wraps each `fn(**fn_args)` in try-catch. Without this, a retrieval failure crashes the SSE stream.

### SQLAlchemy `metadata` is reserved
Use `meta = Column(..., name="metadata")` instead of `metadata` as column attribute name.

### Logging is configured on import
`app/log.py` sets up structured logging (timestamp + level + module + message) via `setup_logging()`, called at module level in `main.py` and `tasks.py`. Configure level via `LOG_LEVEL` env var (default INFO). Third-party loggers (httpx, openai, etc.) are suppressed to WARNING.

### Drawing DB tables are separate from RAG tables
`init_drawing_db()` in `db/drawing_models.py` creates its own `drawings` and `bom_items` tables. Called alongside `init_db()` in startup.

### Auth: JWT cookie with dev mode bypass
Auth uses a `session` cookie with JWT. When OIDC is not configured (no env vars), dev mode returns a dummy admin user via `auth/deps.py:_is_dev_mode()`. Password auth (`auth/password.py`) shares the same JWT secret and cookie name as OIDC auth (`auth/router.py`). Admin bootstrap creates default `admin`/`admin123` on first startup. Invite tokens expire after 7 days.

### Document Permission System (group-based access control)
Documents have a `permission` field: `public` (default) or `group`. Access control:

- **Admin** — bypasses all permission checks, sees all documents (API list + RAG retrieval)
- **Regular user** — sees only `public` documents AND documents in groups the user belongs to (via `user_group` junction table)

Permission filter is applied at two independent levels:
1. **`GET /api/documents`** — SQL subquery filters visible documents in the API response
2. **`VectorStore.similarity_search()`** — same subquery filters RAG vector search by `chunk_vectors.document_id`

**Context flow for RAG filtering:**
```
chat.py → AgentState.user_id/user_role → execute_tools() sets _current_user
  → knowledge_retrieve() passes to VectorRetriever.retrieve()
    → VectorStore.similarity_search() → SQL subquery filter
```

Group management API (`api/groups.py`, admin-only):
- `GET/POST /api/groups` — list/create groups
- `PUT/DELETE /api/groups/{id}` — update/delete groups
- `GET/POST /api/groups/{id}/members` — list/add members
- `DELETE /api/groups/{id}/members/{user_id}` — remove member

### Backend modules reference

| Module | Key Entry Points |
|---|---|
| `api/groups.py` | Group CRUD + membership management (admin-only) |

## Known Issues

### Large PDFs may still OOM
Documents with >3000 chunks (e.g., 34MB/2154-page PDF) are prone to OOM during batch embedding despite batch_size=20. The subprocess approach helps but is not a complete fix. Workaround: split large PDFs before uploading.

### Web search requires SEARCH_API_KEY
`web_search` uses Azure Bing Search API v7. Set `SEARCH_API_KEY` in `.env` to enable (Free tier: 1000 req/month). Returns "not configured" otherwise. DuckDuckGo is not an option — connection times out from Chinese servers.

### Docker Hub in China
Add registry mirrors to `~/.docker/daemon.json`, then restart Docker Desktop. PyPI mirror: `https://pypi.tuna.tsinghua.edu.cn/simple`. HF mirror: `HF_ENDPOINT=https://hf-mirror.com`.

## Commands

```bash
# Full stack
docker compose up -d --build
docker compose up -d --build backend   # rebuild single service
docker compose logs <service> --tail 50 -f  # services: backend, frontend, worker, postgres, redis
docker compose down
docker compose down backend && docker compose up -d backend   # recreate container (for env var changes)

# Deploy
bash deploy.sh              # one-click deploy (see DEPLOY.md for details)
bash package.sh             # generate deployment archive

# Backend (local dev)
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# Celery worker (local dev)
cd backend
celery -A app.celery_app worker --loglevel=info --concurrency=1

# Drawing-specific worker (dedicated queue)
celery -A app.celery_app worker -Q drawings --concurrency=2

# Tests
cd backend && python -m pytest tests/ -v
cd backend && python -m pytest tests/test_drawing/ -v

# Frontend
cd frontend && npm install && npm run dev

# Verify services
curl -s http://localhost:8000/health              # health check
curl -s http://localhost:8000/api/documents       # document list
curl -s http://localhost:8000/api/drawings        # drawing list
curl -X POST http://localhost:8000/api/chat -H 'Content-Type: application/json' -d '{"message":"hello"}'

# Upload a drawing
curl -s -X POST http://localhost:8000/api/drawings/upload -F "file=@/path/to/drawing.pdf"

# Scan directory for unregistered drawings
curl -s -X POST http://localhost:8000/api/drawings/scan

# Upload a document
curl -s -X POST http://localhost:8000/api/documents/upload -F "file=@/path/to/doc.pdf"

# Auth
curl -s -X POST http://localhost:8000/api/auth/login -H 'Content-Type: application/json' -d '{"username":"admin","password":"admin123"}'
curl -s http://localhost:8000/api/auth/me -b 'session=<token>'
curl -s http://localhost:8000/api/auth/admin/users -b 'session=<token>'

# Run processing subprocess manually
docker compose exec -T backend python3 -m scripts.process_document <doc_id> <file_path> <filename>

# Clean stale "processing" documents
docker compose exec -T backend python3 -c "
from app.db.models import Document, SessionLocal
s = SessionLocal()
for d in s.query(Document).filter(Document.status == 'processing').all():
    d.status = 'failed'
s.commit()
s.close()
"
```

## Config

- `.env` — `DEEPSEEK_API_KEY=sk-xxx` (in `.gitignore`)
- `backend/app/config.py` — pydantic-settings, reads `.env`
- `docker-compose.yml` — pgvector:pg16 + redis + backend + worker + frontend
- `DEPLOY.md` — full deployment guide (China network, backup/restore, troubleshooting)