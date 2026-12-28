"""Copy companies, job_sources, and jobs from a local SQLite DB into PostgreSQL.

Safe for team merging: uses INSERT ... ON CONFLICT DO NOTHING so existing rows
are never overwritten and duplicate jobs (same deduplication_hash) are skipped.

Usage (from `backend/`):
    $env:PROD_DATABASE_URL="postgresql://USER:PASS@HOST.render.com/DB"
    .\\.venv\\Scripts\\python.exe -u scripts\\copy_jobs_to_postgres.py
"""
import argparse
import asyncio
import os
import sqlite3
import sys
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings
from app.modules.jobs.models import Company, Job, JobSource


def _normalize_pg_url(url: str) -> str:
    clean = url.strip()
    if clean.startswith("postgres://"):
        clean = "postgresql+asyncpg://" + clean[len("postgres://") :]
    elif clean.startswith("postgresql://"):
        clean = "postgresql+asyncpg://" + clean[len("postgresql://") :]
    if "sslmode=" in clean:
        clean = clean.replace("sslmode=", "ssl=")
    if "render.com" in clean and "ssl=" not in clean:
        clean += ("&" if "?" in clean else "?") + "ssl=require"
    return clean


def _resolve_sqlite_path(explicit_path: Optional[str]) -> Path:
    if explicit_path:
        return Path(explicit_path).resolve()
    raw = settings.DATABASE_URL
    if raw.startswith("sqlite+aiosqlite:///"):
        return Path(raw[len("sqlite+aiosqlite:///") :]).resolve()
    if raw.startswith("sqlite:///"):
        return Path(raw[len("sqlite:///") :]).resolve()
    return (Path(__file__).resolve().parents[1] / "job360_local.db").resolve()


def _parse_dt(val: Any) -> Optional[datetime]:
    if not val:
        return None
    if isinstance(val, datetime):
        return val
    try:
        return datetime.fromisoformat(str(val).replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


def _to_uuid(val: Any) -> Optional[uuid.UUID]:
    if not val:
        return None
    if isinstance(val, uuid.UUID):
        return val
    try:
        return uuid.UUID(str(val))
    except ValueError:
        return None


async def copy_sqlite_to_postgres(sqlite_path: Path, pg_url: str, batch_size: int = 500) -> None:
    if not sqlite_path.exists():
        raise FileNotFoundError(f"SQLite DB not found: {sqlite_path}")

    async_pg_url = _normalize_pg_url(pg_url)
    print(f"Source SQLite: {sqlite_path}")
    print(f"Target Postgres host: {async_pg_url.split('@')[-1]}")

    conn = sqlite3.connect(str(sqlite_path))
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    companies = cur.execute("SELECT * FROM companies").fetchall()
    sources = cur.execute("SELECT * FROM job_sources").fetchall()
    total_src_jobs = cur.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
    print(f"Found in SQLite -> companies={len(companies)}, sources={len(sources)}, jobs={total_src_jobs}")

    engine = create_async_engine(async_pg_url, echo=False, future=True)
    SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    # 1. Copy companies (ON CONFLICT DO NOTHING on name) and build ID remap
    company_id_map: Dict[str, uuid.UUID] = {}
    async with SessionLocal() as db:
        for i in range(0, len(companies), batch_size):
            chunk = [
                {
                    "company_id": _to_uuid(r["company_id"]) or uuid.uuid4(),
                    "name": (r["name"] or "Company")[:255],
                    "domain": r["domain"],
                    "logo_url": r["logo_url"],
                    "industry": r["industry"],
                    "size_range": r["size_range"],
                }
                for r in companies[i : i + batch_size]
            ]
            stmt = pg_insert(Company).values(chunk).on_conflict_do_nothing(index_elements=["name"])
            await db.execute(stmt)
        await db.commit()

        pg_companies = (await db.execute(select(Company.name, Company.company_id))).all()
        name_to_pg_id = {name: cid for name, cid in pg_companies}
        for r in companies:
            old_id = str(r["company_id"])
            if r["name"] in name_to_pg_id:
                company_id_map[old_id] = name_to_pg_id[r["name"]]

    print(f"Companies synced (mapped {len(company_id_map)})")

    # 2. Copy job_sources and build ID remap by source_name
    source_id_map: Dict[str, uuid.UUID] = {}
    async with SessionLocal() as db:
        pg_sources = (await db.execute(select(JobSource.source_name, JobSource.source_id))).all()
        src_name_to_pg_id = {name: sid for name, sid in pg_sources}
        for r in sources:
            sname = r["source_name"]
            if sname not in src_name_to_pg_id:
                new_src = JobSource(
                    source_id=_to_uuid(r["source_id"]) or uuid.uuid4(),
                    source_name=sname[:100],
                    source_type=r["source_type"] or "API",
                    base_url=r["base_url"],
                    is_active=bool(r["is_active"]) if r["is_active"] is not None else True,
                )
                db.add(new_src)
                await db.flush()
                src_name_to_pg_id[sname] = new_src.source_id
            source_id_map[str(r["source_id"])] = src_name_to_pg_id[sname]
        await db.commit()

    print(f"Job sources synced (mapped {len(source_id_map)})")

    # 3. Copy jobs in batches (ON CONFLICT DO NOTHING on deduplication_hash)
    before_count = 0
    async with SessionLocal() as db:
        before_count = int((await db.execute(select(func.count(Job.job_id)))).scalar() or 0)

    offset = 0
    while True:
        rows = cur.execute("SELECT * FROM jobs LIMIT ? OFFSET ?", (batch_size, offset)).fetchall()
        if not rows:
            break
        batch_vals: List[Dict[str, Any]] = []
        for r in rows:
            old_cid = str(r["company_id"]) if r["company_id"] else ""
            old_sid = str(r["source_id"]) if r["source_id"] else ""
            batch_vals.append(
                {
                    "job_id": _to_uuid(r["job_id"]) or uuid.uuid4(),
                    "company_id": company_id_map.get(old_cid),
                    "source_id": source_id_map.get(old_sid),
                    "title": (r["title"] or "Untitled")[:255],
                    "company_name": r["company_name"][:255] if r["company_name"] else None,
                    "description": r["description"] or "",
                    "location": r["location"][:255] if r["location"] else None,
                    "is_remote": bool(r["is_remote"]),
                    "min_yoe": int(r["min_yoe"] or 0),
                    "salary_min": r["salary_min"],
                    "salary_max": r["salary_max"],
                    "source_url": (r["source_url"] or "")[:1000],
                    "source_platform": r["source_platform"][:100] if r["source_platform"] else None,
                    "embedding": None,
                    "deduplication_hash": r["deduplication_hash"],
                    "status": r["status"] or "ACTIVE",
                    "created_by_user_id": None,
                    "posted_at": _parse_dt(r["posted_at"]) or datetime.utcnow(),
                    "synced_at": _parse_dt(r["synced_at"]) or datetime.utcnow(),
                }
            )
        async with SessionLocal() as db:
            stmt = pg_insert(Job).values(batch_vals).on_conflict_do_nothing(index_elements=["deduplication_hash"])
            await db.execute(stmt)
            await db.commit()
        offset += len(rows)
        print(f"  Processed {offset}/{total_src_jobs} jobs...")

    async with SessionLocal() as db:
        after_count = int((await db.execute(select(func.count(Job.job_id)))).scalar() or 0)
        active_count = int(
            (await db.execute(text("SELECT COUNT(*) FROM jobs WHERE status='ACTIVE'"))).scalar() or 0
        )

    conn.close()
    await engine.dispose()
    print(f"\nDONE -> Added {after_count - before_count} new unique jobs | Total in Postgres: {after_count} (ACTIVE: {active_count})")


def main() -> None:
    parser = argparse.ArgumentParser(description="Copy SQLite jobs into PostgreSQL (no duplicates)")
    parser.add_argument("--sqlite", type=str, default=None, help="Path to source SQLite .db file")
    parser.add_argument("--target", type=str, default=None, help="Postgres URL (or set PROD_DATABASE_URL)")
    parser.add_argument("--batch-size", type=int, default=500, help="Batch size for inserts")
    args = parser.parse_args()

    pg_url = (args.target or os.getenv("PROD_DATABASE_URL", "")).strip()
    if not pg_url:
        raise RuntimeError("Pass --target <url> or set PROD_DATABASE_URL env var.")
    sqlite_path = _resolve_sqlite_path(args.sqlite)
    asyncio.run(copy_sqlite_to_postgres(sqlite_path, pg_url, args.batch_size))


if __name__ == "__main__":
    main()
