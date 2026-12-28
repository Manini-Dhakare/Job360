"""Bulk free Careerjet v4 India job ingestion script.

Run from `backend/`:
    .\\.venv\\Scripts\\python.exe -u scripts\\bulk_careerjet_sync.py --target 50000

Pre-loads existing deduplication hashes and disables SQL echo for fast batch
inserts while staying polite to Careerjet's API rate limits.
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
    _DEFAULT_USER_AGENT,
    _normalize_location,
    is_india_job,
    parse_posted_at,
    strip_html,
)
from app.modules.jobs.models import Company, Job, JobSource
from app.modules.jobs.service import make_dedup_hash

KEYWORDS: List[str] = [
    "back office",
    "data entry",
    "office assistant",
    "admin executive",
    "bank",
    "banking",
    "relationship executive",
    "loan",
    "credit",
    "collections",
    "counsellor",
    "customer care",
    "voice process",
    "non voice",
    "international bpo",
    "chat support",
    "technical writer",
    "copywriter",
    "social media manager",
    "seo specialist",
    "performance marketing",
    "brand manager",
    "marketing manager",
    "sales coordinator",
    "territory manager",
    "business head",
    "operations coordinator",
    "dispatch",
    "inventory",
    "fleet",
    "driver",
    "delivery executive",
    "picker",
    "packer",
    "security guard",
    "housekeeping",
    "facility manager",
    "maintenance technician",
    "service engineer",
    "field engineer",
    "commissioning engineer",
    "design engineer",
    "cad engineer",
    "solidworks",
    "autocad",
    "structural engineer",
    "architectural",
    "interior",
    "lab technician",
    "microbiologist",
    "biotechnologist",
    "clinical research",
    "medical coder",
    "hospital",
    "physiotherapist",
    "dentist",
    "dietitian",
    "optometrist",
    "professor",
    "lecturer",
    "tutor",
    "school principal",
    "academic coordinator",
    "travel consultant",
    "cabin crew",
    "ground staff",
    "chef de partie",
    "sous chef",
    "restaurant manager",
    "front office",
    "steward",
    "bartender",
    "real estate",
    "property manager",
    "fashion designer",
    "merchandiser",
    "textile",
    "garment",
    "jewellery",
    "automobile",
    "welder",
    "fitter",
    "turner",
    "cnc operator",
    "plumber",
    "carpenter",
    "painter",
    "gardener",
    "agronomist",
    "agriculture",
    "journalist",
    "reporter",
    "photographer",
    "videographer",
    "audio engineer",
    "music",
    "fitness trainer",
    "yoga",
    "beautician",
    "salon",
]

LOCATIONS: List[str] = [
    "India",
    "Bengaluru",
    "Hyderabad",
    "Pune",
    "Mumbai",
    "Delhi",
    "Gurugram",
    "Noida",
    "Chennai",
    "Kolkata",
    "Ahmedabad",
    "Jaipur",
    "Kochi",
    "Coimbatore",
    "Indore",
    "Chandigarh",
    "Nagpur",
    "Surat",
    "Vadodara",
    "Thiruvananthapuram",
    "Lucknow",
    "Bhubaneswar",
    "Mysuru",
    "Visakhapatnam",
    "Navi Mumbai",
    "Thane",
    "Faridabad",
    "Ghaziabad",
    "Bhopal",
    "Patna",
]


async def _fetch_page(
    client: httpx.AsyncClient,
    keyword: str,
    location: str,
    page: int,
    api_key: str,
    locale_code: str,
    user_ip: str,
) -> tuple[List[Dict[str, Any]], int, bool]:
    """Return (jobs_list, total_hits, rate_limited)."""
    headers = {
        "content-type": "application/json",
        "Referer": "https://job360.ai/explore",
    }
    try:
        resp = await client.get(
            "https://search.api.careerjet.net/v4/query",
            params={
                "locale_code": locale_code or "en_IN",
                "keywords": keyword,
                "location": location,
                "sort": "date",
                "page": page,
                "page_size": 100,
                "user_ip": user_ip or "127.0.0.1",
                "user_agent": _DEFAULT_USER_AGENT,
            },
            auth=(api_key, ""),
            headers=headers,
        )
        if resp.status_code == 429:
            return [], 0, True
        if resp.status_code != 200:
            print(f"  [WARN] {resp.status_code} kw='{keyword}' loc='{location}' p={page}: {resp.text[:140]}")
            return [], 0, False
        data = resp.json()
        return data.get("jobs") or [], int(data.get("hits") or 0), False
    except Exception as exc:
        print(f"  [ERR] kw='{keyword}' loc='{location}' p={page}: {exc}")
        return [], 0, False


async def run_bulk_careerjet(target_total: int, max_pages: int, delay_sec: float) -> None:
    api_key = settings.CAREERJET_API_KEY.strip()
    if not api_key:
        raise RuntimeError("CAREERJET_API_KEY is missing in backend/.env")
    locale_code = (settings.CAREERJET_LOCALE or "en_IN").strip()
    user_ip = (settings.CAREERJET_USER_IP or "127.0.0.1").strip()

    # Quiet engine without SQL echo for fast bulk ingestion
    engine = create_async_engine(settings.DATABASE_URL, echo=False, future=True)
    SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    company_cache: Dict[str, Any] = {}
    seen_hashes: Set[str] = set()
    source_id = None

    async with SessionLocal() as db:
        existing_hashes = (await db.execute(select(Job.deduplication_hash))).scalars().all()
        seen_hashes.update(existing_hashes)

        existing_companies = (await db.execute(select(Company))).scalars().all()
        for c in existing_companies:
            company_cache[c.name] = c.company_id

        src = (
            await db.execute(select(JobSource).where(JobSource.source_name == "Careerjet India"))
        ).scalar_one_or_none()
        if not src:
            src = JobSource(source_name="Careerjet India", source_type="API", is_active=True)
            db.add(src)
            await db.commit()
            await db.refresh(src)
        source_id = src.source_id

    initial_count = len(seen_hashes)
    print(f"Starting Careerjet bulk sync | target_total_db={target_total} | existing_jobs={initial_count}")

    inserted_total = 0
    consecutive_429 = 0

    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
        for loc in LOCATIONS:
            if len(seen_hashes) >= target_total:
                break
            for kw in KEYWORDS:
                if len(seen_hashes) >= target_total:
                    break
                kw_inserted = 0
                for page in range(1, max_pages + 1):
                    if len(seen_hashes) >= target_total:
                        break
                    jobs, hits, rate_limited = await _fetch_page(
                        client, kw, loc, page, api_key, locale_code, user_ip
                    )
                    if rate_limited:
                        consecutive_429 += 1
                        wait = min(60, 5 * consecutive_429)
                        print(f"  [429] Rate limited; sleeping {wait}s...")
                        await asyncio.sleep(wait)
                        if consecutive_429 >= 5:
                            print("Stopping due to repeated 429 rate limits.")
                            await engine.dispose()
                            return
                        continue
                    consecutive_429 = 0
                    if not jobs:
                        break

                    to_add: List[Job] = []
                    new_companies: Dict[str, Company] = {}
                    for j in jobs:
                        if not isinstance(j, dict):
                            continue
                        raw_loc = (j.get("locations") or loc or "India").strip()
                        title = strip_html(j.get("title") or "").strip()
                        if not title:
                            continue
                        desc = strip_html(j.get("description") or title)
                        if not is_india_job(raw_loc, title, desc):
                            continue
                        norm_loc = _normalize_location(raw_loc)[:255]
                        company_name = (j.get("company") or "Company").strip()[:255]
                        d_hash = make_dedup_hash(company_name, title, norm_loc)
                        if d_hash in seen_hashes:
                            continue
                        seen_hashes.add(d_hash)

                        cid = company_cache.get(company_name)
                        if cid is None and company_name not in new_companies:
                            new_companies[company_name] = Company(name=company_name)

                        to_add.append(
                            Job(
                                company_id=cid,
                                source_id=source_id,
                                title=title[:255],
                                company_name=company_name,
                                description=desc[:3500],
                                location=norm_loc,
                                is_remote="remote" in f"{title} {norm_loc} {desc}".lower(),
                                min_yoe=2,
                                salary_min=j.get("salary_min"),
                                salary_max=j.get("salary_max"),
                                source_url=(j.get("url") or "https://www.careerjet.co.in")[:1000],
                                source_platform="Careerjet India",
                                deduplication_hash=d_hash,
                                status="ACTIVE",
                                posted_at=parse_posted_at(j.get("date")),
                                synced_at=datetime.utcnow(),
                            )
                        )

                    if to_add:
                        async with SessionLocal() as db:
                            batch_hashes = [j.deduplication_hash for j in to_add]
                            already = set(
                                (await db.execute(select(Job.deduplication_hash).where(Job.deduplication_hash.in_(batch_hashes)))).scalars().all()
                            )
                            if already:
                                to_add = [j for j in to_add if j.deduplication_hash not in already]
                            if not to_add:
                                continue
                            if new_companies:
                                existing_c = (
                                    await db.execute(select(Company).where(Company.name.in_(list(new_companies.keys()))))
                                ).scalars().all()
                                for ec in existing_c:
                                    company_cache[ec.name] = ec.company_id
                                    new_companies.pop(ec.name, None)
                                if new_companies:
                                    db.add_all(list(new_companies.values()))
                                    await db.flush()
                                    for cname, cobj in new_companies.items():
                                        company_cache[cname] = cobj.company_id
                                for job_obj in to_add:
                                    if job_obj.company_id is None:
                                        job_obj.company_id = company_cache.get(job_obj.company_name)
                            db.add_all(to_add)
                            await db.commit()
                        inserted_total += len(to_add)
                        kw_inserted += len(to_add)

                    if page * 100 >= hits:
                        break
                    await asyncio.sleep(delay_sec)

                if kw_inserted > 0:
                    print(
                        f"  [{loc}] '{kw}' -> +{kw_inserted} | session_added={inserted_total} | total_db={len(seen_hashes)}"
                    )

    await engine.dispose()
    print(f"\nDONE -> Added {inserted_total} Careerjet jobs | Total unique jobs in DB: {len(seen_hashes)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Bulk sync free Careerjet v4 India jobs")
    parser.add_argument("--target", type=int, default=50000, help="Target total unique jobs in DB")
    parser.add_argument("--max-pages", type=int, default=10, help="Max pages per (keyword, location)")
    parser.add_argument("--delay", type=float, default=0.25, help="Delay between requests (seconds)")
    args = parser.parse_args()
    asyncio.run(run_bulk_careerjet(args.target, args.max_pages, args.delay))


if __name__ == "__main__":
    main()
