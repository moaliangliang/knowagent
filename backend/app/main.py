from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.chat import router as chat_router
from app.api.documents import router as documents_router
from app.api.drawings import router as drawings_router
from app.auth.router import router as auth_router, init_auth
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

# Must add SessionMiddleware before app starts (not in startup event)
init_auth(app)

app.include_router(chat_router, prefix="/api")
app.include_router(documents_router, prefix="/api")
app.include_router(drawings_router, prefix="/api")
app.include_router(auth_router, prefix="/api/auth")


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.on_event("startup")
async def startup():
    init_db()
    init_vector_store()
    from app.db.drawing_models import init_drawing_db
    init_drawing_db()
