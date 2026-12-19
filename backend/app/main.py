import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.config import get_settings
from app.db import session_factory
from app.routers import auth, jobs

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    if s.is_prod and s.secret_key == "dev-only-secret-change-me-in-production-0000":
        raise RuntimeError("HIRELENS_SECRET_KEY must be set in production")
    if s.run_worker_in_process:
        from app import worker

        worker.start_in_background()
    yield
    if s.run_worker_in_process:
        from app import worker

        worker.stop()


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(title="HireLens API", version="0.1.0", lifespan=lifespan,
                  docs_url=None if s.is_prod else "/api/docs", openapi_url=None if s.is_prod else "/api/openapi.json")
    origins = [o.strip() for o in s.cors_origins.split(",") if o.strip()]
    if origins:
        app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=False,
                           allow_methods=["*"], allow_headers=["*"], expose_headers=["Content-Disposition"])

    @app.get("/api/health")
    def health():
        db = session_factory()()
        try:
            db.execute(text("select 1"))
            return {"status": "ok"}
        finally:
            db.close()

    app.include_router(auth.router)
    app.include_router(auth.me_router)
    app.include_router(jobs.router)
    return app


app = create_app()
