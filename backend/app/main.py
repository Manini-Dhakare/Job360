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
                    privacy_cols = {
                        row[1]
                        for row in (await conn.execute(text("PRAGMA table_info(candidate_privacy)"))).fetchall()
                    }
                    for col_name, col_def in (
                        ("allow_resume_view", "BOOLEAN NOT NULL DEFAULT 1"),
                        ("allow_contact_unlock", "BOOLEAN NOT NULL DEFAULT 0"),
                    ):
                        if col_name not in privacy_cols:
                            await conn.execute(
                                text(f"ALTER TABLE candidate_privacy ADD COLUMN {col_name} {col_def}")
                            )
                    sync_cols = {
                        row[1]
                        for row in (await conn.execute(text("PRAGMA table_info(lwd_sync_logs)"))).fetchall()
                    }
                    for col_name, col_def in (
                        ("direction", "VARCHAR(30) NOT NULL DEFAULT 'CANDIDATE_PUSH'"),
                        ("error_summary", "VARCHAR(500)"),
                    ):
                        if col_name not in sync_cols:
                            await conn.execute(
                                text(f"ALTER TABLE lwd_sync_logs ADD COLUMN {col_name} {col_def}")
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
                    await conn.execute(
                        text("ALTER TABLE candidate_privacy ADD COLUMN IF NOT EXISTS allow_resume_view BOOLEAN NOT NULL DEFAULT TRUE")
                    )
                    await conn.execute(
                        text("ALTER TABLE candidate_privacy ADD COLUMN IF NOT EXISTS allow_contact_unlock BOOLEAN NOT NULL DEFAULT FALSE")
                    )
                    await conn.execute(
                        text("ALTER TABLE profiles ADD COLUMN IF NOT EXISTS privacy_policy_accepted BOOLEAN NOT NULL DEFAULT FALSE")
                    )
                    await conn.execute(
                        text("ALTER TABLE profiles ADD COLUMN IF NOT EXISTS privacy_policy_accepted_at TIMESTAMP")
                    )
                    await conn.execute(
                        text("ALTER TABLE profiles ADD COLUMN IF NOT EXISTS employer_discoverable BOOLEAN NOT NULL DEFAULT FALSE")
                    )
                    await conn.execute(
                        text("ALTER TABLE profiles ALTER COLUMN target_role TYPE VARCHAR(500)")
                    )
                    await conn.execute(
                        text("UPDATE subscription_plans SET price_inr = 199 WHERE slug = 'starter'")
                    )
                    await conn.execute(
                        text("UPDATE subscription_plans SET price_inr = 499 WHERE slug = 'pro'")
                    )
                    await conn.execute(
                        text("UPDATE subscription_plans SET price_inr = 999 WHERE slug = 'executive'")
                    )
                    await conn.execute(
                        text("ALTER TABLE lwd_sync_logs ADD COLUMN IF NOT EXISTS direction VARCHAR(30) NOT NULL DEFAULT 'CANDIDATE_PUSH'")
                    )
                    await conn.execute(
                        text("ALTER TABLE lwd_sync_logs ADD COLUMN IF NOT EXISTS error_summary VARCHAR(500)")
                    )
            # Seed default admin + subscription plans if empty
            try:
                import os
                from app.core.database import AsyncSessionLocal
                from app.core.security import get_password_hash
                from app.modules.auth.models import User
                from app.modules.billing.models import Credit, SubscriptionPlan
                from app.modules.profiles.models import Profile
                from sqlalchemy import select, func

                async with AsyncSessionLocal() as seed_db:
                    default_email = os.getenv("DEFAULT_ADMIN_EMAIL", "admin@job360.in").strip().lower()
                    default_pass = os.getenv("DEFAULT_ADMIN_PASSWORD", "Admin@123456")
                    existing_admin = (
                        await seed_db.execute(select(User).where(User.email == default_email))
                    ).scalar_one_or_none()
                    if existing_admin is None:
                        admin_user = User(
                            email=default_email,
                            password_hash=get_password_hash(default_pass),
                            role="ADMIN",
                            status="ACTIVE",
                        )
                        seed_db.add(admin_user)
                        await seed_db.flush()
                        seed_db.add(Profile(user_id=admin_user.user_id, full_name="Master Admin", headline="Master Admin"))
                        seed_db.add(Credit(user_id=admin_user.user_id, balance=5, lifetime_granted=5, lifetime_consumed=0))
                        await seed_db.commit()
                    elif existing_admin.role != "ADMIN" or existing_admin.status != "ACTIVE":
                        existing_admin.role = "ADMIN"
                        existing_admin.status = "ACTIVE"
                        await seed_db.commit()

                    existing_count = (
                        await seed_db.execute(select(func.count(SubscriptionPlan.plan_id)))
                    ).scalar() or 0
                    if existing_count == 0:
                        seed_db.add_all(
                            [
                                SubscriptionPlan(
                                    name="Free",
                                    slug="free",
                                    price_inr=0,
                                    duration_label="forever",
                                    duration_days=0,
                                    discount_pct=0,
                                    credits_quota=5,
                                    ats_limit=3,
                                    resume_limit=1,
                                    job_alerts="Off",
                                    features=[
                                        "5 Free AI Credits",
                                        "3 ATS Score Checks",
                                        "1 Resume Upload Slot",
                                        "Basic Job Explore & Tracker",
                                    ],
                                    is_popular=False,
                                    is_active=True,
                                ),
                                SubscriptionPlan(
                                    name="Basic",
                                    slug="basic",
                                    price_inr=299,
                                    duration_label="month",
                                    duration_days=30,
                                    discount_pct=0,
                                    credits_quota=40,
                                    ats_limit=25,
                                    resume_limit=5,
                                    job_alerts="Daily",
                                    features=[
                                        "40 AI Credits / month",
                                        "25 ATS Score Checks",
                                        "5 Resume Upload Slots",
                                        "Daily Job Alerts",
                                        "AI Cover Letter Generator",
                                    ],
                                    is_popular=False,
                                    is_active=True,
                                ),
                                SubscriptionPlan(
                                    name="Premium",
                                    slug="premium",
                                    price_inr=799,
                                    duration_label="quarter",
                                    duration_days=90,
                                    discount_pct=20,
                                    credits_quota=150,
                                    ats_limit=100,
                                    resume_limit=15,
                                    job_alerts="Instant",
                                    features=[
                                        "150 AI Credits / quarter",
                                        "100 ATS Score Checks",
                                        "15 Resume Upload Slots",
                                        "Instant Job Alerts",
                                        "2-Panel AI Resume Customizer",
                                        "Priority Support",
                                    ],
                                    is_popular=True,
                                    is_active=True,
                                ),
                                SubscriptionPlan(
                                    name="Pro",
                                    slug="pro",
                                    price_inr=2499,
                                    duration_label="year",
                                    duration_days=365,
                                    discount_pct=25,
                                    credits_quota=600,
                                    ats_limit=-1,
                                    resume_limit=-1,
                                    job_alerts="Instant",
                                    features=[
                                        "600 AI Credits / year",
                                        "Unlimited ATS Score Checks",
                                        "Unlimited Resume Slots",
                                        "Instant Job Alerts",
                                        "AI Mock Interview Studio",
                                        "Autonomous Job Scout Agent",
                                    ],
                                    is_popular=False,
                                    is_active=True,
                                ),
                            ]
                        )
                        await seed_db.commit()
            except Exception as seed_exc:
                logger.warning(f"Subscription plan seeding skipped: {seed_exc}")
            logger.info("Database schema verified/initialized.")
        except Exception as exc:
            logger.warning(f"Database auto-init skipped (is PostgreSQL running?): {exc}")

    import asyncio
    import sys

    auto_sync_task = None
    is_test_runtime = (
        "pytest" in sys.modules
        or (settings.ENVIRONMENT or "").strip().lower() == "test"
    )
    if settings.AUTO_JOB_SYNC_ENABLED and not is_test_runtime:
        interval_sec = max(300, int(settings.AUTO_JOB_SYNC_INTERVAL_MINUTES) * 60)

        async def _background_live_job_sync_loop() -> None:
            from app.core.database import AsyncSessionLocal
            from app.modules.jobs.service import JobService

            while True:
                try:
                    await asyncio.sleep(interval_sec)
                    async with AsyncSessionLocal() as sync_db:
                        jh_stats = await JobService.sync_external_sources_detailed(
                            sync_db, query="", source_filter="JobHai", verify_limit=15
                        )
                        wi_stats = await JobService.sync_external_sources_detailed(
                            sync_db, query="", source_filter="WorkIndia", verify_limit=40
                        )
                        logger.info(
                            "Auto live sync cycle complete | "
                            f"JobHai(+{jh_stats['inserted']}/~{jh_stats.get('updated', 0)}/-{jh_stats['removed']}) "
                            f"WorkIndia(+{wi_stats['inserted']}/~{wi_stats.get('updated', 0)}/-{wi_stats['removed']})"
                        )
                except asyncio.CancelledError:
                    break
                except Exception as exc:
                    logger.warning(f"Background live job sync cycle error: {exc}")

        auto_sync_task = asyncio.create_task(_background_live_job_sync_loop())

    yield
    logger.info("Shutting down Job360 backend application services...")
    if auto_sync_task is not None:
        auto_sync_task.cancel()
        try:
            await auto_sync_task
        except asyncio.CancelledError:
            pass
    try:
        from app.ai.groq_client import close_http_client
        await close_http_client()
    except Exception:
        pass
    try:
        from app.core.redis import redis_client
        await redis_client.aclose()
    except Exception:
        pass
    try:
        from app.core.database import engine
        await engine.dispose()
    except Exception:
        pass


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
    """Readiness probe verifying active database connectivity."""
    from sqlalchemy import text
    from app.core.database import engine

    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception as exc:
        logger.warning(f"Readiness check failed: {exc}")
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "service": settings.PROJECT_NAME},
        )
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
