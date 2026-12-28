"""Bulk Naukri job ingestion via ReefAPI (1 credit = 20 jobs, 1000 free credits = 20k jobs).

Run from `backend/`:
    .\\.venv\\Scripts\\python.exe -u scripts\\bulk_reefapi_naukri.py --target 20000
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
from app.modules.jobs.aggregators import fetch_reefapi_naukri_jobs
from app.modules.jobs.models import Company, Job, JobSource
from app.modules.jobs.service import make_dedup_hash

KEYWORDS: List[str] = [
    "software engineer",
    "python developer",
    "java developer",
    "full stack developer",
    "react developer",
    "node js",
    "data engineer",
    "data scientist",
    "data analyst",
    "machine learning",
    "ai engineer",
    "devops engineer",
    "cloud engineer",
    "cyber security",
    "qa engineer",
    "product manager",
    "business analyst",
    "ui ux designer",
    "android developer",
    "ios developer",
    "sales executive",
    "digital marketing",
    "financial analyst",
    "hr executive",
    "operations manager",
    "supply chain",
    "accountant",
    "chartered accountant",
    "mechanical engineer",
    "electrical engineer",
    "civil engineer",
    "pharmacist",
    "staff nurse",
    "doctor",
    "teacher",
    "graphic designer",
    "content writer",
    "customer service",
    "bpo",
    "fresher",
    "intern",
    "sap",
    "salesforce",
    "power bi",
    "tableau",
    "sql developer",
    "oracle",
    "embedded engineer",
    "network engineer",
    "system administrator",
]

LOCATIONS: List[str] = [
    "India",
    "Bengaluru",
    "Hyderabad",
    "Pune",
    "Mumbai",
    "Chennai",
    "Gurugram",
    "Noida",
    "Delhi",
    "Kolkata",
    "Ahmedabad",
    "Jaipur",
    "Kochi",
    "Chandigarh",
    "Indore",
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
        source_name = (item.get("source_name") or "Naukri").strip()[:100]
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
        batch_hashes = [j.deduplication_hash for j in to_add]
        already = set(
            (await db.execute(select(Job.deduplication_hash).where(Job.deduplication_hash.in_(batch_hashes)))).scalars().all()
        )
        if already:
            to_add = [j for j in to_add if j.deduplication_hash not in already]
        if not to_add:
            return 0
        if new_companies:
            existing_c = (
                await db.execute(select(Company).where(Company.name.in_(list(new_companies.keys()))))
            ).scalars().all()
            for ec in existing_c:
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


async def run_bulk_reefapi(target_added: int, pages_per_kw: int) -> None:
    api_key = settings.REEFAPI_KEY.strip()
    if not api_key:
        raise RuntimeError("REEFAPI_KEY is missing in backend/.env")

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

    print(f"Starting ReefAPI Naukri bulk sync | existing_jobs={len(seen_hashes)} | target_added={target_added}")

    total_added = 0
    total_fetched = 0

    async with httpx.AsyncClient(timeout=25.0, follow_redirects=True) as client:
        for loc in LOCATIONS:
            if total_added >= target_added:
                break
            for kw in KEYWORDS:
                if total_added >= target_added:
                    break
                jobs = await fetch_reefapi_naukri_jobs(
                    client,
                    query=kw,
                    api_key=api_key,
                    location=loc,
                    max_pages=pages_per_kw,
                )
                if not jobs:
                    continue
                total_fetched += len(jobs)
                added = await _batch_insert(SessionLocal, jobs, seen_hashes, company_cache, source_cache)
                total_added += added
                print(
                    f"  [{loc}] '{kw}' -> fetched={len(jobs)}, inserted={added} | total_added={total_added} | db_total={len(seen_hashes)}"
                )
                if total_fetched >= 20000:
                    break
            if total_fetched >= 20000:
                break

    await engine.dispose()
    print(f"\nDONE -> Fetched={total_fetched}, Inserted={total_added}, DB Total={len(seen_hashes)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Bulk sync Naukri jobs via ReefAPI")
    parser.add_argument("--target", type=int, default=20000, help="Target new jobs to insert")
    parser.add_argument("--pages", type=int, default=5, help="Pages per (keyword, location) = 20*pages jobs")
    args = parser.parse_args()
    asyncio.run(run_bulk_reefapi(args.target, args.pages))


if __name__ == "__main__":
    main()
