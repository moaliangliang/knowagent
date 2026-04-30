# 企业级 AI 内部知识助手 - 实施计划 (Plan B)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 构建基于 DeepSeek V4 + LangGraph + pgvector 的企业内部知识助手

**Architecture:** FastAPI 后端提供 API 和 Agent 编排，Next.js 前端提供聊天和管理界面，pgvector 存储文档向量，文档处理 Pipeline 独立运行

**Tech Stack:** FastAPI, LangGraph, DeepSeek V4 API, pgvector, PostgreSQL, Next.js 14, Tailwind CSS, shadcn/ui, Docker Compose

---

### Task 1: 后端项目脚手架和配置

**Files:**
- Create: `backend/app/__init__.py`
- Create: `backend/app/config.py`
- Create: `backend/app/main.py`
- Create: `backend/requirements.txt`

- [ ] **Step 1: Write requirements.txt**

```txt
fastapi==0.115.0
uvicorn[standard]==0.30.0
sqlalchemy==2.0.35
psycopg2-binary==2.9.9
pgvector==0.3.6
langgraph==0.2.0
langchain-core==0.3.0
openai==1.50.0
python-multipart==0.0.12
python-docx==1.1.2
PyMuPDF==1.24.0
markdown==3.7.0
beautifulsoup4==4.12.0
pydantic==2.9.0
pydantic-settings==2.5.0
pytest==8.3.0
httpx==0.27.0
sse-starlette==2.1.0
```

- [ ] **Step 2: Write config.py**

```python
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql://postgres:postgres@localhost:5432/knowledge_agent"
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    embedding_model: str = "deepseek-chat"
    llm_model: str = "deepseek-chat"
    upload_dir: str = "uploads"

    class Config:
        env_file = ".env"


settings = Settings()
```

- [ ] **Step 3: Write main.py**

```python
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="Knowledge Agent API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health():
    return {"status": "ok"}
```

- [ ] **Step 4: Write __init__.py**

```python
# backend app
```

- [ ] **Step 5: Verify backend starts**

Run: `cd backend && pip install -r requirements.txt && uvicorn app.main:app --port 8000 &; sleep 2 && curl http://localhost:8000/health`
Expected: `{"status":"ok"}`

- [ ] **Step 6: Commit**

```bash
git add backend/
git commit -m "feat: add backend project scaffold with FastAPI"
```

---

### Task 2: 数据库模型和 pgvector 向量存储

**Files:**
- Create: `backend/app/db/__init__.py`
- Create: `backend/app/db/models.py`
- Create: `backend/app/db/vector_store.py`

- [ ] **Step 1: Write db/__init__.py**

```python
# db package
```

- [ ] **Step 2: Write models.py**

```python
import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, String, Text, create_engine
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import declarative_base, sessionmaker

from app.config import settings

engine = create_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()


class Document(Base):
    __tablename__ = "documents"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    filename = Column(String(255), nullable=False)
    source_type = Column(String(50), default="upload")  # upload, confluence, etc.
    status = Column(String(20), default="pending")  # pending, processing, ready, failed
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Chunk(Base):
    __tablename__ = "chunks"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id = Column(UUID(as_uuid=True), nullable=False)
    content = Column(Text, nullable=False)
    metadata = Column(Text, default="{}")  # JSON: title, page, path, etc.
    created_at = Column(DateTime, default=datetime.utcnow)


class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title = Column(String(255), default="New conversation")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Message(Base):
    __tablename__ = "messages"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conversation_id = Column(UUID(as_uuid=True), nullable=False)
    role = Column(String(20), nullable=False)  # user, assistant
    content = Column(Text, nullable=False)
    sources = Column(Text, default="[]")  # JSON array of source references
    created_at = Column(DateTime, default=datetime.utcnow)


def init_db():
    Base.metadata.create_all(bind=engine)
```

- [ ] **Step 3: Write vector_store.py**

```python
import json
from typing import Any

import numpy as np
from pgvector.sqlalchemy import Vector
from sqlalchemy import Column, String, Text, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import declarative_base

from app.db.models import SessionLocal, engine

VectorBase = declarative_base()


class ChunkVector(VectorBase):
    __tablename__ = "chunk_vectors"

    id = Column(UUID(as_uuid=True), primary_key=True)
    chunk_id = Column(UUID(as_uuid=True), nullable=False)
    document_id = Column(UUID(as_uuid=True), nullable=False)
    content = Column(Text, nullable=False)
    metadata = Column(Text, default="{}")
    embedding = Column(Vector(1536))  # DeepSeek V4 embedding dimension


def init_vector_store():
    with engine.connect() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        conn.commit()
    VectorBase.metadata.create_all(bind=engine)


class VectorStore:
    def insert_chunk(self, chunk_id, document_id, content, metadata: dict, embedding: list[float]):
        session = SessionLocal()
        try:
            vec = ChunkVector(
                id=chunk_id,
                chunk_id=chunk_id,
                document_id=document_id,
                content=content,
                metadata=json.dumps(metadata),
                embedding=embedding,
            )
            session.add(vec)
            session.commit()
        finally:
            session.close()

    def similarity_search(self, query_embedding: list[float], k: int = 5) -> list[dict[str, Any]]:
        session = SessionLocal()
        try:
            results = (
                session.query(ChunkVector)
                .order_by(ChunkVector.embedding.cosine_distance(query_embedding))
                .limit(k)
                .all()
            )
            return [
                {
                    "id": str(r.id),
                    "content": r.content,
                    "metadata": json.loads(r.metadata),
                    "score": 1.0,  # placeholder, compute if needed
                }
                for r in results
            ]
        finally:
            session.close()
```

- [ ] **Step 4: Commit**

```bash
git add backend/app/db/
git commit -m "feat: add database models and pgvector store"
```

---

### Task 3: 文档处理 Pipeline（解析 + 切片 + 向量化）

**Files:**
- Create: `backend/app/rag/__init__.py`
- Create: `backend/app/rag/embedding.py`
- Create: `backend/app/rag/chunker.py`
- Create: `backend/app/pipeline/__init__.py`
- Create: `backend/app/pipeline/document.py`

- [ ] **Step 1: Write embedding.py**

```python
from openai import OpenAI

from app.config import settings

client = OpenAI(
    api_key=settings.deepseek_api_key,
    base_url=settings.deepseek_base_url,
)


def embed_text(text: str) -> list[float]:
    response = client.embeddings.create(
        model=settings.embedding_model,
        input=text,
    )
    return response.data[0].embedding


def embed_texts(texts: list[str]) -> list[list[float]]:
    response = client.embeddings.create(
        model=settings.embedding_model,
        input=texts,
    )
    return [d.embedding for d in response.data]
```

- [ ] **Step 2: Write chunker.py**

```python
import re
from typing import Any


def chunk_by_markdown_headers(text: str, source: str = "") -> list[dict[str, Any]]:
    """Split markdown text by heading levels, preserving hierarchy."""
    lines = text.split("\n")
    chunks = []
    current_section = []
    current_headers: list[str] = []

    def flush():
        if not current_section:
            return
        content = "\n".join(current_section).strip()
        if content:
            chunks.append({
                "content": content,
                "metadata": {
                    "headers": list(current_headers),
                    "source": source,
                },
            })

    for line in lines:
        heading_match = re.match(r"^(#{1,6})\s+(.+)$", line)
        if heading_match:
            flush()
            level = len(heading_match.group(1))
            title = heading_match.group(2).strip()
            # Track hierarchy: keep only headers at same or higher level
            current_headers = [h for h in current_headers if len(h) < level]
            current_headers.append(f"{'#' * level} {title}")
            current_section = [line]
        else:
            current_section.append(line)

    flush()
    return chunks


def chunk_by_recursive_split(text: str, chunk_size: int = 1000, overlap: int = 200, source: str = "") -> list[dict[str, Any]]:
    """Recursive character split with overlap (fallback for non-markdown)."""
    chunks = []
    start = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        if end < len(text):
            # Try to break at newline
            newline_pos = text.rfind("\n", start, end)
            if newline_pos > start + chunk_size // 2:
                end = newline_pos
        chunk_text = text[start:end].strip()
        if chunk_text:
            chunks.append({
                "content": chunk_text,
                "metadata": {"source": source},
            })
        start = end - overlap
    return chunks


def chunk_document(text: str, source: str = "", format: str = "markdown") -> list[dict[str, Any]]:
    if format == "markdown":
        chunks = chunk_by_markdown_headers(text, source)
        # Fallback if no headers found
        if len(chunks) <= 1 and len(chunks[0]["content"]) > 1500:
            return chunk_by_recursive_split(text, source=source)
        return chunks
    return chunk_by_recursive_split(text, source=source)
```

- [ ] **Step 3: Write pipeline/__init__.py**

```python
# pipeline package
```

- [ ] **Step 4: Write document.py**

```python
import os
import uuid

import fitz  # PyMuPDF
import markdown as md_lib
from bs4 import BeautifulSoup
from docx import Document as DocxDocument

from app.config import settings
from app.db.models import Document, SessionLocal
from app.rag.chunker import chunk_document
from app.rag.embedding import embed_texts
from app.db.vector_store import VectorStore


def extract_text_from_pdf(path: str) -> str:
    doc = fitz.open(path)
    return "\n".join([page.get_text() for page in doc])


def extract_text_from_docx(path: str) -> str:
    doc = DocxDocument(path)
    return "\n".join([p.text for p in doc.paragraphs if p.text])


def extract_text_from_markdown(path: str) -> str:
    with open(path, "r") as f:
        return f.read()


def extract_text_from_html(path: str) -> str:
    with open(path, "r") as f:
        soup = BeautifulSoup(f.read(), "html.parser")
        return soup.get_text()


EXTRACTORS = {
    ".pdf": extract_text_from_pdf,
    ".docx": extract_text_from_docx,
    ".md": extract_text_from_markdown,
    ".txt": extract_text_from_markdown,
    ".html": extract_text_from_html,
    ".htm": extract_text_from_html,
}


def get_format_from_ext(filename: str) -> str:
    ext = os.path.splitext(filename)[1].lower()
    return "markdown" if ext in (".md", ".txt") else "text"


async def process_document(doc_id: uuid.UUID, file_path: str, filename: str):
    """Main pipeline: extract → chunk → embed → store."""
    session = SessionLocal()
    try:
        doc = session.query(Document).filter(Document.id == doc_id).first()
        if not doc:
            return

        doc.status = "processing"
        session.commit()

        ext = os.path.splitext(filename)[1].lower()
        extractor = EXTRACTORS.get(ext)
        if not extractor:
            doc.status = "failed"
            session.commit()
            return

        text = extractor(file_path)
        fmt = "markdown" if ext in (".md", ".txt") else "text"
        chunks = chunk_document(text, source=filename, format=fmt)

        # Batch embed
        contents = [c["content"] for c in chunks]
        embeddings = embed_texts(contents)

        # Store vectors
        store = VectorStore()
        for chunk, embedding in zip(chunks, embeddings):
            chunk_id = uuid.uuid4()
            store.insert_chunk(
                chunk_id=chunk_id,
                document_id=doc_id,
                content=chunk["content"],
                metadata=chunk["metadata"],
                embedding=embedding,
            )

        doc.status = "ready"
        session.commit()
    except Exception as e:
        doc.status = "failed"
        session.commit()
        raise e
    finally:
        session.close()
```

- [ ] **Step 5: Run tests to verify chunker**

Run: `python3 -c "
from backend.app.pipeline.chunker import chunk_by_markdown_headers
text = '# Title\n\nIntro\n\n## Section 1\n\nContent 1\n\n## Section 2\n\nContent 2'
chunks = chunk_by_markdown_headers(text)
assert len(chunks) == 2, f'Expected 2 chunks, got {len(chunks)}'
assert chunks[0]['metadata']['headers'] == ['# Title', '## Section 1']
print('Chunker tests passed')
"`

Expected: `Chunker tests passed`

- [ ] **Step 6: Commit**

```bash
git add backend/app/rag/ backend/app/pipeline/
git commit -m "feat: add document processing pipeline with chunking and embedding"
```

---

### Task 4: RAG Retriever（接口抽象）

**Files:**
- Create: `backend/app/rag/retriever.py`

- [ ] **Step 1: Write retriever.py**

```python
from abc import ABC, abstractmethod
from typing import Any

from app.db.vector_store import VectorStore
from app.rag.embedding import embed_text


class Retriever(ABC):
    """Abstract retriever interface for future upgrades (Hybrid Search, etc.)."""

    @abstractmethod
    def retrieve(self, query: str, k: int = 5) -> list[dict[str, Any]]:
        pass


class VectorRetriever(Retriever):
    def __init__(self):
        self.store = VectorStore()

    def retrieve(self, query: str, k: int = 5) -> list[dict[str, Any]]:
        query_embedding = embed_text(query)
        return self.store.similarity_search(query_embedding, k=k)


def rewrite_query(question: str, history: list[dict] | None = None) -> str:
    """Rewrite multi-turn context into a standalone question."""
    if not history:
        return question
    # For Plan B, use the most recent user question directly
    # Future: use LLM to condense history context
    return question
```

- [ ] **Step 2: Commit**

```bash
git add backend/app/rag/retriever.py
git commit -m "feat: add retriever interface and vector retriever implementation"
```

---

### Task 5: Agent 工具函数

**Files:**
- Create: `backend/app/agent/__init__.py`
- Create: `backend/app/agent/state.py`
- Create: `backend/app/agent/tools.py`

- [ ] **Step 1: Write state.py**

```python
from typing import Annotated, Any

from langgraph.graph import add_messages
from typing_extensions import TypedDict


class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
    context: list[dict[str, Any]]
    sources: list[dict[str, Any]]
```

- [ ] **Step 2: Write tools.py**

```python
import json
from typing import Any

from app.rag.retriever import VectorRetriever, rewrite_query

retriever = VectorRetriever()


def knowledge_retrieve(query: str) -> str:
    """Search the enterprise knowledge base for relevant documents. Use this when the question asks about internal documentation, policies, or company knowledge."""
    results: list[dict[str, Any]] = retriever.retrieve(query)
    if not results:
        return "No relevant knowledge found."

    formatted = []
    for r in results:
        formatted.append(f"[来源: {r['metadata'].get('source', 'unknown')}]\n{r['content']}")
    return "\n\n---\n\n".join(formatted)


def web_search(query: str) -> str:
    """Search the web for current information. Use this when the question needs up-to-date external knowledge not covered in internal docs."""
    # Placeholder: integrate a search API (SerpAPI, Tavily, etc.) in production
    return f"Web search is not yet configured. Query was: {query}"


def calculator(expression: str) -> str:
    """Evaluate a mathematical expression. Input should be a valid Python math expression."""
    try:
        result = eval(expression, {"__builtins__": {}}, {"abs": abs, "round": round, "min": min, "max": max, "sum": sum})
        return str(result)
    except Exception as e:
        return f"Error: {e}"


TOOL_MAP = {
    "knowledge_retrieve": knowledge_retrieve,
    "web_search": web_search,
    "calculator": calculator,
}


def get_tool_definitions() -> list[dict]:
    return [
        {
            "type": "function",
            "function": {
                "name": "knowledge_retrieve",
                "description": "Search the enterprise knowledge base for relevant documents. Use when asked about internal docs or company knowledge.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "The search query"}
                    },
                    "required": ["query"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "web_search",
                "description": "Search the web for current information. Use for external/up-to-date topics not covered internally.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "The search query"}
                    },
                    "required": ["query"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "calculator",
                "description": "Evaluate a mathematical expression.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "expression": {"type": "string", "description": "A valid math expression"}
                    },
                    "required": ["expression"],
                },
            },
        },
    ]
```

- [ ] **Step 3: Commit**

```bash
git add backend/app/agent/state.py backend/app/agent/tools.py
git commit -m "feat: add agent state and tools"
```

---

### Task 6: LangGraph Agent 编排

**Files:**
- Create: `backend/app/agent/nodes.py`
- Create: `backend/app/agent/graph.py`

- [ ] **Step 1: Write nodes.py**

```python
import json

from openai import OpenAI

from app.agent.state import AgentState
from app.agent.tools import TOOL_MAP, get_tool_definitions
from app.config import settings

client = OpenAI(
    api_key=settings.deepseek_api_key,
    base_url=settings.deepseek_base_url,
)

SYSTEM_PROMPT = """You are an enterprise knowledge assistant. Your job is to answer questions based on the company's internal knowledge base.

When answering:
1. First, use `knowledge_retrieve` to search for relevant information.
2. If the retrieved information is insufficient, use `web_search` for external info.
3. Always cite your sources when using internal knowledge.
4. If you cannot find the answer, be honest about it.
5. Be concise but thorough."""


def call_model(state: AgentState) -> dict:
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for m in state["messages"]:
        messages.append({"role": m.type, "content": m.content})

    response = client.chat.completions.create(
        model=settings.llm_model,
        messages=messages,
        tools=get_tool_definitions(),
        tool_choice="auto",
    )

    result = response.choices[0].message
    updates = {"messages": [result]}

    # Track sources from knowledge retrieval
    if result.tool_calls:
        sources = []
        for tc in result.tool_calls:
            if tc.function.name == "knowledge_retrieve":
                args = json.loads(tc.function.arguments)
                sources.append({"tool": "knowledge_retrieve", "query": args.get("query")})
        updates["sources"] = sources

    return updates


def execute_tools(state: AgentState) -> dict:
    last_message = state["messages"][-1]
    tool_messages = []

    for tc in last_message.tool_calls:
        fn_name = tc.function.name
        fn_args = json.loads(tc.function.arguments)
        fn = TOOL_MAP.get(fn_name)
        if fn:
            result = fn(**fn_args)
            tool_messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": result,
            })

    return {"messages": tool_messages}


def should_continue(state: AgentState) -> str:
    last_message = state["messages"][-1]
    if hasattr(last_message, "tool_calls") and last_message.tool_calls:
        return "continue"
    return "end"
```

- [ ] **Step 2: Write graph.py**

```python
from langgraph.graph import StateGraph, END

from app.agent.nodes import call_model, execute_tools, should_continue
from app.agent.state import AgentState

workflow = StateGraph(AgentState)

workflow.add_node("agent", call_model)
workflow.add_node("tools", execute_tools)

workflow.set_entry_point("agent")

workflow.add_conditional_edges(
    "agent",
    should_continue,
    {"continue": "tools", "end": END},
)

workflow.add_edge("tools", "agent")

agent_graph = workflow.compile()
```

- [ ] **Step 3: Verify graph compiles**

Run: `cd backend && python3 -c "
import os; os.environ['DEEPSEEK_API_KEY'] = 'sk-test'
from app.agent.graph import agent_graph
print(f'Graph compiled: {agent_graph.name if hasattr(agent_graph, \"name\") else \"OK\"}')"

Expected: `Graph compiled: OK` (no import errors)

- [ ] **Step 4: Commit**

```bash
git add backend/app/agent/nodes.py backend/app/agent/graph.py
git commit -m "feat: add LangGraph agent with tool-calling loop"
```

---

### Task 7: API 路由

**Files:**
- Create: `backend/app/api/__init__.py`
- Create: `backend/app/api/chat.py`
- Create: `backend/app/api/documents.py`
- Modify: `backend/app/main.py`

- [ ] **Step 1: Write api/__init__.py**

```python
# api package
```

- [ ] **Step 2: Write chat.py**

```python
import json
import uuid

from fastapi import APIRouter
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from app.agent.graph import agent_graph
from app.db.models import Conversation, Message, SessionLocal

router = APIRouter()


class ChatRequest(BaseModel):
    message: str
    conversation_id: str | None = None


@router.post("/chat")
async def chat(request: ChatRequest):
    conv_id = request.conversation_id or str(uuid.uuid4())

    async def event_generator():
        session = SessionLocal()
        try:
            # Save user message
            conv = session.query(Conversation).filter(Conversation.id == conv_id).first()
            if not conv:
                conv = Conversation(id=conv_id, title=request.message[:50])
                session.add(conv)
                session.commit()

            msg = Message(conversation_id=conv_id, role="user", content=request.message)
            session.add(msg)
            session.commit()

            # Run agent
            inputs = {"messages": [{"role": "user", "content": request.message}]}
            full_response = ""

            async for event in agent_graph.astream_events(inputs, version="v1"):
                kind = event["event"]

                if kind == "on_chat_model_start":
                    yield {"event": "thinking", "data": "正在思考..."}
                elif kind == "on_tool_start":
                    yield {"event": "tool_start", "data": json.dumps(event.get("name", ""))}
                elif kind == "on_chat_model_stream":
                    chunk = event["data"]["chunk"]
                    if chunk and chunk.content:
                        full_response += chunk.content
                        yield {"event": "token", "data": chunk.content}

            # Save assistant message
            if full_response:
                msg = Message(conversation_id=conv_id, role="assistant", content=full_response)
                session.add(msg)
                session.commit()

            yield {"event": "done", "data": json.dumps({"conversation_id": conv_id})}

        finally:
            session.close()

    return EventSourceResponse(event_generator())
```

- [ ] **Step 3: Write documents.py**

```python
import os
import uuid

from fastapi import APIRouter, UploadFile, File

from app.config import settings
from app.db.models import Document, SessionLocal
from app.pipeline.document import process_document

router = APIRouter()


@router.post("/documents/upload")
async def upload_document(file: UploadFile = File(...)):
    os.makedirs(settings.upload_dir, exist_ok=True)
    file_path = os.path.join(settings.upload_dir, file.filename)

    with open(file_path, "wb") as f:
        content = await file.read()
        f.write(content)

    session = SessionLocal()
    try:
        doc = Document(filename=file.filename)
        session.add(doc)
        session.commit()
        doc_id = doc.id
    finally:
        session.close()

    # Process asynchronously
    import asyncio
    asyncio.create_task(process_document(doc_id, file_path, file.filename))

    return {"id": str(doc_id), "filename": file.filename, "status": "processing"}


@router.get("/documents")
async def list_documents():
    session = SessionLocal()
    try:
        docs = session.query(Document).order_by(Document.created_at.desc()).all()
        return [
            {
                "id": str(d.id),
                "filename": d.filename,
                "status": d.status,
                "created_at": d.created_at.isoformat(),
            }
            for d in docs
        ]
    finally:
        session.close()
```

- [ ] **Step 4: Update main.py 注册路由**

```python
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.chat import router as chat_router
from app.api.documents import router as documents_router
from app.db.models import init_db
from app.db.vector_store import init_vector_store

app = FastAPI(title="Knowledge Agent API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat_router, prefix="/api")
app.include_router(documents_router, prefix="/api")


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.on_event("startup")
async def startup():
    init_db()
    init_vector_store()
```

- [ ] **Step 5: Commit**

```bash
git add backend/app/api/ backend/app/main.py
git commit -m "feat: add chat and document management API endpoints"
```

---

### Task 8: Docker Compose 部署

**Files:**
- Create: `backend/Dockerfile`
- Create: `docker-compose.yml`

- [ ] **Step 1: Write Dockerfile**

```dockerfile
FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq-dev gcc && \
    rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

- [ ] **Step 2: Write docker-compose.yml**

```yaml
version: "3.8"

services:
  postgres:
    image: pgvector/pgvector:pg16
    environment:
      POSTGRES_DB: knowledge_agent
      POSTGRES_USER: postgres
      POSTGRES_PASSWORD: postgres
    ports:
      - "5432:5432"
    volumes:
      - pgdata:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U postgres"]
      interval: 5s
      timeout: 5s
      retries: 5

  backend:
    build: ./backend
    ports:
      - "8000:8000"
    environment:
      DATABASE_URL: "postgresql://postgres:postgres@postgres:5432/knowledge_agent"
      DEEPSEEK_API_KEY: "${DEEPSEEK_API_KEY}"
    volumes:
      - uploads:/app/uploads
    depends_on:
      postgres:
        condition: service_healthy

  frontend:
    build: ./frontend
    ports:
      - "3000:3000"
    environment:
      NEXT_PUBLIC_API_URL: "http://localhost:8000"
    depends_on:
      - backend

volumes:
  pgdata:
  uploads:
```

- [ ] **Step 3: Verify docker-compose syntax**

Run: `cd /Users/maoliangliang/platform && docker-compose config -q`
Expected: no output (valid config)

- [ ] **Step 4: Commit**

```bash
git add backend/Dockerfile docker-compose.yml
git commit -m "feat: add Docker Compose deployment configuration"
```

---

### Task 9: Next.js 前端脚手架和聊天页面

**Files:**
- Create: `frontend/package.json`
- Create: `frontend/tsconfig.json`
- Create: `frontend/tailwind.config.ts`
- Create: `frontend/postcss.config.js`
- Create: `frontend/next.config.js`
- Create: `frontend/app/globals.css`
- Create: `frontend/app/layout.tsx`
- Create: `frontend/app/page.tsx`
- Create: `frontend/lib/api.ts`
- Create: `frontend/components/ChatMessage.tsx`
- Create: `frontend/components/ChatInput.tsx`
- Create: `frontend/app/chat/page.tsx`
- Create: `frontend/Dockerfile`

- [ ] **Step 1: Write package.json**

```json
{
  "name": "knowledge-agent-frontend",
  "version": "0.1.0",
  "private": true,
  "scripts": {
    "dev": "next dev",
    "build": "next build",
    "start": "next start"
  },
  "dependencies": {
    "next": "^14.2.0",
    "react": "^18.3.0",
    "react-dom": "^18.3.0",
    "lucide-react": "^0.400.0",
    "clsx": "^2.1.0"
  },
  "devDependencies": {
    "@types/node": "^20.0.0",
    "@types/react": "^18.3.0",
    "@types/react-dom": "^18.3.0",
    "typescript": "^5.4.0",
    "tailwindcss": "^3.4.0",
    "postcss": "^8.4.0",
    "autoprefixer": "^10.4.0"
  }
}
```

- [ ] **Step 2: Write tsconfig.json**

```json
{
  "compilerOptions": {
    "target": "es2017",
    "lib": ["dom", "dom.iterable", "esnext"],
    "allowJs": true,
    "skipLibCheck": true,
    "strict": true,
    "noEmit": true,
    "esModuleInterop": true,
    "module": "esnext",
    "moduleResolution": "bundler",
    "resolveJsonModule": true,
    "isolatedModules": true,
    "jsx": "preserve",
    "incremental": true,
    "plugins": [{ "name": "next" }],
    "paths": { "@/*": ["./*"] }
  },
  "include": ["next-env.d.ts", "**/*.ts", "**/*.tsx", ".next/types/**/*.ts"],
  "exclude": ["node_modules"]
}
```

- [ ] **Step 3: Write tailwind.config.ts**

```typescript
import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {},
  },
  plugins: [],
};
export default config;
```

- [ ] **Step 4: Write postcss.config.js**

```javascript
module.exports = {
  plugins: {
    tailwindcss: {},
    autoprefixer: {},
  },
};
```

- [ ] **Step 5: Write next.config.js**

```javascript
/** @type {import('next').NextConfig} */
const nextConfig = {};
module.exports = nextConfig;
```

- [ ] **Step 6: Write globals.css**

```css
@tailwind base;
@tailwind components;
@tailwind utilities;

body {
  @apply bg-gray-50 text-gray-900;
}
```

- [ ] **Step 7: Write layout.tsx**

```tsx
import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Knowledge Agent",
  description: "Enterprise AI Knowledge Assistant",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="zh-CN">
      <body className="min-h-screen">{children}</body>
    </html>
  );
}
```

- [ ] **Step 8: Write page.tsx (根页面 → 重定向到聊天)**

```tsx
import { redirect } from "next/navigation";

export default function Home() {
  redirect("/chat");
}
```

- [ ] **Step 9: Write lib/api.ts**

```typescript
const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export async function sendMessage(message: string, conversationId?: string) {
  const response = await fetch(`${API_BASE}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, conversation_id: conversationId }),
  });

  if (!response.ok) throw new Error("Failed to send message");
  return response;
}

export async function uploadDocument(file: File) {
  const formData = new FormData();
  formData.append("file", file);

  const response = await fetch(`${API_BASE}/api/documents/upload`, {
    method: "POST",
    body: formData,
  });

  if (!response.ok) throw new Error("Upload failed");
  return response.json();
}

export async function listDocuments() {
  const response = await fetch(`${API_BASE}/api/documents`);
  if (!response.ok) throw new Error("Failed to fetch documents");
  return response.json();
}
```

- [ ] **Step 10: Write ChatMessage.tsx**

```tsx
"use client";
import { clsx } from "clsx";

interface ChatMessageProps {
  role: "user" | "assistant";
  content: string;
  sources?: { tool: string; query: string }[];
}

export default function ChatMessage({ role, content, sources }: ChatMessageProps) {
  return (
    <div
      className={clsx(
        "flex w-full gap-3 py-4",
        role === "assistant" ? "bg-white" : "bg-gray-50"
      )}
    >
      <div className="mx-auto flex w-full max-w-3xl gap-4 px-4">
        <div
          className={clsx(
            "flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-sm font-bold text-white",
            role === "assistant" ? "bg-blue-600" : "bg-gray-600"
          )}
        >
          {role === "assistant" ? "AI" : "U"}
        </div>
        <div className="flex-1 space-y-2">
          <p className="whitespace-pre-wrap text-sm leading-relaxed">{content}</p>
          {sources && sources.length > 0 && (
            <details className="text-xs text-gray-500">
              <summary className="cursor-pointer hover:text-gray-700">
                Sources ({sources.length})
              </summary>
              <ul className="mt-1 space-y-1">
                {sources.map((s, i) => (
                  <li key={i}>
                    {s.tool}: {s.query}
                  </li>
                ))}
              </ul>
            </details>
          )}
        </div>
      </div>
    </div>
  );
}
```

- [ ] **Step 11: Write ChatInput.tsx**

```tsx
"use client";
import { useState, useRef, FormEvent, KeyboardEvent } from "react";

interface ChatInputProps {
  onSend: (message: string) => void;
  disabled?: boolean;
}

export default function ChatInput({ onSend, disabled }: ChatInputProps) {
  const [input, setInput] = useState("");
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const handleSubmit = (e?: FormEvent) => {
    e?.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || disabled) return;
    onSend(trimmed);
    setInput("");
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
    }
  };

  const handleKeyDown = (e: KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  return (
    <form onSubmit={handleSubmit} className="border-t bg-white p-4">
      <div className="mx-auto flex max-w-3xl gap-3">
        <textarea
          ref={textareaRef}
          value={input}
          onChange={(e) => {
            setInput(e.target.value);
            if (textareaRef.current) {
              textareaRef.current.style.height = "auto";
              textareaRef.current.style.height = `${textareaRef.current.scrollHeight}px`;
            }
          }}
          onKeyDown={handleKeyDown}
          placeholder="Ask your knowledge base..."
          rows={1}
          disabled={disabled}
          className="max-h-48 flex-1 resize-none rounded-lg border border-gray-300 bg-white px-4 py-3 text-sm outline-none focus:border-blue-500 focus:ring-1 focus:ring-blue-500 disabled:opacity-50"
        />
        <button
          type="submit"
          disabled={disabled || !input.trim()}
          className="flex shrink-0 items-center self-end rounded-lg bg-blue-600 px-5 py-3 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
        >
          {disabled ? "..." : "Send"}
        </button>
      </div>
    </form>
  );
}
```

- [ ] **Step 12: Write chat/page.tsx**

```tsx
"use client";
import { useState, useRef, useEffect } from "react";
import ChatMessage from "@/components/ChatMessage";
import ChatInput from "@/components/ChatInput";
import { sendMessage } from "@/lib/api";

interface Message {
  role: "user" | "assistant";
  content: string;
  sources?: { tool: string; query: string }[];
}

export default function ChatPage() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [loading, setLoading] = useState(false);
  const [conversationId, setConversationId] = useState<string>();
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const handleSend = async (text: string) => {
    setMessages((prev) => [...prev, { role: "user", content: text }]);
    setLoading(true);

    try {
      const response = await sendMessage(text, conversationId);
      const reader = response.body?.getReader();
      if (!reader) return;

      const decoder = new TextDecoder();
      let assistantContent = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        const chunk = decoder.decode(value);
        const lines = chunk.split("\n");

        for (const line of lines) {
          if (!line.startsWith("data: ")) continue;
          const data = line.slice(6);

          try {
            // SSE format: event line + data line
            if (data.startsWith("{")) {
              const parsed = JSON.parse(data);
              // Handle final done event
              if (parsed.conversation_id) {
                setConversationId(parsed.conversation_id);
              }
            }
          } catch {
            // Plain text token
            assistantContent += data;
            setMessages((prev) => {
              const updated = [...prev];
              const last = updated[updated.length - 1];
              if (last?.role === "assistant") {
                last.content = assistantContent;
              } else {
                updated.push({ role: "assistant", content: assistantContent });
              }
              return [...updated];
            });
          }
        }
      }

      // Ensure final message added
      if (assistantContent) {
        setMessages((prev) => {
          const last = prev[prev.length - 1];
          if (last?.role === "assistant" && last.content === assistantContent) return prev;
          return [...prev, { role: "assistant", content: assistantContent }];
        });
      }
    } catch (err) {
      console.error("Chat error:", err);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex h-screen flex-col">
      <header className="border-b bg-white px-4 py-3">
        <h1 className="text-lg font-semibold text-gray-900">Knowledge Agent</h1>
      </header>

      <div className="flex-1 overflow-y-auto">
        {messages.length === 0 && (
          <div className="flex h-full items-center justify-center text-gray-400">
            <div className="text-center">
              <p className="text-lg font-medium">Ask your knowledge base</p>
              <p className="mt-1 text-sm">Upload documents in the admin panel first</p>
            </div>
          </div>
        )}
        {messages.map((msg, i) => (
          <ChatMessage key={i} role={msg.role} content={msg.content} sources={msg.sources} />
        ))}
        <div ref={bottomRef} />
      </div>

      <ChatInput onSend={handleSend} disabled={loading} />
    </div>
  );
}
```

- [ ] **Step 13: Write frontend Dockerfile**

```dockerfile
FROM node:20-alpine AS builder
WORKDIR /app
COPY package.json .
RUN npm install
COPY . .
RUN npm run build

FROM node:20-alpine
WORKDIR /app
COPY --from=builder /app/.next ./.next
COPY --from=builder /app/node_modules ./node_modules
COPY --from=builder /app/package.json .
COPY --from=builder /app/public ./public
CMD ["npm", "start"]
```

- [ ] **Step 14: Install dependencies and verify build**

Run: `cd /Users/maoliangliang/platform/frontend && npm install && npx tsc --noEmit`
Expected: No TypeScript errors

- [ ] **Step 15: Commit**

```bash
git add frontend/
git commit -m "feat: add Next.js frontend with chat UI"
```

---

### Task 10: 前端知识库管理页面

**Files:**
- Create: `frontend/app/admin/page.tsx`
- Create: `frontend/components/DocumentList.tsx`

- [ ] **Step 1: Write DocumentList.tsx**

```tsx
"use client";
import { useState, useEffect } from "react";
import { listDocuments, uploadDocument } from "@/lib/api";

interface Document {
  id: string;
  filename: string;
  status: string;
  created_at: string;
}

export default function DocumentList() {
  const [docs, setDocs] = useState<Document[]>([]);
  const [uploading, setUploading] = useState(false);

  const fetchDocs = async () => {
    try {
      const data = await listDocuments();
      setDocs(data);
    } catch (err) {
      console.error("Failed to fetch documents:", err);
    }
  };

  useEffect(() => {
    fetchDocs();
  }, []);

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setUploading(true);
    try {
      await uploadDocument(file);
      await fetchDocs();
    } catch (err) {
      console.error("Upload error:", err);
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  return (
    <div className="space-y-6">
      <div className="rounded-lg border border-dashed border-gray-300 p-6 text-center">
        <label className="cursor-pointer">
          <span className="text-sm font-medium text-blue-600 hover:text-blue-500">
            {uploading ? "Uploading..." : "Upload a document"}
          </span>
          <input
            type="file"
            accept=".pdf,.docx,.md,.txt,.html"
            onChange={handleUpload}
            disabled={uploading}
            className="hidden"
          />
          <p className="mt-1 text-xs text-gray-500">PDF, DOCX, Markdown, TXT, HTML</p>
        </label>
      </div>

      <div className="space-y-2">
        {docs.length === 0 && (
          <p className="text-sm text-gray-400">No documents uploaded yet.</p>
        )}
        {docs.map((doc) => (
          <div key={doc.id} className="flex items-center justify-between rounded-lg border bg-white px-4 py-3">
            <div>
              <p className="text-sm font-medium text-gray-900">{doc.filename}</p>
              <p className="text-xs text-gray-500">{new Date(doc.created_at).toLocaleString()}</p>
            </div>
            <span
              className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${
                doc.status === "ready"
                  ? "bg-green-100 text-green-800"
                  : doc.status === "processing"
                  ? "bg-yellow-100 text-yellow-800"
                  : doc.status === "failed"
                  ? "bg-red-100 text-red-800"
                  : "bg-gray-100 text-gray-800"
              }`}
            >
              {doc.status}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}
```

- [ ] **Step 2: Write admin/page.tsx**

```tsx
import DocumentList from "@/components/DocumentList";

export default function AdminPage() {
  return (
    <div className="mx-auto max-w-3xl px-4 py-8">
      <div className="mb-8">
        <h1 className="text-2xl font-bold text-gray-900">Knowledge Base</h1>
        <p className="mt-1 text-sm text-gray-500">
          Manage your enterprise knowledge documents
        </p>
      </div>
      <DocumentList />
    </div>
  );
}
```

- [ ] **Step 3: Verify TypeScript**

Run: `cd /Users/maoliangliang/platform/frontend && npx tsc --noEmit`
Expected: No errors

- [ ] **Step 4: Commit**

```bash
git add frontend/app/admin/ frontend/components/DocumentList.tsx
git commit -m "feat: add admin page for document management"
```

---

## 计划总结

共 10 个任务，按依赖顺序排列：

1. 后端项目脚手架 — 基础框架
2. 数据库模型 + pgvector — 存储层
3. 文档处理 Pipeline — 知识入库
4. RAG Retriever — 检索抽象
5. Agent Tools — 工具函数
6. LangGraph Agent — 推理编排
7. API 路由 — 接口层
8. Docker Compose — 部署
9. 前端聊天 — 用户交互
10. 前端管理 — 文档管理
