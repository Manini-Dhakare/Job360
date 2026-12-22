"""Bulk Apify job ingestion script (Naukri + LinkedIn) with fresh keywords.

Run from `backend/`:
    .\\.venv\\Scripts\\python.exe -u scripts\\bulk_apify_sync.py --naukri 8000 --linkedin 1500

Pre-loads existing deduplication hashes, disables SQL echo for fast batch
inserts, and uses separate per-keyword caps so LinkedIn (50/kw) stays reliable.
"""
import argparse
import asyncio
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Set

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings
from app.modules.jobs.aggregators import (
    fetch_apify_linkedin_jobs,
    fetch_apify_naukri_jobs,
)
from app.modules.jobs.models import Company, Job, JobSource
from app.modules.jobs.service import make_dedup_hash

# Fresh unused keywords (skipping the first 12 already pulled in the previous run)
FRESH_KEYWORDS: List[str] = [
    "power bi",
    "tableau",
    "snowflake",
    "databricks",
    "oracle developer",
    "sap consultant",
    "salesforce developer",
    "servicenow",
    "workday consultant",
    "automation testing",
    "selenium",
    "embedded engineer",
    "vlsi engineer",
    "network engineer",
    "system administrator",
    "database administrator",
    "site reliability engineer",
    "solutions architect",
    "technical support",
    "customer service",
    "bpo executive",
    "operations manager",
    "supply chain",
    "accountant",
    "chartered accountant",
    "procurement",
    "logistics",
    "fresher",
    "intern",
    "sales manager",
    "marketing manager",
    "hr manager",
    "business development",
    "content writer",
    "graphic designer",
    "mechanical engineer",
    "electrical engineer",
    "civil engineer",
]


async def _batch_insert(
    SessionLocal: async_sessionmaker[AsyncSession],
    items: List[Dict[str, Any]],
    seen_hashes: Set[str],
    company_cache: Dict[str, Any],
    source_cache: Dict[str, Any],
) -> int:
    if not items:
        return 0
    to_add: List[Job] = []
    new_companies: Dict[str, Company] = {}
    new_sources: Dict[str, JobSource] = {}

    for item in items:
        title = (item.get("title") or "").strip()
        loc = (item.get("location") or "India").strip()
        company_name = (item.get("company") or "Company").strip()[:255]
        source_name = (item.get("source_name") or "API").strip()[:100]
        if not title:
            continue
        d_hash = make_dedup_hash(company_name, title, loc)
        if d_hash in seen_hashes:
            continue
        seen_hashes.add(d_hash)

        cid = company_cache.get(company_name)
        if cid is None and company_name not in new_companies:
            new_companies[company_name] = Company(name=company_name)
        sid = source_cache.get(source_name)
        if sid is None and source_name not in new_sources:
            new_sources[source_name] = JobSource(
                source_name=source_name,
                source_type=item.get("source_type", "API"),
                is_active=True,
            )

        to_add.append(
            Job(
                company_id=cid,
                source_id=sid,
                title=title[:255],
                company_name=company_name,
                description=(item.get("description") or title),
                location=loc[:255],
                is_remote=bool(item.get("is_remote")),
                min_yoe=2,
                salary_min=item.get("salary_min"),
                salary_max=item.get("salary_max"),
                source_url=(item.get("source_url") or "")[:1000],
                source_platform=source_name,
                deduplication_hash=d_hash,
                status="ACTIVE",
                posted_at=item.get("posted_at") or datetime.utcnow(),
                synced_at=datetime.utcnow(),
            )
        )

    if not to_add:
        return 0

    async with SessionLocal() as db:
        if new_companies:
            existing_rows = (
                await db.execute(select(Company).where(Company.name.in_(list(new_companies.keys()))))
            ).scalars().all()
            for ec in existing_rows:
                company_cache[ec.name] = ec.company_id
                new_companies.pop(ec.name, None)
            if new_companies:
                db.add_all(list(new_companies.values()))
        if new_sources:
            db.add_all(list(new_sources.values()))
        if new_companies or new_sources:
            await db.flush()
            for cname, cobj in new_companies.items():
                company_cache[cname] = cobj.company_id
            for sname, sobj in new_sources.items():
                source_cache[sname] = sobj.source_id
            for job_obj in to_add:
                if job_obj.company_id is None:
                    job_obj.company_id = company_cache.get(job_obj.company_name)
                if job_obj.source_id is None:
                    job_obj.source_id = source_cache.get(job_obj.source_platform)
        db.add_all(to_add)
        await db.commit()

    return len(to_add)


async def run_bulk_sync(
    naukri_target: int,
    linkedin_target: int,
    naukri_per_kw: int,
    linkedin_per_kw: int,
) -> None:
    token = settings.APIFY_API_TOKEN.strip()
    if not token:
        raise RuntimeError("APIFY_API_TOKEN is missing in backend/.env")

    engine = create_async_engine(settings.DATABASE_URL, echo=False, future=True)
    SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    company_cache: Dict[str, Any] = {}
    source_cache: Dict[str, Any] = {}
    seen_hashes: Set[str] = set()

    async with SessionLocal() as db:
        seen_hashes.update((await db.execute(select(Job.deduplication_hash))).scalars().all())
        for c in (await db.execute(select(Company))).scalars().all():
            company_cache[c.name] = c.company_id
        for s in (await db.execute(select(JobSource))).scalars().all():
            source_cache[s.source_name] = s.source_id

    print(f"Starting Apify bulk sync | existing_jobs={len(seen_hashes)} | naukri_target={naukri_target} | linkedin_target={linkedin_target}")

    naukri_added = 0
    linkedin_added = 0

    async with httpx.AsyncClient(timeout=180.0, follow_redirects=True) as client:
        if naukri_target > 0:
            print(f"[Naukri] Up to {naukri_per_kw}/keyword (fresh keywords)")
            for kw in FRESH_KEYWORDS:
                if naukri_added >= naukri_target:
                    break
                batch_limit = min(naukri_per_kw, naukri_target - naukri_added)
                jobs = await fetch_apify_naukri_jobs(
                    client,
                    query=kw,
                    api_token=token,
                    actor_id=settings.APIFY_NAUKRI_ACTOR_ID or "blackfalcondata~naukri-jobs-feed",
                    max_results=batch_limit,
                )
                added = await _batch_insert(SessionLocal, jobs, seen_hashes, company_cache, source_cache)
                naukri_added += added
                print(f"  [Naukri] '{kw}' -> fetched={len(jobs)}, inserted={added}, total_added={naukri_added}")

        if linkedin_target > 0:
            print(f"[LinkedIn] Up to {linkedin_per_kw}/keyword (fresh keywords)")
            for kw in FRESH_KEYWORDS:
                if linkedin_added >= linkedin_target:
                    break
                batch_limit = min(linkedin_per_kw, linkedin_target - linkedin_added)
                jobs = await fetch_apify_linkedin_jobs(
                    client,
                    query=kw,
                    api_token=token,
                    actor_id=settings.APIFY_LINKEDIN_ACTOR_ID or "valig~linkedin-jobs-scraper",
                    limit=batch_limit,
                )
                added = await _batch_insert(SessionLocal, jobs, seen_hashes, company_cache, source_cache)
                linkedin_added += added
                print(f"  [LinkedIn] '{kw}' -> fetched={len(jobs)}, inserted={added}, total_added={linkedin_added}")

    await engine.dispose()
    print(f"\nDONE -> Inserted Naukri={naukri_added}, LinkedIn={linkedin_added}, Total={naukri_added + linkedin_added}, DB Total={len(seen_hashes)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Bulk sync fresh Naukri + LinkedIn jobs from Apify")
    parser.add_argument("--naukri", type=int, default=8000, help="Target Naukri jobs to insert")
    parser.add_argument("--linkedin", type=int, default=1500, help="Target LinkedIn jobs to insert")
    parser.add_argument("--naukri-per-kw", type=int, default=400, help="Max Naukri jobs per keyword")
    parser.add_argument("--linkedin-per-kw", type=int, default=50, help="Max LinkedIn jobs per keyword")
    args = parser.parse_args()
    asyncio.run(run_bulk_sync(args.naukri, args.linkedin, args.naukri_per_kw, args.linkedin_per_kw))


if __name__ == "__main__":
    main()
