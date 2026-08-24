from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text as sa_text

from app.api.agent_bridge import router as agent_bridge_router
from app.api.analytics import router as analytics_router
from app.api.chat import router as chat_router
from app.api.documents import router as documents_router
from app.api.drawings import router as drawings_router
from app.api.groups import router as groups_router
from app.api.hitl_admin import router as hitl_admin_router
from app.api.organizations import router as organizations_router
from app.api.windchill_sync import router as windchill_router
from app.auth.password import router as password_auth_router
from app.auth.router import router as auth_router, init_auth
from app.auth.wecom import router as wecom_router
from app.config import settings
from app.db.approval_models import init_approval_db
from app.db.drawing_models import init_drawing_db, migrate_drawing_db
from app.db.models import init_db
from app.db.vector_store import init_vector_store
from app.hitl.wecom_callback import router as hitl_wecom_router
from app.log import setup_logging

setup_logging()

app = FastAPI(title="KnowAgent · 知行 API")

origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Must add SessionMiddleware before app starts (not in startup event)
init_auth(app)

app.include_router(agent_bridge_router)
app.include_router(analytics_router, prefix="/api")
app.include_router(chat_router, prefix="/api")
app.include_router(documents_router, prefix="/api")
app.include_router(drawings_router, prefix="/api")
app.include_router(groups_router, prefix="/api")
app.include_router(organizations_router, prefix="/api")
app.include_router(windchill_router, prefix="/api")
# password routes must come before OIDC routes so /me returns full user info
app.include_router(password_auth_router, prefix="/api/auth")
app.include_router(auth_router, prefix="/api/auth")
app.include_router(wecom_router, prefix="/api/auth/wecom")
# HITL Web 路由
app.include_router(hitl_wecom_router)
app.include_router(hitl_admin_router)


@app.get("/health")
async def health():
    from app.db.models import SessionLocal
    db_ok = False
    try:
        s = SessionLocal()
        s.execute(sa_text("SELECT 1"))
        s.close()
        db_ok = True
    except Exception:
        pass
    return {"status": "ok" if db_ok else "degraded", "database": "connected" if db_ok else "unreachable"}


@app.on_event("startup")
async def startup():
    init_db()
    init_approval_db()
    from app.harness.events import init_audit_db
    init_audit_db()
    init_vector_store()
    init_drawing_db()
    migrate_drawing_db()
    # Embedding model is lazy-loaded on first search to avoid OOM with multiple workers
