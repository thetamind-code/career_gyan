import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .db import db_session
from .migrate import apply as migrate
from .routers import analysis, auth, config, connectors, contents, ingest, processing
from .seed import seed_all

log = logging.getLogger("instaveda")


@asynccontextmanager
async def lifespan(app: FastAPI):
    migrate()                          # applies any new migrations/*.sql, once each
    with db_session() as db:
        seed_all(db)
        db.run("UPDATE ingest_batches SET status='failed', message='Interrupted (server restarted during the run)' "
               "WHERE status IN ('queued','running') AND created_at < (NOW() - INTERVAL 2 HOUR)")
    sched = None
    if settings.env == "production":
        from .scheduler import start
        sched = start()
    yield
    if sched:
        sched.shutdown(wait=False)


app = FastAPI(title="Instaveda API", lifespan=lifespan,
              docs_url=None if settings.env == "production" else "/docs", redoc_url=None)
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
                   allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def security_headers(request, call_next):
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return resp


@app.get("/api/health")
def health():
    return {"ok": True}


for r in (auth.router, ingest.router, contents.router, analysis.router, config.router, connectors.router, processing.router):
    app.include_router(r)

Path(settings.upload_dir).mkdir(parents=True, exist_ok=True)
