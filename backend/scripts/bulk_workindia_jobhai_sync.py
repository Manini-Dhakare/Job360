"""Full WorkIndia & JobHai job ingestion and cleanup script for Job360.

Run from `backend/`:
    .\\venv\\Scripts\\python.exe -u scripts\\bulk_workindia_jobhai_sync.py --target 12000

Cleans expired/stale (>90 days) and duplicate rows, sweeps all 46 WorkIndia
industries across 35+ Indian cities plus WorkIndia's public sitemaps
(`crawlsitemap-v2.workindia.in`), and pulls JobHai jobs via Apify/SearchApi
when configured.
"""
import argparse
import asyncio
import re
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

import httpx
from sqlalchemy import delete, inspect, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings
from app.modules.jobs.aggregators import (
    WORKINDIA_ALL_CITIES,
    WORKINDIA_ALL_INDUSTRIES,
    build_jobhai_exa_urls,
    build_jobhai_reefapi_queries,
    clean_company_name,
    fetch_apify_jobhai_jobs,
    fetch_exa_jobhai_jobs,
    fetch_exa_workindia_jobs,
    fetch_jobhai_cities_from_exa,
    fetch_reefapi_jobhai_jobs,
    fetch_searchapi_jobhai_jobs,
    fetch_serpapi_jobhai_jobs,
    fetch_workindia_urls,
    has_non_english_script,
    is_job_expired_or_stale,
    make_canonical_job_key,
    normalize_source_url,
    translate_job_items_to_english,
)
from sqlalchemy import update
from app.modules.jobs.models import Company, Job, JobSource, SavedJob
from app.modules.jobs.service import JobService, make_dedup_hash
from app.modules.matching.models import JobMatch
from app.modules.skills.models import JobSkill
from app.modules.tracker.models import Application

WORKINDIA_SITEMAP_INDEX_URL = "https://www.workindia.in/sitemap.xml"
WORKINDIA_SITEMAP_LISTING_URLS = (
    "http://crawlsitemap-v2.workindia.in/jobs-by-new-job-pages.xml",
    "http://crawlsitemap-v2.workindia.in/jobs-by-location-city.xml",
    "http://crawlsitemap-v2.workindia.in/jobs-by-location-city-1.xml",
    "http://crawlsitemap-v2.workindia.in/work-from-home-jobs-by-location-city.xml",
    "http://crawlsitemap-v2.workindia.in/work-from-home-jobs-by-industry-location-city.xml",
    "http://crawlsitemap-v2.workindia.in/jobs-by-industry-location-city.xml",
    *(f"http://crawlsitemap-v2.workindia.in/jobs-by-industry-location-city-{i}.xml" for i in range(1, 17)),
)
WORKINDIA_JD_SITEMAP_URL = "http://crawlsitemap-v2.workindia.in/latest-jd-pages.xml"


async def cleanup_duplicate_and_expired_jobs(
    SessionLocal: async_sessionmaker[AsyncSession],
    max_age_days: int = 90,
) -> Dict[str, int]:
    """Remove expired/stale (>max_age_days) and duplicate jobs while preserving user-tracked rows."""
    async with SessionLocal() as db:
        app_job_ids = set((await db.execute(select(Application.job_id))).scalars().all())
        saved_job_ids = set((await db.execute(select(SavedJob.job_id))).scalars().all())
        protected_ids = app_job_ids | saved_job_ids

        all_jobs = (
            await db.execute(
                select(Job).order_by(Job.posted_at.desc(), Job.synced_at.desc())
            )
        ).scalars().all()

        ordered_jobs = sorted(
            all_jobs,
            key=lambda j: (
                0 if j.job_id in protected_ids else 1,
                -(j.posted_at.timestamp() if j.posted_at else 0.0),
            ),
        )

        seen_canon: Set[str] = set()
        seen_urls: Set[str] = set()
        ids_to_delete: List[Any] = []
        expired_removed = 0
        translated_existing = 0
        duplicates_removed = 0
        companies_cleaned = 0

        translate_targets: List[Tuple[Job, Dict[str, Any]]] = []
        for job in ordered_jobs:
            cleaned_comp = clean_company_name(job.company_name)
            if cleaned_comp != (job.company_name or ""):
                job.company_name = cleaned_comp
                companies_cleaned += 1

            is_protected = job.job_id in protected_ids
            if is_job_expired_or_stale(job.posted_at, max_age_days=max_age_days) or job.status == "CLOSED":
                if not is_protected:
                    ids_to_delete.append(job.job_id)
                    expired_removed += 1
                    continue
                if job.status != "CLOSED":
                    job.status = "CLOSED"

            if any(
                has_non_english_script(val)
                for val in (job.title, cleaned_comp, job.location, job.description)
            ):
                translate_targets.append(
                    (
                        job,
                        {
                            "title": job.title,
                            "company": cleaned_comp,
                            "location": job.location,
                            "description": job.description,
                            "source_url": job.source_url,
                        },
                    )
                )

        if translate_targets:
            translated_items = await translate_job_items_to_english(
                [dict(payload) for _, payload in translate_targets]
            )
            by_url = {normalize_source_url(it.get("source_url")): it for it in translated_items if it.get("source_url")}
            for job_obj, orig_payload in translate_targets:
                tr = by_url.get(normalize_source_url(orig_payload.get("source_url")))
                if tr:
                    job_obj.title = tr["title"][:255]
                    job_obj.company_name = clean_company_name(tr["company"])
                    job_obj.location = tr["location"][:255]
                    job_obj.description = tr["description"]
                    translated_existing += 1

        for job in ordered_jobs:
            if job.job_id in ids_to_delete:
                continue
            is_protected = job.job_id in protected_ids
            cleaned_comp = clean_company_name(job.company_name)

            canon_key = make_canonical_job_key(cleaned_comp, job.title, job.location)
            url_key = normalize_source_url(job.source_url)
            is_dup = canon_key in seen_canon or (bool(url_key) and url_key in seen_urls)
            if is_dup and not is_protected:
                ids_to_delete.append(job.job_id)
                duplicates_removed += 1
                continue

            seen_canon.add(canon_key)
            if url_key:
                seen_urls.add(url_key)

        if ids_to_delete:
            conn = await db.connection()
            existing_tables = await conn.run_sync(lambda sc: set(inspect(sc).get_table_names()))
            for chunk_start in range(0, len(ids_to_delete), 500):
                chunk = ids_to_delete[chunk_start : chunk_start + 500]
                if "job_matches" in existing_tables:
                    await db.execute(delete(JobMatch).where(JobMatch.job_id.in_(chunk)))
                if "job_skills" in existing_tables:
                    await db.execute(delete(JobSkill).where(JobSkill.job_id.in_(chunk)))
                await db.execute(delete(Job).where(Job.job_id.in_(chunk)))

        await db.commit()
        return {
            "expired_removed": expired_removed,
            "translated_existing": translated_existing,
            "duplicates_removed": duplicates_removed,
            "companies_cleaned": companies_cleaned,
            "remaining": len(all_jobs) - len(ids_to_delete),
        }


async def _batch_insert(
    SessionLocal: async_sessionmaker[AsyncSession],
    items: List[Dict[str, Any]],
    seen_hashes: Set[str],
    seen_canon_keys: Set[str],
    seen_url_keys: Set[str],
    company_cache: Dict[str, Any],
    source_cache: Dict[str, Any],
    active_id_by_key: Dict[str, Any] | None = None,
) -> int:
    if not items:
        return 0
    items = await translate_job_items_to_english(list(items))
    to_add: List[Job] = []
    reseen_ids: List[Any] = []
    new_companies: Dict[str, Company] = {}
    new_sources: Dict[str, JobSource] = {}

    for item in items:
        title = (item.get("title") or "").strip()
        loc = (item.get("location") or "India").strip()
        company_name = clean_company_name(item.get("company") or "Company")
        source_name = (item.get("source_name") or "FEED").strip()[:100]
        if not title:
            continue
        posted_at = item.get("posted_at") or datetime.utcnow()
        if is_job_expired_or_stale(posted_at, expiry=item.get("expiry"), max_age_days=90):
            continue

        d_hash = make_dedup_hash(company_name, title, loc)
        canon_key = make_canonical_job_key(company_name, title, loc)
        url_key = normalize_source_url(item.get("source_url"))
        if (
            d_hash in seen_hashes
            or canon_key in seen_canon_keys
            or (url_key and url_key in seen_url_keys)
        ):
            if active_id_by_key is not None:
                existing_id = active_id_by_key.get(url_key) or active_id_by_key.get(canon_key)
                if existing_id:
                    reseen_ids.append(existing_id)
            continue
        seen_hashes.add(d_hash)
        seen_canon_keys.add(canon_key)
        if url_key:
            seen_url_keys.add(url_key)

        cid = company_cache.get(company_name)
        if cid is None and company_name not in new_companies:
            new_companies[company_name] = Company(name=company_name, domain=item.get("domain", ""))
        sid = source_cache.get(source_name)
        if sid is None and source_name not in new_sources:
            new_sources[source_name] = JobSource(
                source_name=source_name,
                source_type=item.get("source_type", "FEED"),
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
                min_yoe=0,
                salary_min=item.get("salary_min"),
                salary_max=item.get("salary_max"),
                source_url=(item.get("source_url") or "")[:1000],
                source_platform=source_name,
                deduplication_hash=d_hash,
                status="ACTIVE",
                posted_at=posted_at,
                synced_at=datetime.utcnow(),
            )
        )

    if not to_add and not reseen_ids:
        return 0

    async with SessionLocal() as db:
        if to_add:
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
        if reseen_ids:
            unique_reseen = list(dict.fromkeys(reseen_ids))
            now_ts = datetime.utcnow()
            for i in range(0, len(unique_reseen), 500):
                await db.execute(
                    update(Job).where(Job.job_id.in_(unique_reseen[i : i + 500])).values(synced_at=now_ts)
                )
        await db.commit()

    return len(to_add)


def _build_industry_city_targets() -> List[Tuple[str, str]]:
    """Build prioritized listing URLs across all 46 WorkIndia industries and 35 cities."""
    targets: List[Tuple[str, str]] = [("https://www.workindia.in/work-from-home-jobs/", "India")]
    for city in WORKINDIA_ALL_CITIES:
        targets.append((f"https://www.workindia.in/jobs-in-{city}/", city))
        targets.append((f"https://www.workindia.in/work-from-home-jobs-in-{city}/", city))
    for ind in WORKINDIA_ALL_INDUSTRIES:
        targets.append((f"https://www.workindia.in/{ind}-jobs/", "India"))
        for city in WORKINDIA_ALL_CITIES:
            targets.append((f"https://www.workindia.in/{ind}-jobs-in-{city}/", city))
    return targets


async def _discover_workindia_listing_sitemaps(client: httpx.AsyncClient) -> List[str]:
    """Discover and prioritize all WorkIndia public listing sitemaps from sitemap.xml."""
    discovered: List[str] = list(WORKINDIA_SITEMAP_LISTING_URLS)
    seen = set(discovered)
    try:
        resp = await client.get(WORKINDIA_SITEMAP_INDEX_URL, timeout=20.0)
        if resp.status_code == 200:
            for loc_url in re.findall(r"<loc>(https?://[^<]+\.xml)</loc>", resp.text):
                if "latest-jd-pages" in loc_url.lower():
                    continue
                if loc_url not in seen:
                    seen.add(loc_url)
                    discovered.append(loc_url)
    except Exception as exc:
        print(f"  [WorkIndia Sitemap Index WARN] {exc}")

    def _priority(u: str) -> Tuple[int, str]:
        low = u.lower()
        if "jobs-by-new-job-pages" in low:
            return (0, low)
        if "jobs-by-location-city" in low:
            return (1, low)
        if "work-from-home-jobs-by-location-city" in low:
            return (2, low)
        if "work-from-home-jobs-by-industry-location-city" in low:
            return (3, low)
        m = re.search(r"-(\d+)\.xml$", low)
        return (4, f"{int(m.group(1)):04d}" if m else "0000")

    return sorted(discovered, key=_priority)


async def _collect_sitemap_listing_targets(
    client: httpx.AsyncClient,
    already_queued: Set[str],
    max_sitemaps: int = 0,
) -> List[Tuple[str, str]]:
    """Fetch WorkIndia locality/WFH/industry sitemaps and round-robin across cities."""
    broad_by_city: Dict[str, List[Tuple[str, str]]] = defaultdict(list)
    industry_by_city: Dict[str, List[Tuple[str, str]]] = defaultdict(list)
    wfh_by_city: Dict[str, List[Tuple[str, str]]] = defaultdict(list)
    sitemaps = await _discover_workindia_listing_sitemaps(client)
    if max_sitemaps > 0:
        sitemaps = sitemaps[:max_sitemaps]
    print(f"  [WorkIndia Stage 2] Loading {len(sitemaps)} sitemap XMLs...")
    for sm_url in sitemaps:
        try:
            resp = await client.get(sm_url, timeout=30.0)
            if resp.status_code != 200:
                continue
            for loc_url in re.findall(r"<loc>(https://www\.workindia\.in/[^<]+)</loc>", resp.text):
                if loc_url in already_queued or "/jobs/" in loc_url:
                    continue
                already_queued.add(loc_url)
                slug = loc_url.rstrip("/").rsplit("/", 1)[-1]
                city_guess = slug.rsplit("-", 1)[-1] if "-" in slug else "india"
                if "work-from-home-" in slug or "online-" in slug or "part-time-" in slug:
                    wfh_by_city[city_guess].append((loc_url, city_guess))
                elif slug.startswith("jobs-in-"):
                    broad_by_city[city_guess].append((loc_url, city_guess))
                else:
                    industry_by_city[city_guess].append((loc_url, city_guess))
        except Exception as exc:
            print(f"  [WorkIndia Sitemap WARN] {sm_url}: {exc}")

    def _round_robin(bucket_map: Dict[str, List[Tuple[str, str]]]) -> List[Tuple[str, str]]:
        out: List[Tuple[str, str]] = []
        buckets = list(bucket_map.values())
        idx = 0
        while True:
            added_any = False
            for b in buckets:
                if idx < len(b):
                    out.append(b[idx])
                    added_any = True
            if not added_any:
                break
            idx += 1
        return out

    broad_rr = _round_robin(broad_by_city)
    ind_rr = _round_robin(industry_by_city)
    wfh_rr = _round_robin(wfh_by_city)
    ordered: List[Tuple[str, str]] = []
    bi, ii, wi = 0, 0, 0
    while bi < len(broad_rr) or ii < len(ind_rr) or wi < len(wfh_rr):
        for _ in range(1):
            if bi < len(broad_rr):
                ordered.append(broad_rr[bi])
                bi += 1
        for _ in range(3):
            if ii < len(ind_rr):
                ordered.append(ind_rr[ii])
                ii += 1
        if wi < len(wfh_rr):
            ordered.append(wfh_rr[wi])
            wi += 1
    return ordered


async def _collect_jd_sitemap_targets(
    client: httpx.AsyncClient,
    seen_url_keys: Set[str],
) -> List[Tuple[str, str]]:
    """Fetch unseen individual JD URLs from WorkIndia's latest-jd-pages.xml sitemap."""
    targets: List[Tuple[str, str]] = []
    try:
        resp = await client.get(WORKINDIA_JD_SITEMAP_URL, timeout=30.0)
        if resp.status_code != 200:
            return targets
        for loc_url in re.findall(r"<loc>(https://www\.workindia\.in/jobs/[^<]+)</loc>", resp.text):
            ukey = normalize_source_url(loc_url)
            if ukey and ukey in seen_url_keys:
                continue
            slug = loc_url.rstrip("/").rsplit("/", 1)[-1]
            parts = slug.split("-")
            city_guess = parts[-2] if len(parts) >= 3 else "India"
            targets.append((loc_url, city_guess))
    except Exception as exc:
        print(f"  [WorkIndia JD Sitemap WARN] {exc}")
    return targets


async def run_sync(
    workindia_target: int = 0,
    batch_size: int = 40,
    concurrency: int = 4,
    max_jd_pages: int = 2000,
    jobhai_limit: int = 50,
    jobhai_requests: int = 200,
    jobhai_offset: int = 0,
    jobhai_chunk_size: int = 20,
    serpapi_requests: int = 0,
    serpapi_offset: int = 226,
    serpapi_pages: int = 2,
    exa_pages: int = 0,
    exa_offset: int = 0,
    exa_batch_size: int = 20,
    exa_livecrawl: str = "fallback",
    jobhai_target: int = 0,
    jobhai_only: bool = False,
    workindia_only: bool = False,
    workindia_exa: bool = False,
    workindia_exa_pages: int = -1,
    run_cleanup: bool = True,
    start_stage: int = 1,
    max_stage2_pages: int = 1000,
    stage2_offset: int = 0,
    delay_sec: float = 1.0,
    verify_limit: int = 100,
) -> None:
    engine = create_async_engine(settings.DATABASE_URL, echo=False, future=True)
    SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    if run_cleanup:
        stats = await cleanup_duplicate_and_expired_jobs(SessionLocal, max_age_days=90)
        print(
            f"Cleanup complete -> expired_removed={stats['expired_removed']}, "
            f"translated_existing={stats['translated_existing']}, "
            f"duplicates_removed={stats['duplicates_removed']}, "
            f"companies_cleaned={stats['companies_cleaned']}, "
            f"remaining={stats['remaining']}"
        )

    if verify_limit > 0:
        async with SessionLocal() as db:
            vstats = await JobService.reconcile_live_jobs(db, verify_limit=verify_limit)
            print(
                f"Live verification -> checked={vstats['checked']}, "
                f"removed={vstats['removed']}, still_active={vstats['still_active']}"
            )

    company_cache: Dict[str, Any] = {}
    source_cache: Dict[str, Any] = {}
    seen_hashes: Set[str] = set()
    seen_canon_keys: Set[str] = set()
    seen_url_keys: Set[str] = set()
    active_id_by_key: Dict[str, Any] = {}
    workindia_active = 0
    jobhai_active = 0

    async with SessionLocal() as db:
        existing_rows = (
            await db.execute(
                select(
                    Job.job_id,
                    Job.deduplication_hash,
                    Job.company_name,
                    Job.title,
                    Job.location,
                    Job.source_url,
                    Job.source_platform,
                    Job.status,
                )
            )
        ).all()
        for jid, d_hash, cname, jtitle, jloc, jurl, jplatform, jstatus in existing_rows:
            if d_hash:
                seen_hashes.add(d_hash)
            if jstatus == "ACTIVE":
                ck = make_canonical_job_key(cname, jtitle, jloc)
                seen_canon_keys.add(ck)
                active_id_by_key[ck] = jid
                ukey = normalize_source_url(jurl)
                if ukey:
                    seen_url_keys.add(ukey)
                    active_id_by_key[ukey] = jid
                plat_low = (jplatform or "").lower()
                if plat_low == "workindia":
                    workindia_active += 1
                elif plat_low == "jobhai":
                    jobhai_active += 1
        for c in (await db.execute(select(Company))).scalars().all():
            company_cache[c.name] = c.company_id
        for s in (await db.execute(select(JobSource))).scalars().all():
            source_cache[s.source_name] = s.source_id

    print(
        f"Starting full WorkIndia + JobHai sync | existing_workindia={workindia_active} | "
        f"existing_jobhai={jobhai_active} | target_workindia={workindia_target or 'unlimited'}"
    )

    workindia_added = 0
    jobhai_added = 0
    wi_target_reached = lambda: workindia_target > 0 and workindia_active >= workindia_target

    exa_key_wi = (getattr(settings, "EXA_API_KEY", "") or "").strip()

    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
        # Stage 1: All 46 industries x 35 cities SSR listing pages (20 jobs/req)
        stage1_targets = _build_industry_city_targets() if not jobhai_only else []
        queued_urls: Set[str] = {u for u, _ in stage1_targets}
        if not jobhai_only and workindia_exa and exa_key_wi:
            sitemap_targets = await _collect_sitemap_listing_targets(client, queued_urls)
            combined_wi = list(sitemap_targets[stage2_offset:]) + list(stage1_targets[220:])
            slice_wi = combined_wi if workindia_exa_pages <= 0 else combined_wi[:workindia_exa_pages]
            print(
                f"[WorkIndia Exa] Sweeping {len(slice_wi)} WorkIndia listing pages via Exa "
                f"(sitemaps={len(sitemap_targets)}, stage1_tail={max(0, len(stage1_targets) - 220)}, target={workindia_target or 'unlimited'})..."
            )
            wi_cost = 0.0
            wi_ok = 0
            for idx_w in range(0, len(slice_wi), 20):
                if wi_target_reached():
                    break
                chunk_wi = slice_wi[idx_w : idx_w + 20]
                st_wi: Dict[str, Any] = {}
                items = await fetch_exa_workindia_jobs(
                    client,
                    url_targets=chunk_wi,
                    api_key=exa_key_wi,
                    max_pages=len(chunk_wi),
                    max_age_hours=720,
                    status_out=st_wi,
                )
                wi_ok += int(st_wi.get("pages_succeeded") or 0)
                wi_cost += float(st_wi.get("cost_usd") or 0.0)
                added = await _batch_insert(
                    SessionLocal,
                    items,
                    seen_hashes,
                    seen_canon_keys,
                    seen_url_keys,
                    company_cache,
                    source_cache,
                    active_id_by_key=active_id_by_key,
                )
                workindia_added += added
                workindia_active += added
                print(
                    f"  [WorkIndia Exa {idx_w + len(chunk_wi)}/{len(slice_wi)} ok={wi_ok}] "
                    f"parsed={len(items)} | +{added} | workindia_total={workindia_active} | cost=${wi_cost:.4f}"
                )
                if st_wi.get("stopped_reason"):
                    print(f"  [WorkIndia Exa] Stopped early: {st_wi['stopped_reason']}")
                    break
                if delay_sec > 0:
                    await asyncio.sleep(min(delay_sec, 0.25))
        if not jobhai_only and not workindia_exa and start_stage <= 1:
            print(f"[WorkIndia Stage 1] Sweeping {len(stage1_targets)} industry+city listing pages...")
            zero_streak_s1 = 0
            for start in range(0, len(stage1_targets), batch_size):
                if wi_target_reached() or zero_streak_s1 >= 8:
                    break
                chunk = stage1_targets[start : start + batch_size]
                items = await fetch_workindia_urls(client, chunk, concurrency=concurrency)
                added = await _batch_insert(
                    SessionLocal,
                    items,
                    seen_hashes,
                    seen_canon_keys,
                    seen_url_keys,
                    company_cache,
                    source_cache,
                    active_id_by_key=active_id_by_key,
                )
                workindia_added += added
                workindia_active += added
                if len(items) == 0:
                    zero_streak_s1 += 1
                    await asyncio.sleep(min(20.0, 4.0 * zero_streak_s1))
                else:
                    zero_streak_s1 = 0
                print(
                    f"  [Stage 1] pages={start + len(chunk)}/{len(stage1_targets)} | "
                    f"fetched={len(items)} | +{added} | workindia_total={workindia_active}"
                )
                if delay_sec > 0:
                    await asyncio.sleep(delay_sec)

        # Stage 2: WorkIndia locality, industry-city, & WFH sitemaps (20 jobs/req across India)
        if not jobhai_only and not workindia_exa and start_stage <= 2 and not wi_target_reached():
            sitemap_targets = await _collect_sitemap_listing_targets(client, queued_urls)
            if stage2_offset > 0:
                sitemap_targets = sitemap_targets[stage2_offset:]
            if max_stage2_pages > 0:
                sitemap_targets = sitemap_targets[:max_stage2_pages]
            print(
                f"[WorkIndia Stage 2] Sweeping {len(sitemap_targets)} locality/industry/WFH sitemap listing pages (offset={stage2_offset})..."
            )
            zero_streak = 0
            for start in range(0, len(sitemap_targets), batch_size):
                if wi_target_reached() or zero_streak >= 10:
                    break
                chunk = sitemap_targets[start : start + batch_size]
                items = await fetch_workindia_urls(client, chunk, concurrency=concurrency)
                added = await _batch_insert(
                    SessionLocal,
                    items,
                    seen_hashes,
                    seen_canon_keys,
                    seen_url_keys,
                    company_cache,
                    source_cache,
                    active_id_by_key=active_id_by_key,
                )
                workindia_added += added
                workindia_active += added
                if len(items) == 0:
                    zero_streak += 1
                    await asyncio.sleep(min(25.0, 4.0 * zero_streak))
                else:
                    zero_streak = 0
                print(
                    f"  [Stage 2] pages={start + len(chunk)}/{len(sitemap_targets)} | "
                    f"fetched={len(items)} | +{added} | workindia_total={workindia_active}"
                )
                if delay_sec > 0:
                    await asyncio.sleep(delay_sec)

        # Stage 3: Latest individual JD pages sitemap
        if not jobhai_only and not workindia_exa and start_stage <= 3 and not wi_target_reached() and max_jd_pages != 0:
            jd_targets = await _collect_jd_sitemap_targets(client, seen_url_keys)
            if max_jd_pages > 0:
                jd_targets = jd_targets[:max_jd_pages]
            print(
                f"[WorkIndia Stage 3] Fetching up to {len(jd_targets)} unseen JD pages from latest-jd-pages.xml..."
            )
            zero_streak_s3 = 0
            for start in range(0, len(jd_targets), batch_size):
                if wi_target_reached() or zero_streak_s3 >= 8:
                    break
                chunk = jd_targets[start : start + batch_size]
                items = await fetch_workindia_urls(client, chunk, concurrency=concurrency)
                added = await _batch_insert(
                    SessionLocal,
                    items,
                    seen_hashes,
                    seen_canon_keys,
                    seen_url_keys,
                    company_cache,
                    source_cache,
                    active_id_by_key=active_id_by_key,
                )
                workindia_added += added
                workindia_active += added
                if len(items) == 0:
                    zero_streak_s3 += 1
                    await asyncio.sleep(min(20.0, 4.0 * zero_streak_s3))
                else:
                    zero_streak_s3 = 0
                print(
                    f"  [Stage 3] jd_pages={start + len(chunk)}/{len(jd_targets)} | "
                    f"fetched={len(items)} | +{added} | workindia_total={workindia_active}"
                )
                if delay_sec > 0:
                    await asyncio.sleep(delay_sec)

        # JobHai via Exa, SerpApi, ReefAPI, Apify, or SearchApi when credentials are configured
        reefapi_key = settings.REEFAPI_KEY.strip()
        apify_token = settings.APIFY_API_TOKEN.strip()
        jobhai_actor = (settings.APIFY_JOBHAI_ACTOR_ID or "getdataforme~job-hai-job-urls-listing").strip()
        searchapi_key = settings.SEARCHAPI_KEY.strip()
        serpapi_key = settings.GOOGLE_SEARCH_API_KEY.strip()
        exa_key = (getattr(settings, "EXA_API_KEY", "") or "").strip()
        jobhai_attempted = bool(workindia_only)

        if not workindia_only and exa_key and exa_pages != 0:
            jobhai_attempted = True
            discovered_cities = await fetch_jobhai_cities_from_exa(client, exa_key)
            all_exa_urls = build_jobhai_exa_urls(
                cities=discovered_cities,
                max_metro_pages=100,
                max_tier2_pages=10,
                max_category_pages=12,
                include_categories=True,
            )
            start_idx = max(0, exa_offset)
            slice_urls = all_exa_urls[start_idx:] if exa_pages < 0 else all_exa_urls[start_idx : start_idx + exa_pages]
            chunk_sz = max(1, min(20, exa_batch_size))
            total_cost = 0.0
            pages_done = 0
            print(
                f"[JobHai Exa] Sweeping {len(slice_urls)} JobHai listing pages "
                f"(cities_discovered={len(discovered_cities)}, offset={start_idx}/{len(all_exa_urls)}, "
                f"batch={chunk_sz}, livecrawl={exa_livecrawl}, target={jobhai_target or 'unlimited'})..."
            )
            for idx_e in range(0, len(slice_urls), chunk_sz):
                if jobhai_target > 0 and jobhai_active >= jobhai_target:
                    print(f"  [JobHai Exa] Reached target={jobhai_target}; stopping cleanly.")
                    break
                url_chunk = slice_urls[idx_e : idx_e + chunk_sz]
                status_exa: Dict[str, Any] = {}
                jh_items = await fetch_exa_jobhai_jobs(
                    client,
                    query="",
                    api_key=exa_key,
                    urls=url_chunk,
                    max_pages=len(url_chunk),
                    offset=0,
                    livecrawl=exa_livecrawl,
                    status_out=status_exa,
                )
                pages_done += int(status_exa.get("pages_succeeded") or 0)
                total_cost += float(status_exa.get("cost_usd") or 0.0)
                added = await _batch_insert(
                    SessionLocal,
                    jh_items,
                    seen_hashes,
                    seen_canon_keys,
                    seen_url_keys,
                    company_cache,
                    source_cache,
                    active_id_by_key=active_id_by_key,
                )
                jobhai_added += added
                jobhai_active += added
                print(
                    f"  [JobHai Exa {idx_e + len(url_chunk)}/{len(slice_urls)} ok={pages_done}] "
                    f"parsed={len(jh_items)} | +{added} | jobhai_total={jobhai_active} | cost=${total_cost:.4f}"
                )
                if status_exa.get("stopped_reason"):
                    print(f"  [JobHai Exa] Stopped early: {status_exa['stopped_reason']}")
                    break
                if delay_sec > 0:
                    await asyncio.sleep(min(delay_sec, 0.25))

        if not workindia_only and serpapi_key and serpapi_requests > 0:
            jobhai_attempted = True
            planned_queries = build_jobhai_reefapi_queries()
            remaining_reqs = serpapi_requests
            cur_q_idx = max(0, serpapi_offset)
            total_serp_reqs = 0
            print(
                f"[JobHai SerpApi] Running up to {serpapi_requests} requests "
                f"(starting query offset={cur_q_idx}/{len(planned_queries)}, paginate={serpapi_pages})..."
            )
            while remaining_reqs > 0 and cur_q_idx < len(planned_queries):
                batch_budget = min(15, remaining_reqs)
                sub_queries = planned_queries[cur_q_idx : cur_q_idx + batch_budget]
                if not sub_queries:
                    break
                status_out_serp: Dict[str, Any] = {}
                jh_items = await fetch_serpapi_jobhai_jobs(
                    client,
                    query="",
                    api_key=serpapi_key,
                    queries=sub_queries,
                    max_requests=batch_budget,
                    offset=0,
                    paginate_pages=serpapi_pages,
                    status_out=status_out_serp,
                )
                reqs_used = max(1, int(status_out_serp.get("requests") or 0))
                remaining_reqs -= reqs_used
                total_serp_reqs += reqs_used
                cur_q_idx += max(1, int(status_out_serp.get("queries_processed") or 0))
                added = await _batch_insert(
                    SessionLocal,
                    jh_items,
                    seen_hashes,
                    seen_canon_keys,
                    seen_url_keys,
                    company_cache,
                    source_cache,
                    active_id_by_key=active_id_by_key,
                )
                jobhai_added += added
                jobhai_active += added
                print(
                    f"  [JobHai SerpApi next_q={cur_q_idx}] reqs={reqs_used} (cum={total_serp_reqs}) | "
                    f"parsed={len(jh_items)} | +{added} | jobhai_total={jobhai_active}"
                )
                if status_out_serp.get("stopped_reason"):
                    print(f"  [JobHai SerpApi] Stopped early: {status_out_serp['stopped_reason']}")
                    break

        if not workindia_only and reefapi_key and jobhai_requests > 0:
            jobhai_attempted = True
            planned_queries = build_jobhai_reefapi_queries()
            total_to_run = min(jobhai_requests, max(0, len(planned_queries) - jobhai_offset))
            chunk_sz = max(1, jobhai_chunk_size)
            total_credits = 0
            print(
                f"[JobHai ReefAPI] Running up to {total_to_run} queries "
                f"(offset={jobhai_offset}/{len(planned_queries)}, chunk={chunk_sz})..."
            )
            for rel_start in range(0, total_to_run, chunk_sz):
                chunk_reqs = min(chunk_sz, total_to_run - rel_start)
                cur_offset = jobhai_offset + rel_start
                status_out: Dict[str, Any] = {}
                jh_items = await fetch_reefapi_jobhai_jobs(
                    client,
                    query="",
                    api_key=reefapi_key,
                    queries=planned_queries,
                    max_requests=chunk_reqs,
                    offset=cur_offset,
                    status_out=status_out,
                )
                added = await _batch_insert(
                    SessionLocal,
                    jh_items,
                    seen_hashes,
                    seen_canon_keys,
                    seen_url_keys,
                    company_cache,
                    source_cache,
                    active_id_by_key=active_id_by_key,
                )
                jobhai_added += added
                jobhai_active += added
                total_credits += int(status_out.get("credits_charged") or 0)
                print(
                    f"  [JobHai Chunk offset={cur_offset}..{cur_offset + chunk_reqs}] "
                    f"reqs={status_out.get('requests')} | credits={status_out.get('credits_charged')} "
                    f"(cum={total_credits}) | parsed={len(jh_items)} | +{added} | jobhai_total={jobhai_active}"
                )
                if status_out.get("stopped_reason"):
                    print(f"  [JobHai ReefAPI] Stopped early: {status_out['stopped_reason']}")
                    break
                if delay_sec > 0:
                    await asyncio.sleep(min(delay_sec, 0.5))

        if not workindia_only and apify_token and jobhai_limit > 0:
            jobhai_attempted = True
            apify_city_urls = [
                "https://www.jobhai.com/jobs-in-vadodara-cty",
                "https://www.jobhai.com/jobs-in-patna-cty",
                "https://www.jobhai.com/jobs-in-bhopal-cty",
                "https://www.jobhai.com/jobs-in-visakhapatnam-cty",
                "https://www.jobhai.com/jobs-in-ludhiana-cty",
                "https://www.jobhai.com/jobs-in-faridabad-cty",
                "https://www.jobhai.com/jobs-in-kolkata-cty",
                "https://www.jobhai.com/jobs-in-ahmedabad-cty",
                "https://www.jobhai.com/jobs-in-jaipur-cty",
                "https://www.jobhai.com/jobs-in-noida-cty",
                "https://www.jobhai.com/jobs-in-gurgaon-cty",
                "https://www.jobhai.com/jobs-in-lucknow-cty",
                "https://www.jobhai.com/jobs-in-surat-cty",
                "https://www.jobhai.com/jobs-in-indore-cty",
                "https://www.jobhai.com/jobs-in-chandigarh-cty",
                "https://www.jobhai.com/jobs-in-kochi-cty",
                "https://www.jobhai.com/jobs-in-coimbatore-cty",
                "https://www.jobhai.com/jobs-in-nagpur-cty",
            ]
            urls_per_run = 6
            remaining_budget = jobhai_limit
            print(
                f"[JobHai Apify] Sweeping up to {jobhai_limit} jobs in 6-URL batches across "
                f"{len(apify_city_urls)} JobHai city/page feeds using {jobhai_actor}..."
            )
            for idx_u in range(0, len(apify_city_urls), urls_per_run):
                if remaining_budget <= 0:
                    break
                url_batch = apify_city_urls[idx_u : idx_u + urls_per_run]
                take = min(remaining_budget, urls_per_run * 20)
                jh_items = await fetch_apify_jobhai_jobs(
                    client,
                    query="",
                    api_token=apify_token,
                    actor_id=jobhai_actor,
                    max_results=take,
                    urls=url_batch,
                )
                if not jh_items:
                    print(f"  [JobHai Apify] Empty/limit batch at idx={idx_u}; stopping Apify sweep cleanly.")
                    break
                added = await _batch_insert(
                    SessionLocal,
                    jh_items,
                    seen_hashes,
                    seen_canon_keys,
                    seen_url_keys,
                    company_cache,
                    source_cache,
                    active_id_by_key=active_id_by_key,
                )
                jobhai_added += added
                jobhai_active += added
                remaining_budget -= len(jh_items)
                print(
                    f"  [JobHai Apify batch {idx_u // urls_per_run + 1}] urls={len(url_batch)} | "
                    f"fetched={len(jh_items)} | +{added} | jobhai_total={jobhai_active}"
                )

        if not workindia_only and searchapi_key:
            jobhai_attempted = True
            jh_items = await fetch_searchapi_jobhai_jobs(
                client,
                query="jobs",
                api_key=searchapi_key,
            )
            added = await _batch_insert(
                SessionLocal,
                jh_items,
                seen_hashes,
                seen_canon_keys,
                seen_url_keys,
                company_cache,
                source_cache,
                active_id_by_key=active_id_by_key,
            )
            jobhai_added += added
            jobhai_active += added
            print(f"  [JobHai SearchApi] -> fetched={len(jh_items)}, inserted={added}")

        if not jobhai_attempted:
            if reefapi_key and jobhai_requests <= 0:
                print(f"  [JobHai ReefAPI] Fetch skipped (jobhai_requests={jobhai_requests}).")
            else:
                print(
                    "  [JobHai] Skipped: www.jobhai.com is Akamai-gated and neither "
                    "REEFAPI_KEY, APIFY_API_TOKEN, nor SEARCHAPI_KEY is configured in backend/.env."
                )

    await engine.dispose()
    print(
        f"\nDONE -> WorkIndia added={workindia_added} (total WorkIndia={workindia_active}) | "
        f"JobHai added={jobhai_added} (total JobHai={jobhai_active}) | Total Active Unique DB={len(seen_canon_keys)}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Bulk sync full WorkIndia & JobHai jobs into Job360")
    parser.add_argument("--target", type=int, default=0, help="Target active unique WorkIndia jobs (0 = unlimited)")
    parser.add_argument("--batch-size", type=int, default=40, help="Pages per DB commit batch")
    parser.add_argument("--concurrency", type=int, default=4, help="Concurrent HTTP requests")
    parser.add_argument("--start-stage", type=int, default=1, help="Stage to start from (1=industries, 2=sitemaps, 3=jd pages)")
    parser.add_argument("--max-stage2-pages", type=int, default=1000, help="Max sitemap pages in Stage 2 (-1 = all)")
    parser.add_argument("--stage2-offset", type=int, default=0, help="Starting offset in Stage 2 sitemap listing queue")
    parser.add_argument("--max-jd-pages", type=int, default=2000, help="Max individual JD pages in Stage 3 (-1 = all unseen)")
    parser.add_argument("--delay", type=float, default=1.0, help="Delay in seconds between batches")
    parser.add_argument("--jobhai-limit", type=int, default=50, help="Max JobHai jobs via Apify")
    parser.add_argument("--jobhai-requests", type=int, default=200, help="Max ReefAPI google-jobs queries for JobHai")
    parser.add_argument("--jobhai-offset", type=int, default=0, help="Starting index into build_jobhai_reefapi_queries()")
    parser.add_argument("--jobhai-chunk-size", type=int, default=20, help="Queries per DB commit chunk for JobHai ReefAPI")
    parser.add_argument("--serpapi-requests", type=int, default=0, help="Max SerpApi (GOOGLE_SEARCH_API_KEY) searches for JobHai")
    parser.add_argument("--serpapi-offset", type=int, default=226, help="Starting query offset for SerpApi")
    parser.add_argument("--serpapi-pages", type=int, default=2, help="Max pages per SerpApi query via next_page_token")
    parser.add_argument("--exa-pages", type=int, default=0, help="Exa /contents JobHai pages (-1 for unlimited full plan, 0 to skip)")
    parser.add_argument("--exa-offset", type=int, default=0, help="Starting URL offset for Exa JobHai sweep")
    parser.add_argument("--exa-batch-size", type=int, default=20, help="Pages per Exa /contents request (max 20)")
    parser.add_argument("--exa-livecrawl", type=str, default="fallback", help="Exa livecrawl mode: fallback, preferred, or never")
    parser.add_argument("--jobhai-target", type=int, default=0, help="Optional stop target for active JobHai jobs (0 = unlimited)")
    parser.add_argument("--jobhai-only", action="store_true", help="Skip WorkIndia stages and run JobHai sync only")
    parser.add_argument("--workindia-only", action="store_true", help="Skip JobHai stages and run WorkIndia sync only")
    parser.add_argument("--workindia-exa", action="store_true", help="Sweep WorkIndia sitemaps via Exa /contents (bypasses local IP 403 rate limits)")
    parser.add_argument("--workindia-exa-pages", type=int, default=-1, help="Max WorkIndia listing pages via Exa (-1 = unlimited)")
    parser.add_argument("--verify-limit", type=int, default=100, help="Number of existing active jobs to re-verify live on portals")
    parser.add_argument("--no-cleanup", action="store_true", help="Skip pre-sync duplicate/expired cleanup")
    args = parser.parse_args()
    asyncio.run(
        run_sync(
            workindia_target=args.target,
            batch_size=args.batch_size,
            concurrency=args.concurrency,
            max_jd_pages=args.max_jd_pages,
            jobhai_limit=args.jobhai_limit,
            jobhai_requests=args.jobhai_requests,
            jobhai_offset=args.jobhai_offset,
            jobhai_chunk_size=args.jobhai_chunk_size,
            serpapi_requests=args.serpapi_requests,
            serpapi_offset=args.serpapi_offset,
            serpapi_pages=args.serpapi_pages,
            exa_pages=args.exa_pages,
            exa_offset=args.exa_offset,
            exa_batch_size=args.exa_batch_size,
            exa_livecrawl=args.exa_livecrawl,
            jobhai_target=args.jobhai_target,
            jobhai_only=args.jobhai_only,
            workindia_only=args.workindia_only,
            workindia_exa=args.workindia_exa,
            workindia_exa_pages=args.workindia_exa_pages,
            run_cleanup=not args.no_cleanup,
            start_stage=args.start_stage,
            max_stage2_pages=args.max_stage2_pages,
            stage2_offset=args.stage2_offset,
            delay_sec=args.delay,
            verify_limit=args.verify_limit,
        )
    )


if __name__ == "__main__":
    main()
