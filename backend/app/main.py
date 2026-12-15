"""
Job360 - AI-Powered Career Platform
FastAPI Application Entry Point & Core Middleware Configuration
"""
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.core.logging import setup_logging, logger
from app.common.responses import standard_error_response
from app.api.v1.router import api_v1_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifecycle events for backend services."""
    setup_logging()
    logger.info("Initializing Job360 backend application services...")
    if settings.AUTO_INIT_DB:
        try:
            from sqlalchemy import text
            from app.core.database import Base, engine
            # Ensure all ORM models are registered on Base.metadata
            import app.modules.auth.models  # noqa: F401
            import app.modules.profiles.models  # noqa: F401
            import app.modules.resumes.models  # noqa: F401
            import app.modules.jobs.models  # noqa: F401
            import app.modules.matching.models  # noqa: F401
            import app.modules.tracker.models  # noqa: F401
            import app.modules.agent.models  # noqa: F401
            import app.modules.interview.models  # noqa: F401
            import app.modules.mock_interview.models  # noqa: F401
            import app.modules.billing.models  # noqa: F401
            import app.modules.coaching.models  # noqa: F401
            import app.modules.assessments.attempt_models  # noqa: F401
            import app.modules.admin.models  # noqa: F401

            if engine.dialect.name == "postgresql":
                try:
                    async with engine.begin() as ext_conn:
                        await ext_conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
                except Exception as ext_exc:
                    logger.warning(f"Could not auto-create pgvector extension: {ext_exc}")

            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
                if engine.dialect.name == "sqlite":
                    user_cols = {
                        row[1]
                        for row in (await conn.execute(text("PRAGMA table_info(users)"))).fetchall()
                    }
                    if "student_reg_id" not in user_cols:
                        await conn.execute(
                            text("ALTER TABLE users ADD COLUMN student_reg_id VARCHAR(30)")
                        )
                        await conn.execute(
                            text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_student_reg_id ON users (student_reg_id)")
                        )
                    app_cols = {
                        row[1]
                        for row in (await conn.execute(text("PRAGMA table_info(applications)"))).fetchall()
                    }
                    if "kanban_order" not in app_cols:
                        await conn.execute(
                            text("ALTER TABLE applications ADD COLUMN kanban_order INTEGER NOT NULL DEFAULT 0")
                        )
                    if "interview_date" not in app_cols:
                        await conn.execute(
                            text("ALTER TABLE applications ADD COLUMN interview_date DATETIME")
                        )
                    prof_cols = {
                        row[1]
                        for row in (await conn.execute(text("PRAGMA table_info(profiles)"))).fetchall()
                    }
                    for col_name, col_def in (
                        ("full_name", "VARCHAR(255)"),
                        ("phone", "VARCHAR(50)"),
                        ("linkedin_url", "VARCHAR(500)"),
                        ("skills", "JSON"),
                        ("equal_employment", "JSON"),
                        ("privacy_policy_accepted", "BOOLEAN NOT NULL DEFAULT 0"),
                        ("privacy_policy_accepted_at", "DATETIME"),
                        ("employer_discoverable", "BOOLEAN NOT NULL DEFAULT 0"),
                    ):
                        if col_name not in prof_cols:
                            await conn.execute(
                                text(f"ALTER TABLE profiles ADD COLUMN {col_name} {col_def}")
                            )
                    coach_cols = {
                        row[1]
                        for row in (await conn.execute(text("PRAGMA table_info(coaching_sessions)"))).fetchall()
                    }
                    if "title" not in coach_cols:
                        await conn.execute(
                            text("ALTER TABLE coaching_sessions ADD COLUMN title VARCHAR(160)")
                        )
                    outreach_cols = {
                        row[1]
                        for row in (await conn.execute(text("PRAGMA table_info(outreach_logs)"))).fetchall()
                    }
                    for col_name, col_def in (
                        ("contact_id", "VARCHAR(36)"),
                        ("job_id", "VARCHAR(36)"),
                        ("recipient_designation", "VARCHAR(255)"),
                        ("recipient_category", "VARCHAR(60)"),
                        ("recipient_linkedin", "VARCHAR(500)"),
                        ("variation", "VARCHAR(40)"),
                        ("follow_up_days", "INTEGER"),
                    ):
                        if col_name not in outreach_cols:
                            await conn.execute(
                                text(f"ALTER TABLE outreach_logs ADD COLUMN {col_name} {col_def}")
                            )
                    user_cols = {
                        row[1]
                        for row in (await conn.execute(text("PRAGMA table_info(users)"))).fetchall()
                    }
                    if "token_version" not in user_cols:
                        await conn.execute(
                            text("ALTER TABLE users ADD COLUMN token_version INTEGER NOT NULL DEFAULT 1")
                        )
                    job_cols = {
                        row[1]
                        for row in (await conn.execute(text("PRAGMA table_info(jobs)"))).fetchall()
                    }
                    if "created_by_user_id" not in job_cols:
                        await conn.execute(
                            text("ALTER TABLE jobs ADD COLUMN created_by_user_id VARCHAR(36)")
                        )
                elif engine.dialect.name == "postgresql":
                    await conn.execute(
                        text("ALTER TABLE users ADD COLUMN IF NOT EXISTS student_reg_id VARCHAR(30)")
                    )
                    await conn.execute(
                        text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_student_reg_id ON users (student_reg_id)")
                    )
                    await conn.execute(
                        text("ALTER TABLE coaching_sessions ADD COLUMN IF NOT EXISTS title VARCHAR(160)")
                    )
                    await conn.execute(
                        text("ALTER TABLE users ADD COLUMN IF NOT EXISTS token_version INTEGER NOT NULL DEFAULT 1")
                    )
                    await conn.execute(
                        text("ALTER TABLE jobs ADD COLUMN IF NOT EXISTS created_by_user_id UUID")
                    )
            logger.info("Database schema verified/initialized.")
        except Exception as exc:
            logger.warning(f"Database auto-init skipped (is PostgreSQL running?): {exc}")
    yield
    logger.info("Shutting down Job360 backend application services...")


_expose_api_docs = not (
    settings.ENVIRONMENT.strip().lower() == "production" and not settings.DEBUG
)

app = FastAPI(
    title=settings.PROJECT_NAME,
    version="1.0.0",
    description="Enterprise AI-Powered Job Search and Career Assistance Platform",
    lifespan=lifespan,
    docs_url="/docs" if _expose_api_docs else None,
    redoc_url="/redoc" if _expose_api_docs else None,
    openapi_url="/api/openapi.json" if _expose_api_docs else None,
)

# CORS Middleware Configuration (credentials allowed per specification)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip().rstrip("/")
        for origin in settings.ALLOWED_ORIGINS.split(",")
        if origin.strip()
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_middleware(GZipMiddleware, minimum_size=1024)

# Mount API V1 Modular Routes
app.include_router(api_v1_router, prefix=settings.API_V1_STR)


@app.get("/healthz", tags=["System Telemetry"])
async def health_check():
    """Liveness probe endpoint."""
    return {"status": "ok", "service": settings.PROJECT_NAME}


@app.get("/readyz", tags=["System Telemetry"])
async def readiness_check():
    """Readiness probe endpoint for container orchestrators."""
    return {"status": "ready", "service": settings.PROJECT_NAME}


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    """Format HTTPException using Section 9.1 standard error envelope."""
    return JSONResponse(
        status_code=exc.status_code,
        content=standard_error_response(
            code=f"HTTP_{exc.status_code}",
            message=str(exc.detail),
            details={"path": request.url.path},
        ),
    )


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Global exception handler adhering to Section 9.1 JSON Error Envelope."""
    logger.error(f"Unhandled exception on {request.method} {request.url.path}: {str(exc)}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content=standard_error_response(
            code="INTERNAL_SERVER_ERROR",
            message="An unexpected server error occurred.",
            details={"path": request.url.path},
        ),
    )
