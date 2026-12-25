"""Job Exploration & Multi-Source Aggregation Service (Module 3)"""
import hashlib
import math
import os
import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import and_, delete, func, inspect, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.modules.auth.models import User
from app.modules.jobs.aggregators import (
    build_jobhai_exa_urls,
    build_jobhai_reefapi_queries,
    check_jobhai_job_live_via_exa,
    check_portal_job_live,
    check_portal_jobs_live_batch_via_exa,
    clean_company_name,
    collect_all_india_jobs,
    ensure_english_ui_job_fields,
    fetch_apify_jobhai_jobs,
    fetch_exa_jobhai_jobs,
    fetch_exa_workindia_jobs,
    fetch_reefapi_jobhai_jobs,
    fetch_searchapi_jobhai_jobs,
    fetch_serpapi_jobhai_jobs,
    fetch_workindia_india,
    is_india_job,
    is_india_or_global_remote_job,
    is_job_expired_or_stale,
    make_canonical_job_key,
    normalize_source_url,
    strip_html,
    translate_job_items_to_english,
)
from app.modules.jobs.models import Company, Job, JobSource, SavedJob
from app.modules.matching.models import JobMatch
from app.modules.skills.models import JobSkill
from app.modules.tracker.models import Application
from app.modules.matching.service import (
    MatchingService,
    build_candidate_match_context,
    compute_job_scores,
)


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
    "java / spring engineer": ("java", "spring", "spring boot", "backend engineer", "software engineer"),
    "node.js engineer": ("node", "node.js", "nodejs", "express", "nestjs", "backend engineer", "full-stack"),
    "mobile engineer (android / ios)": ("mobile", "android", "ios", "react native", "flutter", "kotlin", "swift"),
    "embedded / systems engineer": ("embedded", "firmware", "systems engineer", "c++", "rtos", "iot"),
    "blockchain / web3 engineer": ("blockchain", "web3", "solidity", "smart contract", "rust", "defi"),
    "devops / cloud engineer": ("devops", "cloud", "sre", "site reliability", "kubernetes", "infrastructure", "platform engineer"),
    "site reliability engineer (sre)": ("sre", "site reliability", "devops", "kubernetes", "observability", "infrastructure"),
    "cloud architect": ("cloud architect", "solutions architect", "aws", "azure", "gcp", "cloud"),
    "cyber security engineer": ("cyber security", "cybersecurity", "security engineer", "infosec", "appsec", "soc"),
    "security analyst / soc": ("security analyst", "soc", "cyber security", "cybersecurity", "siem", "infosec"),
    "qa / sdet engineer": ("qa", "sdet", "quality assurance", "test engineer", "automation engineer", "testing"),
    "genai / llm engineer": ("genai", "generative ai", "llm", "rag", "langchain", "ai engineer", "ml engineer"),
    "data scientist": ("data scientist", "applied scientist", "decision science", "machine learning", "ml"),
    "data analyst": ("data analyst", "analytics", "business intelligence", "bi analyst", "risk analytics"),
    "data engineer": ("data engineer", "data infrastructure", "data platform", "etl", "big data", "spark"),
    "bi / analytics engineer": ("analytics engineer", "bi", "power bi", "tableau", "looker", "dbt", "data analyst"),
    "product manager": ("product manager", "program manager", "product owner", "apm"),
    "associate product manager": ("associate product manager", "apm", "product manager", "product analyst"),
    "technical program manager": ("technical program manager", "tpm", "program manager", "project manager"),
    "scrum master / agile coach": ("scrum master", "agile coach", "delivery manager", "agile"),
    "ui/ux designer": ("designer", "ui/ux", "ux", "ui", "product design", "figma"),
    "product designer": ("product designer", "ui/ux", "ux designer", "product design", "figma"),
    "graphic / visual designer": ("graphic designer", "visual designer", "brand designer", "creative"),
    "ux researcher": ("ux researcher", "user researcher", "design research", "ux"),
    "business analyst": ("business analyst", "analytics", "strategy analyst", "business operations"),
    "data consultant": ("data consultant", "analytics consultant", "data analyst"),
    "it consultant": ("it consultant", "technology consultant", "solutions architect"),
    "cyber security consultant": ("security", "cyber", "infosec", "appsec"),
    "business strategy consultant": ("strategy", "consultant", "business operations"),
    "solutions architect": ("solutions architect", "cloud architect", "enterprise architect", "technical architect"),
    "erp / sap consultant": ("sap", "erp", "functional consultant", "oracle"),
    "operations manager": ("operations manager", "operations", "program operations", "ops"),
    "supply chain analyst": ("supply chain", "logistics", "procurement", "inventory"),
    "project coordinator": ("project coordinator", "project manager", "pmo", "program coordinator"),
    "digital marketing specialist": ("digital marketing", "performance marketing", "marketing", "seo", "sem"),
    "seo / performance marketer": ("seo", "sem", "performance marketing", "paid media", "growth marketing"),
    "content strategist": ("content strategist", "content marketing", "copywriter", "content"),
    "growth marketer": ("growth", "growth marketing", "acquisition", "lifecycle marketing"),
    "brand manager": ("brand manager", "brand marketing", "product marketing"),
    "business development (bde/bdr)": ("business development", "bde", "bdr", "sdr", "sales"),
    "account executive": ("account executive", "enterprise sales", "sales manager", "ae"),
    "sales engineer": ("sales engineer", "solutions engineer", "pre-sales", "presales"),
    "customer success manager": ("customer success", "csm", "account manager", "client success"),
    "financial analyst": ("financial analyst", "finance", "fp&a", "valuation"),
    "chartered accountant / finance": ("chartered accountant", "finance", "accounting", "audit", "tax"),
    "investment / risk analyst": ("investment analyst", "risk analyst", "quantitative", "credit risk"),
    "hr generalist": ("hr generalist", "human resources", "hrbp", "people operations"),
    "technical recruiter": ("technical recruiter", "recruiter", "talent acquisition", "hiring"),
    "talent acquisition specialist": ("talent acquisition", "recruiter", "hiring", "sourcing"),
    "people operations": ("people operations", "hr", "human resources", "people partner"),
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
    {
        "company": "Swiggy",
        "domain": "swiggy.com",
        "industry": "Consumer Internet",
        "source_name": "LinkedIn India",
        "source_type": "PARTNER",
        "title": "Data Scientist - Pricing & Demand Forecasting",
        "location": "Bengaluru, India",
        "is_remote": False,
        "min_yoe": 2,
        "salary_min": 2200000,
        "salary_max": 3600000,
        "posted_hours_ago": 11,
        "source_url": "https://careers.swiggy.com/",
        "description": "Build machine learning and time-series forecasting models in Python, PyTorch, SQL, Spark, and AWS to optimize delivery ETA and surge pricing.",
    },
    {
        "company": "Zomato",
        "domain": "zomato.com",
        "industry": "Consumer Internet",
        "source_name": "Naukri",
        "source_type": "PARTNER",
        "title": "Product Manager - Consumer Growth",
        "location": "Gurugram, India",
        "is_remote": False,
        "min_yoe": 3,
        "salary_min": 2500000,
        "salary_max": 4200000,
        "posted_hours_ago": 14,
        "source_url": "https://www.zomato.com/careers",
        "description": "Own activation, retention, and experimentation roadmap across India food delivery. Partner with engineering, data analytics, and UI/UX design teams.",
    },
    {
        "company": "PhonePe",
        "domain": "phonepe.com",
        "industry": "Fintech",
        "source_name": "Company Career Portal",
        "source_type": "FEED",
        "title": "DevOps & Site Reliability Engineer (Kubernetes / AWS)",
        "location": "Pune, India",
        "is_remote": False,
        "min_yoe": 2,
        "salary_min": 1800000,
        "salary_max": 3000000,
        "posted_hours_ago": 16,
        "source_url": "https://www.phonepe.com/careers/",
        "description": "Manage high-availability Kubernetes clusters, Terraform IaC, Prometheus/Grafana observability, CI/CD pipelines, and Linux production infrastructure.",
    },
    {
        "company": "Freshworks",
        "domain": "freshworks.com",
        "industry": "SaaS",
        "source_name": "LinkedIn India",
        "source_type": "PARTNER",
        "title": "UI/UX Product Designer - Design Systems",
        "location": "Chennai, India (Hybrid)",
        "is_remote": True,
        "min_yoe": 2,
        "salary_min": 1500000,
        "salary_max": 2600000,
        "posted_hours_ago": 18,
        "source_url": "https://www.freshworks.com/company/careers/",
        "description": "Design intuitive B2B SaaS workflows, interactive prototypes in Figma, user research studies, and accessible component libraries.",
    },
    {
        "company": "Deloitte India",
        "domain": "deloitte.com",
        "industry": "Consulting",
        "source_name": "Naukri",
        "source_type": "PARTNER",
        "title": "Cyber Security Engineer & AppSec Consultant",
        "location": "Mumbai, India",
        "is_remote": False,
        "min_yoe": 2,
        "salary_min": 1400000,
        "salary_max": 2400000,
        "posted_hours_ago": 20,
        "source_url": "https://jobsindia.deloitte.com/",
        "description": "Perform threat modeling, OWASP vulnerability assessments, cloud security reviews (AWS/Azure), SIEM monitoring, and DevSecOps automation.",
    },
    {
        "company": "Zerodha",
        "domain": "zerodha.com",
        "industry": "Fintech",
        "source_name": "Company Career Portal",
        "source_type": "FEED",
        "title": "Mobile Engineer (Flutter / Android & iOS)",
        "location": "Bengaluru / Remote (India)",
        "is_remote": True,
        "min_yoe": 2,
        "salary_min": 2000000,
        "salary_max": 3400000,
        "posted_hours_ago": 22,
        "source_url": "https://zerodha.com/careers/",
        "description": "Build low-latency trading and personal finance mobile apps using Flutter, Dart, Kotlin, Swift, WebSockets, and REST APIs.",
    },
    {
        "company": "Nykaa",
        "domain": "nykaa.com",
        "industry": "E-Commerce",
        "source_name": "LinkedIn India",
        "source_type": "PARTNER",
        "title": "Digital Marketing & Performance Growth Specialist",
        "location": "Mumbai, India (Hybrid)",
        "is_remote": True,
        "min_yoe": 2,
        "salary_min": 900000,
        "salary_max": 1600000,
        "posted_hours_ago": 26,
        "source_url": "https://www.nykaa.com/careers",
        "description": "Own Meta/Google Ads acquisition campaigns, SEO growth, funnel analytics, attribution modeling, and retention CRM experiments.",
    },
    {
        "company": "Accenture India",
        "domain": "accenture.com",
        "industry": "Consulting",
        "source_name": "Naukri",
        "source_type": "PARTNER",
        "title": "Business Analyst & Data Consultant",
        "location": "Noida, India",
        "is_remote": False,
        "min_yoe": 1,
        "salary_min": 1000000,
        "salary_max": 1800000,
        "posted_hours_ago": 30,
        "source_url": "https://www.accenture.com/in-en/careers",
        "description": "Translate stakeholder requirements into SQL/Power BI dashboards, KPI frameworks, and digital transformation roadmaps for enterprise clients.",
    },
    {
        "company": "Meesho",
        "domain": "meesho.com",
        "industry": "E-Commerce",
        "source_name": "Lever ATS",
        "source_type": "FEED",
        "title": "Technical Recruiter - Engineering & Product",
        "location": "Bengaluru / Remote (India)",
        "is_remote": True,
        "min_yoe": 2,
        "salary_min": 1100000,
        "salary_max": 1900000,
        "posted_hours_ago": 34,
        "source_url": "https://www.meesho.io/jobs",
        "description": "Partner with engineering hiring managers to source, screen, and close top SDE, ML, and Product talent across India.",
    },
    {
        "company": "Paytm",
        "domain": "paytm.com",
        "industry": "Fintech",
        "source_name": "Naukri",
        "source_type": "PARTNER",
        "title": "Financial Analyst - FP&A & Risk",
        "location": "Noida, India",
        "is_remote": False,
        "min_yoe": 2,
        "salary_min": 1200000,
        "salary_max": 2000000,
        "posted_hours_ago": 38,
        "source_url": "https://paytm.com/careers/",
        "description": "Drive monthly financial modeling, unit economics analysis, variance reporting, and risk forecasting using Excel, SQL, and BI tools.",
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


_RECENT_SYNC_CACHE: Dict[str, datetime] = {}
_SYNC_COOLDOWN = timedelta(minutes=15)
_LAST_EXPIRY_RUN: Optional[datetime] = None
_MAX_CANDIDATE_SCAN = 300
_JOBHAI_SYNC_CURSOR = 0
_WORKINDIA_SYNC_CURSOR = 0


class JobService:
    """Service layer for multi-portal & company career portal job aggregation."""

    @staticmethod
    async def _delete_or_close_jobs(db: AsyncSession, job_ids: List[Any]) -> Dict[str, int]:
        """Remove unreferenced dead/expired jobs from DB; close user-tracked ones to preserve history."""
        if not job_ids:
            return {"deleted": 0, "closed": 0}
        unique_ids = list(dict.fromkeys(job_ids))
        app_ids = set(
            (await db.execute(select(Application.job_id).where(Application.job_id.in_(unique_ids))))
            .scalars()
            .all()
        )
        saved_ids = set(
            (await db.execute(select(SavedJob.job_id).where(SavedJob.job_id.in_(unique_ids))))
            .scalars()
            .all()
        )
        protected = app_ids | saved_ids
        to_delete = [jid for jid in unique_ids if jid not in protected]
        to_close = [jid for jid in unique_ids if jid in protected]

        if to_delete:
            conn = await db.connection()
            existing_tables = await conn.run_sync(lambda sc: set(inspect(sc).get_table_names()))
            for i in range(0, len(to_delete), 500):
                chunk = to_delete[i : i + 500]
                if "job_matches" in existing_tables:
                    await db.execute(delete(JobMatch).where(JobMatch.job_id.in_(chunk)))
                if "job_skills" in existing_tables:
                    await db.execute(delete(JobSkill).where(JobSkill.job_id.in_(chunk)))
                await db.execute(delete(Job).where(Job.job_id.in_(chunk)))

        if to_close:
            await db.execute(
                update(Job).where(Job.job_id.in_(to_close)).values(status="CLOSED")
            )

        return {"deleted": len(to_delete), "closed": len(to_close)}

    @staticmethod
    async def expire_stale_jobs(db: AsyncSession, days: int = 90) -> int:
        """Remove unreferenced stale listings (or close user-tracked ones) older than `days`."""
        cutoff = datetime.utcnow() - timedelta(days=days)
        stale_ids = (
            await db.execute(
                select(Job.job_id).where(
                    Job.status == "ACTIVE",
                    Job.posted_at < cutoff,
                )
            )
        ).scalars().all()
        if not stale_ids:
            return 0
        counts = await JobService._delete_or_close_jobs(db, list(stale_ids))
        await db.commit()
        return counts["deleted"] + counts["closed"]

    @staticmethod
    async def reconcile_live_jobs(
        db: AsyncSession,
        verify_limit: int = 40,
        stale_verify_hours: int = 6,
        source_filter: Optional[str] = None,
    ) -> Dict[str, int]:
        """Re-check stored active jobs on live portals and remove any closed/deleted listings."""
        if verify_limit <= 0:
            return {"checked": 0, "removed": 0, "still_active": 0}

        import asyncio
        import httpx

        cutoff_verify = datetime.utcnow() - timedelta(hours=stale_verify_hours)
        exa_key = (getattr(settings, "EXA_API_KEY", "") or os.getenv("EXA_API_KEY", "")).strip()
        portal_filters = [
            and_(Job.source_platform.ilike("%workindia%"), Job.source_url.ilike("%workindia.in/jobs/%")),
            Job.source_platform.ilike("%greenhouse%"),
            Job.source_platform.ilike("%lever%"),
            Job.source_platform.ilike("%ashby%"),
        ]
        if exa_key:
            portal_filters.append(
                and_(Job.source_platform.ilike("%jobhai%"), Job.source_url.ilike("%-jid%"))
            )
        stmt = (
            select(Job)
            .where(
                Job.status == "ACTIVE",
                Job.created_by_user_id.is_(None),
                or_(Job.synced_at.is_(None), Job.synced_at < cutoff_verify),
                or_(*portal_filters),
            )
            .order_by(Job.synced_at.asc())
            .limit(verify_limit)
        )
        if source_filter and source_filter.strip():
            stmt = stmt.where(Job.source_platform.ilike(f"%{source_filter.strip()}%"))

        candidates = (await db.execute(stmt)).scalars().all()
        if not candidates:
            return {"checked": 0, "removed": 0, "still_active": 0}

        sem = asyncio.Semaphore(6)
        rate_limited = False

        async def _probe(client: httpx.AsyncClient, job_obj: Job) -> Tuple[Job, str]:
            nonlocal rate_limited
            if rate_limited:
                return job_obj, "UNKNOWN"
            async with sem:
                if rate_limited:
                    return job_obj, "UNKNOWN"
                s_plat = job_obj.source_platform or ""
                s_url = job_obj.source_url or ""
                if "jobhai" in s_plat.lower():
                    return job_obj, "DEFER_EXA"
                status_str = await check_portal_job_live(client, s_plat, s_url)
                return job_obj, status_str

        async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
            results = await asyncio.gather(
                *[_probe(client, job_obj) for job_obj in candidates],
                return_exceptions=True,
            )
            exa_urls_needed = [
                job_obj.source_url or ""
                for res in results
                if isinstance(res, tuple) and res[1] in ("DEFER_EXA", "UNKNOWN") and exa_key and res[0].source_url
            ]
            exa_states = (
                await check_portal_jobs_live_batch_via_exa(client, exa_urls_needed, exa_key)
                if exa_urls_needed
                else {}
            )

        now = datetime.utcnow()
        removed_ids: List[Any] = []
        active_ids: List[Any] = []
        checked = 0
        for res in results:
            if not isinstance(res, tuple):
                continue
            job_obj, state = res
            if state in ("DEFER_EXA", "UNKNOWN") and exa_states:
                state = exa_states.get((job_obj.source_url or "").strip(), "UNKNOWN")
            elif state == "DEFER_EXA":
                state = "UNKNOWN"
            checked += 1
            if state == "REMOVED":
                removed_ids.append(job_obj.job_id)
            elif state == "ACTIVE":
                active_ids.append(job_obj.job_id)

        removed_total = 0
        if removed_ids:
            counts = await JobService._delete_or_close_jobs(db, removed_ids)
            removed_total = counts["deleted"] + counts["closed"]
        if active_ids:
            await db.execute(
                update(Job).where(Job.job_id.in_(active_ids)).values(synced_at=now)
            )
        if removed_ids or active_ids:
            await db.commit()

        return {
            "checked": checked,
            "removed": removed_total,
            "still_active": len(active_ids),
        }

    @staticmethod
    async def verify_single_job_live(db: AsyncSession, job: Job) -> bool:
        """Verify an individual job against its live portal; delete/close and return False if removed."""
        now = datetime.utcnow()
        if job.status != "ACTIVE":
            return False
        if is_job_expired_or_stale(job.posted_at, max_age_days=90):
            await JobService._delete_or_close_jobs(db, [job.job_id])
            await db.commit()
            return False
        if job.synced_at and (now - job.synced_at) < timedelta(minutes=30):
            return True

        import httpx

        async with httpx.AsyncClient(timeout=8.0, follow_redirects=True) as client:
            exa_key = (getattr(settings, "EXA_API_KEY", "") or os.getenv("EXA_API_KEY", "")).strip()
            s_plat = job.source_platform or ""
            s_url = job.source_url or ""
            if "jobhai" in s_plat.lower() and exa_key:
                state = await check_jobhai_job_live_via_exa(client, s_url, exa_key)
            else:
                state = await check_portal_job_live(client, s_plat, s_url)
                if state == "UNKNOWN" and exa_key and "workindia.in/jobs/" in s_url.lower():
                    batch_fb = await check_portal_jobs_live_batch_via_exa(client, [s_url], exa_key)
                    state = batch_fb.get(s_url.strip(), "UNKNOWN")

        if state == "REMOVED":
            await JobService._delete_or_close_jobs(db, [job.job_id])
            await db.commit()
            return False
        if state == "ACTIVE":
            job.synced_at = now
            await db.commit()
        return True

    @staticmethod
    async def _maybe_sync_on_demand(
        db: AsyncSession,
        sync_query: str,
        source_filter: Optional[str] = None,
    ) -> int:
        """Run a throttled live fetch for a rare/new role or search query (15-min cooldown)."""
        key = f"{(source_filter or '').strip().lower()}|{(sync_query or 'software engineer').strip().lower()}"
        now = datetime.utcnow()
        last = _RECENT_SYNC_CACHE.get(key)
        if last and (now - last) < _SYNC_COOLDOWN:
            return 0
        if len(_RECENT_SYNC_CACHE) >= 100:
            _RECENT_SYNC_CACHE.clear()
        _RECENT_SYNC_CACHE[key] = now
        return await JobService.sync_external_sources(db, query=sync_query, source_filter=source_filter)

    @staticmethod
    async def ensure_seed_jobs(db: AsyncSession) -> None:
        first_seed = SEED_JOBS[0]
        last_seed = SEED_JOBS[-1]
        first_hash = make_dedup_hash(first_seed["company"], first_seed["title"], first_seed["location"])
        last_hash = make_dedup_hash(last_seed["company"], last_seed["title"], last_seed["location"])
        existing_first = await db.execute(select(Job.job_id).where(Job.deduplication_hash == first_hash).limit(1))
        existing_last = await db.execute(select(Job.job_id).where(Job.deduplication_hash == last_hash).limit(1))
        if existing_first.scalar_one_or_none() is not None and existing_last.scalar_one_or_none() is not None:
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
    async def sync_external_sources_detailed(
        db: AsyncSession,
        query: str = "Software Engineer",
        extra_queries: Optional[List[str]] = None,
        verify_limit: int = 40,
        source_filter: Optional[str] = None,
    ) -> Dict[str, int]:
        """Fetch live jobs across portals AND prune expired or portal-removed listings."""
        global _JOBHAI_SYNC_CURSOR, _WORKINDIA_SYNC_CURSOR
        jsearch_key = (settings.JSEARCH_RAPIDAPI_KEY or os.getenv("JSEARCH_RAPIDAPI_KEY", "")).strip()
        adzuna_id = (settings.ADZUNA_APP_ID or os.getenv("ADZUNA_APP_ID", "")).strip()
        adzuna_key = (settings.ADZUNA_APP_KEY or os.getenv("ADZUNA_APP_KEY", "")).strip()
        jooble_key = (settings.JOOBLE_API_KEY or os.getenv("JOOBLE_API_KEY", "")).strip()
        careerjet_key = (settings.CAREERJET_API_KEY or os.getenv("CAREERJET_API_KEY", "")).strip()
        careerjet_locale = (settings.CAREERJET_LOCALE or os.getenv("CAREERJET_LOCALE", "en_IN")).strip()
        careerjet_user_ip = (settings.CAREERJET_USER_IP or os.getenv("CAREERJET_USER_IP", "127.0.0.1")).strip()
        themuse_key = (settings.THEMUSE_API_KEY or os.getenv("THEMUSE_API_KEY", "")).strip()
        apify_token = (settings.APIFY_API_TOKEN or os.getenv("APIFY_API_TOKEN", "")).strip()
        apify_naukri_actor_id = (settings.APIFY_NAUKRI_ACTOR_ID or os.getenv("APIFY_NAUKRI_ACTOR_ID", "")).strip()
        apify_linkedin_actor_id = (settings.APIFY_LINKEDIN_ACTOR_ID or os.getenv("APIFY_LINKEDIN_ACTOR_ID", "")).strip()
        apify_jobhai_actor_id = (settings.APIFY_JOBHAI_ACTOR_ID or os.getenv("APIFY_JOBHAI_ACTOR_ID", "")).strip()
        searchapi_key = (settings.SEARCHAPI_KEY or os.getenv("SEARCHAPI_KEY", "")).strip()
        reefapi_key = (settings.REEFAPI_KEY or os.getenv("REEFAPI_KEY", "")).strip()
        serpapi_key = (settings.GOOGLE_SEARCH_API_KEY or os.getenv("GOOGLE_SEARCH_API_KEY", "")).strip()
        exa_key = (getattr(settings, "EXA_API_KEY", "") or os.getenv("EXA_API_KEY", "")).strip()

        queries_to_run: List[str] = []
        for q in [query, *(extra_queries or [])]:
            clean = (q or "").strip()
            if clean and clean.lower() not in {x.lower() for x in queries_to_run}:
                queries_to_run.append(clean)
        if not queries_to_run:
            queries_to_run = ["Software Engineer"]

        src_low = (source_filter or "").strip().lower()
        items_to_insert: List[Dict[str, Any]] = []
        if src_low == "jobhai":
            import asyncio
            import httpx

            planned = build_jobhai_reefapi_queries()
            exa_urls = build_jobhai_exa_urls()
            use_query = "" if not (query or "").strip() or query.strip().lower() in ("software engineer", "software") else query.strip()
            offset = _JOBHAI_SYNC_CURSOR % max(1, len(planned))
            exa_offset = _JOBHAI_SYNC_CURSOR % max(1, len(exa_urls))
            if not use_query:
                _JOBHAI_SYNC_CURSOR = _JOBHAI_SYNC_CURSOR + 10
            async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
                batches = await asyncio.gather(
                    fetch_exa_jobhai_jobs(
                        client,
                        query=use_query,
                        api_key=exa_key,
                        max_pages=10,
                        offset=exa_offset if not use_query else 0,
                        livecrawl="preferred",
                    ),
                    fetch_reefapi_jobhai_jobs(
                        client,
                        query=use_query,
                        api_key=reefapi_key,
                        max_requests=4,
                        offset=offset if not use_query else 0,
                    ),
                    fetch_serpapi_jobhai_jobs(
                        client,
                        query=use_query,
                        api_key=serpapi_key,
                        max_requests=2,
                        offset=offset if not use_query else 0,
                    ),
                    fetch_searchapi_jobhai_jobs(client, use_query or "jobs", searchapi_key),
                    fetch_apify_jobhai_jobs(
                        client,
                        query=use_query or "software",
                        api_token=apify_token,
                        actor_id=apify_jobhai_actor_id or "getdataforme~job-hai-job-urls-listing",
                        max_results=10,
                    ),
                    return_exceptions=True,
                )
            for b in batches:
                if isinstance(b, list):
                    items_to_insert.extend(b)
        elif src_low == "workindia":
            import httpx

            wi_offset = _WORKINDIA_SYNC_CURSOR
            _WORKINDIA_SYNC_CURSOR += 18
            async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
                wi_items = await fetch_workindia_india(
                    client,
                    query=queries_to_run[0],
                    max_urls=18,
                    offset=wi_offset,
                )
                if not wi_items and exa_key:
                    wi_items = await fetch_exa_workindia_jobs(
                        client,
                        query=queries_to_run[0],
                        api_key=exa_key,
                        max_pages=18,
                        offset=wi_offset,
                        max_age_hours=24,
                    )
                items_to_insert.extend(wi_items)
        else:
            for idx, q in enumerate(queries_to_run[:3]):
                batch = await collect_all_india_jobs(
                    query=q,
                    jsearch_key=jsearch_key,
                    adzuna_app_id=adzuna_id,
                    adzuna_app_key=adzuna_key,
                    jooble_key=jooble_key,
                    careerjet_key=careerjet_key,
                    careerjet_locale=careerjet_locale,
                    careerjet_user_ip=careerjet_user_ip,
                    themuse_key=themuse_key,
                    apify_token=apify_token,
                    apify_naukri_actor_id=apify_naukri_actor_id,
                    apify_linkedin_actor_id=apify_linkedin_actor_id,
                    apify_jobhai_actor_id=apify_jobhai_actor_id,
                    searchapi_key=searchapi_key,
                    reefapi_key=reefapi_key,
                    serpapi_key=serpapi_key,
                    exa_key=exa_key,
                    include_static_sources=(idx == 0),
                )
                items_to_insert.extend(batch)

        inserted = 0
        existing_rows = (
            await db.execute(
                select(
                    Job.job_id,
                    Job.deduplication_hash,
                    Job.company_name,
                    Job.title,
                    Job.location,
                    Job.source_url,
                    Job.status,
                )
            )
        ).all()
        seen_hashes: set[str] = {r[1] for r in existing_rows if r[1]}
        seen_canon_keys: set[str] = set()
        seen_url_keys: set[str] = set()
        active_id_by_key: Dict[str, Any] = {}
        for jid, _, cname, jtitle, jloc, jurl, jstatus in existing_rows:
            if jstatus == "ACTIVE":
                ck = make_canonical_job_key(cname, jtitle, jloc)
                seen_canon_keys.add(ck)
                active_id_by_key[ck] = jid
                ukey = normalize_source_url(jurl)
                if ukey:
                    seen_url_keys.add(ukey)
                    active_id_by_key[ukey] = jid

        items_to_insert = await translate_job_items_to_english(items_to_insert)

        reseen_ids: List[Any] = []
        pending_updates: Dict[Any, Dict[str, Any]] = {}
        for item in items_to_insert:
            loc = item.get("location") or ""
            title = item.get("title") or ""
            desc = item.get("description") or ""
            is_rem = bool(item.get("is_remote"))
            if not is_india_or_global_remote_job(loc, title, desc, is_remote=is_rem):
                continue

            posted_at = item.get("posted_at") or datetime.utcnow()
            if is_job_expired_or_stale(posted_at, expiry=item.get("expiry"), max_age_days=90):
                continue

            company_clean = clean_company_name(item["company"])
            d_hash = make_dedup_hash(company_clean, title, loc)
            canon_key = make_canonical_job_key(company_clean, title, loc)
            url_key = normalize_source_url(item.get("source_url"))
            if (
                d_hash in seen_hashes
                or canon_key in seen_canon_keys
                or (url_key and url_key in seen_url_keys)
            ):
                existing_id = active_id_by_key.get(url_key) or active_id_by_key.get(canon_key)
                if existing_id:
                    reseen_ids.append(existing_id)
                    pending_updates[existing_id] = {
                        "title": title[:255],
                        "company_name": company_clean[:255],
                        "description": desc or title,
                        "location": loc[:255],
                        "is_remote": is_rem,
                        "salary_min": item.get("salary_min"),
                        "salary_max": item.get("salary_max"),
                        "source_url": (item.get("source_url") or "")[:1000],
                        "posted_at": posted_at,
                        "deduplication_hash": d_hash,
                    }
                continue
            seen_hashes.add(d_hash)
            seen_canon_keys.add(canon_key)
            if url_key:
                seen_url_keys.add(url_key)

            company = await _get_or_create_company(db, company_clean, item.get("domain", ""))
            source = await _get_or_create_source(db, item["source_name"], item.get("source_type", "API"))
            db.add(
                Job(
                    company_id=company.company_id,
                    source_id=source.source_id,
                    title=title[:255],
                    company_name=company_clean[:255],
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
                    posted_at=posted_at,
                    synced_at=datetime.utcnow(),
                )
            )
            inserted += 1

        updated = 0
        now_ts = datetime.utcnow()
        if pending_updates:
            upd_ids = list(pending_updates.keys())
            for i in range(0, len(upd_ids), 250):
                chunk_ids = upd_ids[i : i + 250]
                matched_jobs = (
                    await db.execute(select(Job).where(Job.job_id.in_(chunk_ids)))
                ).scalars().all()
                for job_obj in matched_jobs:
                    new_vals = pending_updates.get(job_obj.job_id)
                    if not new_vals:
                        continue
                    changed = False
                    if new_vals["title"] and new_vals["title"] != job_obj.title:
                        job_obj.title = new_vals["title"]
                        changed = True
                    if (
                        new_vals["company_name"]
                        and new_vals["company_name"] != "Company"
                        and new_vals["company_name"] != job_obj.company_name
                    ):
                        upd_comp = await _get_or_create_company(db, new_vals["company_name"], "")
                        job_obj.company_id = upd_comp.company_id
                        job_obj.company_name = new_vals["company_name"]
                        changed = True
                    if new_vals["location"] and new_vals["location"] != "India" and new_vals["location"] != job_obj.location:
                        job_obj.location = new_vals["location"]
                        changed = True
                    new_desc = new_vals["description"]
                    if new_desc and new_desc != job_obj.description and (
                        len(new_desc) >= len(job_obj.description or "") * 0.7 or not job_obj.description
                    ):
                        job_obj.description = new_desc
                        changed = True
                    if new_vals["salary_min"] is not None and new_vals["salary_min"] != job_obj.salary_min:
                        job_obj.salary_min = new_vals["salary_min"]
                        changed = True
                    if new_vals["salary_max"] is not None and new_vals["salary_max"] != job_obj.salary_max:
                        job_obj.salary_max = new_vals["salary_max"]
                        changed = True
                    if bool(new_vals["is_remote"]) != bool(job_obj.is_remote):
                        job_obj.is_remote = bool(new_vals["is_remote"])
                        changed = True
                    if new_vals["posted_at"] and (
                        job_obj.posted_at is None or new_vals["posted_at"] > job_obj.posted_at
                    ):
                        job_obj.posted_at = new_vals["posted_at"]
                        changed = True
                    new_url = new_vals["source_url"]
                    if new_url and new_url != job_obj.source_url:
                        is_upgrade = (
                            ("-jid" in new_url.lower() and "-jid" not in (job_obj.source_url or "").lower())
                            or ("/jobs/" in new_url.lower() and "/jobs/" not in (job_obj.source_url or "").lower())
                        )
                        if is_upgrade:
                            job_obj.source_url = new_url
                            changed = True
                    if changed and new_vals["deduplication_hash"] not in seen_hashes:
                        seen_hashes.add(new_vals["deduplication_hash"])
                        job_obj.deduplication_hash = new_vals["deduplication_hash"]
                    job_obj.synced_at = now_ts
                    if changed:
                        updated += 1
        elif reseen_ids:
            unique_reseen = list(dict.fromkeys(reseen_ids))
            for i in range(0, len(unique_reseen), 500):
                await db.execute(
                    update(Job).where(Job.job_id.in_(unique_reseen[i : i + 500])).values(synced_at=now_ts)
                )
        if inserted or reseen_ids:
            await db.commit()
        expired_count = await JobService.expire_stale_jobs(db, days=90)
        reconcile_stats = await JobService.reconcile_live_jobs(
            db,
            verify_limit=verify_limit,
            source_filter=source_filter,
        )
        removed = expired_count + int(reconcile_stats.get("removed", 0))
        return {
            "inserted": inserted,
            "updated": updated,
            "removed": removed,
            "checked": int(reconcile_stats.get("checked", 0)),
        }

    @staticmethod
    async def sync_external_sources(
        db: AsyncSession,
        query: str = "Software Engineer",
        extra_queries: Optional[List[str]] = None,
        verify_limit: int = 40,
        source_filter: Optional[str] = None,
    ) -> int:
        """Fetch live India-only jobs and remove expired/removed listings (returns inserted count)."""
        stats = await JobService.sync_external_sources_detailed(
            db,
            query=query,
            extra_queries=extra_queries,
            verify_limit=verify_limit,
            source_filter=source_filter,
        )
        return int(stats["inserted"])

    @staticmethod
    async def get_user_target_roles(db: AsyncSession, user: User) -> List[str]:
        profile, _ = await MatchingService.get_candidate_context(db, user)
        return parse_target_roles(profile.target_role if profile else None)

    @staticmethod
    def _apply_sql_filters(
        stmt,
        location: Optional[str],
        remote: Optional[bool],
        query: Optional[str] = None,
        source_filter: Optional[str] = None,
        user_id: Optional[Any] = None,
        max_age_days: int = 90,
    ):
        cutoff = datetime.utcnow() - timedelta(days=max_age_days)
        stmt = stmt.where(Job.status == "ACTIVE", Job.posted_at >= cutoff)
        if user_id is not None:
            stmt = stmt.where(or_(Job.created_by_user_id.is_(None), Job.created_by_user_id == user_id))
        else:
            stmt = stmt.where(Job.created_by_user_id.is_(None))
        if remote is True:
            stmt = stmt.where(Job.is_remote.is_(True))
        if location and location.strip():
            loc_terms = [part.strip() for part in re.split(r"[,/]", location) if part.strip()]
            if loc_terms:
                stmt = stmt.where(or_(*[Job.location.ilike(f"%{term}%") for term in loc_terms]))
        q_low = (query or "").strip().lower()
        if q_low:
            like_q = f"%{q_low}%"
            stmt = stmt.where(
                or_(
                    Job.title.ilike(like_q),
                    Company.name.ilike(like_q),
                    Job.company_name.ilike(like_q),
                    Job.description.ilike(like_q),
                )
            )
        src_low = (source_filter or "").strip().lower()
        if src_low:
            if src_low == "apify":
                stmt = stmt.where(
                    or_(
                        JobSource.source_name.ilike("%naukri%"),
                        Job.source_platform.ilike("%naukri%"),
                        JobSource.source_name.ilike("%linkedin%"),
                        Job.source_platform.ilike("%linkedin%"),
                    )
                )
            else:
                like_s = f"%{src_low}%"
                like_s_compact = f"%{src_low.replace(' ', '')}%"
                stmt = stmt.where(
                    or_(
                        JobSource.source_name.ilike(like_s),
                        Job.source_platform.ilike(like_s),
                        JobSource.source_name.ilike(like_s_compact),
                        Job.source_platform.ilike(like_s_compact),
                    )
                )
        return stmt

    @staticmethod
    async def _fetch_candidate_rows(
        db: AsyncSession,
        location: Optional[str],
        remote: Optional[bool],
        query: Optional[str] = None,
        source_filter: Optional[str] = None,
        user_id: Optional[Any] = None,
    ):
        stmt = (
            select(Job, Company, JobSource)
            .outerjoin(Company, Job.company_id == Company.company_id)
            .outerjoin(JobSource, Job.source_id == JobSource.source_id)
        )
        stmt = JobService._apply_sql_filters(
            stmt,
            location=location,
            remote=remote,
            query=query,
            source_filter=source_filter,
            user_id=user_id,
        )
        stmt = stmt.order_by(Job.posted_at.desc()).limit(_MAX_CANDIDATE_SCAN)
        res = await db.execute(stmt)
        return res.all()

    @staticmethod
    async def search_jobs_paginated(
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
        page: int = 1,
        page_size: int = 20,
        auto_sync_if_low: bool = True,
    ) -> Dict[str, Any]:
        global _LAST_EXPIRY_RUN
        now = datetime.utcnow()
        if _LAST_EXPIRY_RUN is None or (now - _LAST_EXPIRY_RUN) >= timedelta(hours=1):
            _LAST_EXPIRY_RUN = now
            await JobService.expire_stale_jobs(db, days=90)

        await JobService.ensure_seed_jobs(db)
        profile, resume = await MatchingService.get_candidate_context(db, user)
        target_role_str = profile.target_role if profile else None
        target_roles = parse_target_roles(target_role_str)

        q_low = query.strip().lower() if query else ""
        loc_terms = [part.strip().lower() for part in re.split(r"[,/]", location or "") if part.strip()]
        src_low = source_filter.strip().lower() if source_filter else ""

        def _source_matches(source_name: str, filter_low: str) -> bool:
            if not filter_low:
                return True
            s_low = (source_name or "").lower()
            if filter_low == "apify":
                return "naukri" in s_low or "linkedin" in s_low
            return (
                filter_low in s_low
                or filter_low.replace(" ", "") in s_low.replace(" ", "")
            )

        def _filter_rows(raw_rows):
            matched = []
            seen_canon: set[str] = set()
            seen_urls: set[str] = set()
            for job, company, source in raw_rows:
                if job.status != "ACTIVE" or is_job_expired_or_stale(job.posted_at, max_age_days=90):
                    continue
                company_name = clean_company_name(
                    (company.name if company else None) or job.company_name or "Company"
                )
                source_name = (source.source_name if source else None) or job.source_platform or "Direct Portal"

                if india_only and not is_india_or_global_remote_job(
                    job.location or "", job.title, job.description, is_remote=bool(job.is_remote)
                ):
                    continue
                if match_roles and target_role_str and not q_low and not matches_target_roles(job.title, job.description, target_role_str):
                    continue
                if q_low and q_low not in job.title.lower() and q_low not in company_name.lower() and q_low not in job.description.lower():
                    continue
                if loc_terms and not any(term in (job.location or "").lower() for term in loc_terms):
                    continue
                if remote is True and not job.is_remote:
                    continue
                if not _source_matches(source_name, src_low):
                    continue
                canon_key = make_canonical_job_key(company_name, job.title, job.location)
                url_key = normalize_source_url(job.source_url)
                if canon_key in seen_canon or (url_key and url_key in seen_urls):
                    continue
                seen_canon.add(canon_key)
                if url_key:
                    seen_urls.add(url_key)
                matched.append((job, company_name, source_name))
            return matched

        rows = await JobService._fetch_candidate_rows(
            db, location, remote, query=query, source_filter=source_filter, user_id=user.user_id
        )
        filtered = _filter_rows(rows)

        auto_synced = 0
        if auto_sync_if_low and len(filtered) < 5 and src_low in ("", "workindia", "jobhai") and remote is not True:
            sync_term = (query or "").strip() or (target_roles[0] if target_roles else "Software Engineer")
            auto_synced = await JobService._maybe_sync_on_demand(
                db, sync_term, source_filter=source_filter
            )
            if auto_synced > 0:
                rows = await JobService._fetch_candidate_rows(
                    db, location, remote, query=query, source_filter=source_filter, user_id=user.user_id
                )
                filtered = _filter_rows(rows)

        saved_res = await db.execute(select(SavedJob.job_id).where(SavedJob.user_id == user.user_id))
        saved_ids = {str(jid) for jid in saved_res.scalars().all()}

        candidate_ctx = build_candidate_match_context(profile, resume, precompute_lexical=True)
        scored: List[dict] = []
        for job, company_name, source_name in filtered:
            ui_title, ui_company, ui_location, ui_desc = ensure_english_ui_job_fields(
                job.title, company_name, job.location, job.description, job.source_url
            )
            scores = compute_job_scores(
                ui_title,
                ui_desc,
                ui_location,
                bool(job.is_remote),
                job.min_yoe or 0,
                profile,
                resume,
                use_neural=False,
                candidate_context=candidate_ctx,
            )
            if scores["best_match_score"] < min_score:
                continue

            scored.append(
                {
                    "job_id": str(job.job_id),
                    "title": ui_title,
                    "company_id": str(job.company_id) if job.company_id else None,
                    "company_name": ui_company,
                    "source_name": source_name,
                    "source_url": job.source_url,
                    "location": ui_location,
                    "is_remote": bool(job.is_remote),
                    "min_yoe": job.min_yoe,
                    "salary_min": float(job.salary_min) if job.salary_min else None,
                    "salary_max": float(job.salary_max) if job.salary_max else None,
                    "description": ui_desc,
                    "posted_at": job.posted_at.isoformat() if job.posted_at else None,
                    "is_saved": str(job.job_id) in saved_ids,
                    **scores,
                }
            )

        if sort_by == "ats_score":
            scored.sort(key=lambda x: x["ats_score"], reverse=True)
        elif sort_by == "recent":
            scored.sort(key=lambda x: x["posted_at"] or "", reverse=True)
        else:
            scored.sort(key=lambda x: x["best_match_score"], reverse=True)

        total = len(scored)
        # Report true DB total instead of capping the badge at _MAX_CANDIDATE_SCAN (300)
        if not (match_roles and target_role_str and not q_low) and min_score <= 0 and len(rows) >= _MAX_CANDIDATE_SCAN:
            count_stmt = (
                select(func.count(Job.job_id))
                .outerjoin(Company, Job.company_id == Company.company_id)
                .outerjoin(JobSource, Job.source_id == JobSource.source_id)
            )
            count_stmt = JobService._apply_sql_filters(
                count_stmt,
                location=location,
                remote=remote,
                query=query,
                source_filter=source_filter,
                user_id=user.user_id,
            )
            db_total = int((await db.execute(count_stmt)).scalar() or 0)
            if db_total > total:
                total = db_total
        safe_page_size = max(1, min(100, page_size))
        total_pages = max(1, math.ceil(len(scored) / safe_page_size)) if scored else 1
        safe_page = max(1, min(page, total_pages))
        start = (safe_page - 1) * safe_page_size
        page_items = scored[start : start + safe_page_size]
        for item in page_items:
            item["description"] = strip_html(item["description"])

        return {
            "jobs": page_items,
            "total": total,
            "page": safe_page,
            "page_size": safe_page_size,
            "total_pages": total_pages,
            "target_roles": target_roles,
            "auto_synced": auto_synced,
        }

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
        data = await JobService.search_jobs_paginated(
            db=db,
            user=user,
            query=query,
            location=location,
            remote=remote,
            source_filter=source_filter,
            min_score=min_score,
            sort_by=sort_by,
            india_only=india_only,
            match_roles=match_roles,
            page=1,
            page_size=100,
            auto_sync_if_low=False,
        )
        return data["jobs"]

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
