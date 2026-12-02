"""Job Exploration & Multi-Source Aggregation Service (Module 3)"""
import hashlib
import os
import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.modules.auth.models import User
from app.modules.jobs.aggregators import collect_all_india_jobs, is_india_job, strip_html
from app.modules.jobs.models import Company, Job, JobSource, SavedJob
from app.modules.matching.service import MatchingService, compute_job_scores


def make_dedup_hash(company: str, title: str, location: str) -> str:
    raw = f"{company.strip().lower()}|{title.strip().lower()}|{location.strip().lower()}"
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


ROLE_KEYWORDS_MAP: Dict[str, Tuple[str, ...]] = {
    "software engineer": (
        "software engineer",
        "software developer",
        "software development engineer",
        "sde",
        "full-stack",
        "full stack",
        "fullstack",
        "frontend",
        "front-end",
        "backend",
        "back-end",
        "platform engineer",
        "product engineer",
        "systems engineer",
        "web developer",
        "application developer",
        "engineering manager",
        "director of engineering",
    ),
    "full-stack engineer": ("full-stack", "full stack", "fullstack", "software engineer", "web developer", "sde"),
    "frontend engineer": ("frontend", "front-end", "front end", "react", "next.js", "ui engineer", "web engineer"),
    "backend engineer": ("backend", "back-end", "back end", "api engineer", "platform engineer", "sde", "distributed systems"),
    "ai / ml engineer": (
        "ai",
        "ml",
        "machine learning",
        "deep learning",
        "artificial intelligence",
        "applied scientist",
        "llm",
        "nlp",
        "pytorch",
        "mlops",
    ),
    "machine learning engineer": ("machine learning", "ml", "ai", "deep learning", "applied scientist", "pytorch", "nlp"),
    "python engineer": ("python", "fastapi", "django", "flask", "backend engineer", "software engineer"),
    "devops / cloud engineer": ("devops", "cloud", "sre", "site reliability", "kubernetes", "infrastructure", "platform engineer"),
    "qa / sdet engineer": ("qa", "sdet", "quality assurance", "test engineer", "automation engineer", "testing"),
    "data scientist": ("data scientist", "applied scientist", "decision science", "machine learning", "ml"),
    "data analyst": ("data analyst", "analytics", "business intelligence", "bi analyst", "risk analytics"),
    "data engineer": ("data engineer", "data infrastructure", "data platform", "etl", "big data", "spark"),
    "product manager": ("product manager", "program manager", "product owner", "apm"),
    "ui/ux designer": ("designer", "ui/ux", "ux", "ui", "product design"),
    "business analyst": ("business analyst", "analytics", "strategy analyst", "business operations"),
    "data consultant": ("data consultant", "analytics consultant", "data analyst"),
    "it consultant": ("it consultant", "technology consultant", "solutions architect"),
    "cyber security consultant": ("security", "cyber", "infosec", "appsec"),
    "business strategy consultant": ("strategy", "consultant", "business operations"),
}

_GENERIC_ROLE_STOPWORDS = {"engineer", "developer", "specialist", "lead", "senior", "junior", "associate", "and", "or"}


def parse_target_roles(target_role_str: Optional[str]) -> List[str]:
    if not target_role_str:
        return []
    return [r.strip() for r in target_role_str.split(",") if r.strip()]


def matches_target_roles(title: str, description: str, target_role_str: Optional[str]) -> bool:
    """Return True if the job title matches any of the candidate's selected onboarding roles."""
    roles = parse_target_roles(target_role_str)
    if not roles:
        return True

    title_low = (title or "").lower()
    for role in roles:
        role_low = role.lower()
        if role_low in title_low:
            return True

        keywords = ROLE_KEYWORDS_MAP.get(role_low)
        if not keywords:
            tokens = [
                tok
                for tok in re.findall(r"[a-z0-9]+", role_low)
                if len(tok) > 1 and tok not in _GENERIC_ROLE_STOPWORDS
            ]
            keywords = tuple(tokens) if tokens else (role_low,)

        for kw in keywords:
            if re.search(rf"(?<![a-z0-9]){re.escape(kw)}(?![a-z0-9])", title_low):
                return True

    return False


# Curated India-only multi-portal & company career portal seed listings for instant local testing
SEED_JOBS: List[Dict[str, Any]] = [
    {
        "company": "Google",
        "domain": "google.com",
        "industry": "Technology",
        "source_name": "Company Career Portal",
        "source_type": "FEED",
        "title": "Software Engineer, Full-Stack (Next.js & Python)",
        "location": "Bengaluru, India",
        "is_remote": False,
        "min_yoe": 2,
        "salary_min": 2400000,
        "salary_max": 3800000,
        "posted_hours_ago": 2,
        "source_url": "https://www.google.com/about/careers/applications/jobs/results/?q=Software%20Engineer&location=India",
        "description": "Build scalable web applications using Python, FastAPI, TypeScript, React, Next.js, PostgreSQL, Docker, and Kubernetes. Strong experience in REST APIs, System Design, and CI/CD pipelines required.",
    },
    {
        "company": "Stripe",
        "domain": "stripe.com",
        "industry": "Fintech",
        "source_name": "Greenhouse ATS",
        "source_type": "FEED",
        "title": "Senior Backend Engineer, Payments Infrastructure",
        "location": "Bengaluru / Remote (India)",
        "is_remote": True,
        "min_yoe": 4,
        "salary_min": 4500000,
        "salary_max": 6800000,
        "posted_hours_ago": 4,
        "source_url": "https://stripe.com/jobs/search?query=Backend+Engineer&location=India",
        "description": "Design resilient distributed payment systems using Python, Go, PostgreSQL, Redis, Kafka, Microservices, Docker, and AWS. Experience with high-throughput REST APIs and idempotent ledgers.",
    },
    {
        "company": "Microsoft",
        "domain": "microsoft.com",
        "industry": "Cloud & AI",
        "source_name": "LinkedIn India",
        "source_type": "PARTNER",
        "title": "Full-Stack AI Engineer (React, FastAPI, PyTorch)",
        "location": "Hyderabad, India (Hybrid)",
        "is_remote": True,
        "min_yoe": 2,
        "salary_min": 2200000,
        "salary_max": 3500000,
        "posted_hours_ago": 6,
        "source_url": "https://www.linkedin.com/jobs/search/?keywords=Microsoft%20Full%20Stack%20AI%20Engineer&location=India",
        "description": "Develop AI copilot experiences with React, TypeScript, Tailwind CSS, Python, FastAPI, PyTorch, OpenAI, LLM orchestration, PostgreSQL, pgvector, and Azure.",
    },
    {
        "company": "Razorpay",
        "domain": "razorpay.com",
        "industry": "Fintech",
        "source_name": "Naukri",
        "source_type": "PARTNER",
        "title": "Software Development Engineer II - Platform",
        "location": "Bengaluru, India",
        "is_remote": False,
        "min_yoe": 3,
        "salary_min": 2000000,
        "salary_max": 3200000,
        "posted_hours_ago": 9,
        "source_url": "https://www.naukri.com/razorpay-jobs",
        "description": "Scale core merchant APIs using Python, Go, MySQL, PostgreSQL, Redis, RabbitMQ, Docker, Kubernetes, and AWS. Strong Data Structures, Algorithms, and System Design.",
    },
    {
        "company": "Amazon",
        "domain": "amazon.jobs",
        "industry": "E-Commerce & Cloud",
        "source_name": "Indeed India",
        "source_type": "PARTNER",
        "title": "Software Development Engineer (SDE-1)",
        "location": "Bengaluru / Chennai, India",
        "is_remote": False,
        "min_yoe": 1,
        "salary_min": 1800000,
        "salary_max": 2800000,
        "posted_hours_ago": 14,
        "source_url": "https://in.indeed.com/jobs?q=Amazon+SDE+1&l=India",
        "description": "Build distributed services in Java, Python, TypeScript, AWS, Microservices, REST API, SQL, and Linux. Focus on Data Structures, Algorithms, and automated unit testing.",
    },
    {
        "company": "Flipkart",
        "domain": "flipkartcareers.com",
        "industry": "E-Commerce",
        "source_name": "Naukri",
        "source_type": "PARTNER",
        "title": "Frontend Engineer II (React / Next.js)",
        "location": "Bengaluru, India",
        "is_remote": False,
        "min_yoe": 2,
        "salary_min": 1800000,
        "salary_max": 2900000,
        "posted_hours_ago": 20,
        "source_url": "https://www.naukri.com/flipkart-jobs",
        "description": "Craft high-performance storefront experiences with JavaScript, TypeScript, React, Next.js, Tailwind CSS, HTML, CSS, GraphQL, and Playwright testing.",
    },
    {
        "company": "Databricks",
        "domain": "databricks.com",
        "industry": "Data & AI",
        "source_name": "Greenhouse ATS",
        "source_type": "FEED",
        "title": "Machine Learning & Backend Engineer",
        "location": "Bengaluru / Remote (India)",
        "is_remote": True,
        "min_yoe": 3,
        "salary_min": 3200000,
        "salary_max": 4800000,
        "posted_hours_ago": 26,
        "source_url": "https://www.databricks.com/company/careers/open-positions?location=India",
        "description": "Build vector search and LLM pipelines using Python, PyTorch, NLP, LangChain, PostgreSQL, pgvector, Docker, Kubernetes, and Terraform.",
    },
    {
        "company": "Atlassian",
        "domain": "atlassian.com",
        "industry": "SaaS",
        "source_name": "LinkedIn India",
        "source_type": "PARTNER",
        "title": "Full-Stack Software Engineer (Remote India)",
        "location": "Remote (India)",
        "is_remote": True,
        "min_yoe": 2,
        "salary_min": 2500000,
        "salary_max": 3900000,
        "posted_hours_ago": 32,
        "source_url": "https://www.linkedin.com/jobs/search/?keywords=Atlassian%20Full%20Stack%20Engineer&location=India",
        "description": "Develop collaborative cloud tools with TypeScript, React, Node.js, Python, PostgreSQL, Redis, Docker, CI/CD, and Agile Scrum practices.",
    },
    {
        "company": "Swiggy",
        "domain": "swiggy.com",
        "industry": "Consumer Tech",
        "source_name": "Foundit",
        "source_type": "PARTNER",
        "title": "Backend Engineer - Real-Time Logistics",
        "location": "Bengaluru, India (Hybrid)",
        "is_remote": True,
        "min_yoe": 2,
        "salary_min": 1900000,
        "salary_max": 3000000,
        "posted_hours_ago": 44,
        "source_url": "https://www.foundit.in/search/swiggy-jobs",
        "description": "Optimize dispatch pipelines with Python, Go, Java, Kafka, Redis, PostgreSQL, Microservices, and Kubernetes.",
    },
    {
        "company": "CRED",
        "domain": "cred.club",
        "industry": "Fintech",
        "source_name": "Lever ATS",
        "source_type": "FEED",
        "title": "Product Engineer, Web Platform",
        "location": "Bengaluru, India",
        "is_remote": False,
        "min_yoe": 2,
        "salary_min": 2400000,
        "salary_max": 4000000,
        "posted_hours_ago": 52,
        "source_url": "https://careers.cred.club/",
        "description": "Build high-craft consumer fintech web experiences using TypeScript, React, Next.js, Node.js, GraphQL, PostgreSQL, and CI/CD pipelines.",
    },
]


async def _get_or_create_company(db: AsyncSession, name: str, domain: str = "", industry: str = "Technology") -> Company:
    res = await db.execute(select(Company).where(Company.name == name))
    company = res.scalar_one_or_none()
    if not company:
        company = Company(name=name, domain=domain, industry=industry)
        db.add(company)
        await db.flush()
    return company


async def _get_or_create_source(db: AsyncSession, source_name: str, source_type: str = "API") -> JobSource:
    res = await db.execute(select(JobSource).where(JobSource.source_name == source_name))
    source = res.scalar_one_or_none()
    if not source:
        source = JobSource(source_name=source_name, source_type=source_type, is_active=True)
        db.add(source)
        await db.flush()
    return source


class JobService:
    """Service layer for multi-portal & company career portal job aggregation."""

    @staticmethod
    async def ensure_seed_jobs(db: AsyncSession) -> None:
        first_seed = SEED_JOBS[0]
        first_hash = make_dedup_hash(first_seed["company"], first_seed["title"], first_seed["location"])
        existing = await db.execute(select(Job.job_id).where(Job.deduplication_hash == first_hash).limit(1))
        if existing.scalar_one_or_none() is not None:
            return

        now = datetime.utcnow()
        added = 0
        for item in SEED_JOBS:
            company = await _get_or_create_company(db, item["company"], item["domain"], item["industry"])
            source = await _get_or_create_source(db, item["source_name"], item["source_type"])
            d_hash = make_dedup_hash(item["company"], item["title"], item["location"])
            dup = await db.execute(select(Job).where(Job.deduplication_hash == d_hash))
            if dup.scalar_one_or_none():
                continue

            hours_ago = int(item.get("posted_hours_ago", 2))
            job = Job(
                company_id=company.company_id,
                source_id=source.source_id,
                title=item["title"],
                company_name=item["company"],
                description=item["description"],
                location=item["location"],
                is_remote=item["is_remote"],
                min_yoe=item["min_yoe"],
                salary_min=item["salary_min"],
                salary_max=item["salary_max"],
                source_url=item["source_url"],
                source_platform=item["source_name"],
                deduplication_hash=d_hash,
                status="ACTIVE",
                posted_at=now - timedelta(hours=hours_ago),
                synced_at=now,
            )
            db.add(job)
            added += 1
        if added:
            await db.commit()

    @staticmethod
    async def sync_external_sources(db: AsyncSession, query: str = "Software Engineer") -> int:
        """Fetch live India-only jobs across Greenhouse, Lever, JSearch, Adzuna India, and Jooble."""
        jsearch_key = (settings.JSEARCH_RAPIDAPI_KEY or os.getenv("JSEARCH_RAPIDAPI_KEY", "")).strip()
        adzuna_id = (settings.ADZUNA_APP_ID or os.getenv("ADZUNA_APP_ID", "")).strip()
        adzuna_key = (settings.ADZUNA_APP_KEY or os.getenv("ADZUNA_APP_KEY", "")).strip()
        jooble_key = (settings.JOOBLE_API_KEY or os.getenv("JOOBLE_API_KEY", "")).strip()

        items_to_insert = await collect_all_india_jobs(
            query=query,
            jsearch_key=jsearch_key,
            adzuna_app_id=adzuna_id,
            adzuna_app_key=adzuna_key,
            jooble_key=jooble_key,
        )

        inserted = 0
        for item in items_to_insert:
            loc = item.get("location") or ""
            title = item.get("title") or ""
            desc = item.get("description") or ""
            if not is_india_job(loc, title, desc):
                continue

            d_hash = make_dedup_hash(item["company"], title, loc)
            dup = await db.execute(select(Job).where(Job.deduplication_hash == d_hash))
            if dup.scalar_one_or_none():
                continue

            company = await _get_or_create_company(db, item["company"], item.get("domain", ""))
            source = await _get_or_create_source(db, item["source_name"], item.get("source_type", "API"))
            db.add(
                Job(
                    company_id=company.company_id,
                    source_id=source.source_id,
                    title=title[:255],
                    company_name=item["company"][:255],
                    description=desc or title,
                    location=loc[:255],
                    is_remote=bool(item.get("is_remote")),
                    min_yoe=2,
                    salary_min=item.get("salary_min"),
                    salary_max=item.get("salary_max"),
                    source_url=item["source_url"][:1000],
                    source_platform=item["source_name"][:100],
                    deduplication_hash=d_hash,
                    status="ACTIVE",
                    posted_at=item.get("posted_at") or datetime.utcnow(),
                    synced_at=datetime.utcnow(),
                )
            )
            inserted += 1

        if inserted:
            await db.commit()
        return inserted

    @staticmethod
    async def get_user_target_roles(db: AsyncSession, user: User) -> List[str]:
        profile, _ = await MatchingService.get_candidate_context(db, user)
        return parse_target_roles(profile.target_role if profile else None)

    @staticmethod
    async def search_jobs(
        db: AsyncSession,
        user: User,
        query: Optional[str] = None,
        location: Optional[str] = None,
        remote: Optional[bool] = None,
        source_filter: Optional[str] = None,
        min_score: float = 0.0,
        sort_by: str = "best_match",
        india_only: bool = True,
        match_roles: bool = True,
    ) -> List[dict]:
        await JobService.ensure_seed_jobs(db)
        profile, resume = await MatchingService.get_candidate_context(db, user)
        target_role_str = profile.target_role if profile else None

        stmt = (
            select(Job, Company, JobSource)
            .outerjoin(Company, Job.company_id == Company.company_id)
            .outerjoin(JobSource, Job.source_id == JobSource.source_id)
            .where(Job.status == "ACTIVE")
        )
        res = await db.execute(stmt)
        rows = res.all()

        saved_res = await db.execute(select(SavedJob.job_id).where(SavedJob.user_id == user.user_id))
        saved_ids = {str(jid) for jid in saved_res.scalars().all()}

        results: List[dict] = []
        q_low = query.strip().lower() if query else ""
        loc_low = location.strip().lower() if location else ""
        src_low = source_filter.strip().lower() if source_filter else ""

        for job, company, source in rows:
            company_name = (company.name if company else None) or job.company_name or "Company"
            source_name = (source.source_name if source else None) or job.source_platform or "Direct Portal"

            if india_only and not is_india_job(job.location or "", job.title, job.description):
                continue
            if match_roles and target_role_str and not q_low and not matches_target_roles(job.title, job.description, target_role_str):
                continue
            if q_low and q_low not in job.title.lower() and q_low not in company_name.lower() and q_low not in job.description.lower():
                continue
            if loc_low and loc_low not in (job.location or "").lower():
                continue
            if remote is True and not job.is_remote:
                continue
            if src_low and src_low not in source_name.lower():
                continue

            scores = compute_job_scores(
                job.title,
                job.description,
                job.location,
                bool(job.is_remote),
                job.min_yoe or 0,
                profile,
                resume,
                use_neural=False,
            )
            if scores["best_match_score"] < min_score:
                continue

            results.append(
                {
                    "job_id": str(job.job_id),
                    "title": job.title,
                    "company_id": str(job.company_id) if job.company_id else None,
                    "company_name": company_name,
                    "source_name": source_name,
                    "source_url": job.source_url,
                    "location": job.location,
                    "is_remote": bool(job.is_remote),
                    "min_yoe": job.min_yoe,
                    "salary_min": float(job.salary_min) if job.salary_min else None,
                    "salary_max": float(job.salary_max) if job.salary_max else None,
                    "description": strip_html(job.description),
                    "posted_at": job.posted_at.isoformat() if job.posted_at else None,
                    "is_saved": str(job.job_id) in saved_ids,
                    **scores,
                }
            )

        if sort_by == "ats_score":
            results.sort(key=lambda x: x["ats_score"], reverse=True)
        elif sort_by == "recent":
            results.sort(key=lambda x: x["posted_at"] or "", reverse=True)
        else:
            results.sort(key=lambda x: x["best_match_score"], reverse=True)

        return results

    @staticmethod
    async def save_job(db: AsyncSession, user: User, job_id: str) -> dict:
        existing = await db.execute(
            select(SavedJob).where(SavedJob.user_id == user.user_id, SavedJob.job_id == job_id)
        )
        if not existing.scalar_one_or_none():
            db.add(SavedJob(user_id=user.user_id, job_id=job_id))
            await db.commit()
        return {"job_id": job_id, "saved": True}

    @staticmethod
    async def unsave_job(db: AsyncSession, user: User, job_id: str) -> dict:
        existing = await db.execute(
            select(SavedJob).where(SavedJob.user_id == user.user_id, SavedJob.job_id == job_id)
        )
        row = existing.scalar_one_or_none()
        if row:
            await db.delete(row)
            await db.commit()
        return {"job_id": job_id, "saved": False}
