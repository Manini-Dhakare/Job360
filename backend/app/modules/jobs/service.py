"""Job Exploration & Multi-Source Aggregation Service (Module 3)"""
import asyncio
import hashlib
import math
import os
import re
import uuid
from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.embeddings import embedding_engine
from app.core.config import settings
from app.modules.auth.models import User
from app.modules.jobs.aggregators import (
    collect_all_india_jobs,
    collect_all_remote_jobs,
    extract_required_yoe,
    is_india_job,
    is_strictly_remote_job,
    strip_html,
)
from app.modules.jobs.models import Company, Job, JobSource, SavedJob
from app.modules.jobs.portals import (
    ALL_CANONICAL_INDIA_DROPDOWN_LOWERS,
    ALL_CANONICAL_INTERNATIONAL_DROPDOWN_LOWERS,
    ALL_CANONICAL_REMOTE_DROPDOWN_LOWERS,
    ALL_INDIA_ALIASES,
    ALL_INTERNATIONAL_ALIASES,
    ALL_INTERNATIONAL_VALUE,
    ALL_JOBS_ALIASES,
    ALL_JOBS_VALUE,
    COMPANY_PORTALS_VALUE,
    GLOBAL_REMOTE_ALIASES,
    INDIA_PORTAL_DEFS,
    INTERNATIONAL_PORTAL_DEFS,
    OTHER_INTERNATIONAL_PORTALS_VALUE,
    OTHER_REMOTE_PORTALS_VALUE,
    REMOTE_PORTAL_DEFS,
    build_sql_india_predicate,
    build_sql_international_predicate,
    build_sql_source_predicate,
    build_sql_strict_remote_predicate,
    canonicalize_raw_source,
    is_international_portal_filter,
    is_remote_portal_filter,
    matches_source_bucket,
    resolve_portal_def,
)
from app.modules.matching.service import (
    MatchingService,
    ROLE_KEYWORDS_MAP,
    build_candidate_match_context,
    compute_job_scores,
    matches_target_roles,
    parse_target_roles,
)


def make_dedup_hash(company: str, title: str, location: str, extra_key: str = "") -> str:
    base = f"{company.strip().lower()}|{title.strip().lower()}|{location.strip().lower()}"
    raw = f"{base}|{extra_key.strip().lower()}" if extra_key and extra_key.strip() else base
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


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
        "description": """Design resilient distributed payment systems using Python, Go, PostgreSQL, Redis, Kafka, Microservices, Docker, and AWS. Experience with high-throughput REST APIs and idempotent ledgers. About the Role

We are seeking a highly motivated Backend Engineer to design, develop, maintain, and optimize scalable backend systems that power modern web and mobile applications. The ideal candidate will have experience building robust APIs, distributed systems, cloud-native services, and data-driven applications.

The Backend Engineer will collaborate with product managers, frontend developers, DevOps engineers, QA teams, and stakeholders to deliver reliable software solutions.

Key Responsibilities
Backend Development
Design and develop scalable backend applications.
Build RESTful APIs and microservices.
Implement business logic efficiently.
Develop reusable components.
Maintain coding standards.
Optimize application performance.
Design application architecture.
Implement service integrations.
Develop backend frameworks.
Ensure code quality.
API Development
Create REST APIs.
Develop GraphQL APIs.
Maintain API documentation.
Handle API versioning.
Implement authentication mechanisms.
Create authorization layers.
Design API contracts.
Integrate third-party APIs.
Monitor API performance.
Optimize API response times.

Database Engineering
Design normalized relational schemas in PostgreSQL.
Write optimized SQL queries and tune slow execution plans.
Manage database migrations safely in production.
Implement Redis caching strategies for low-latency reads.
Ensure transactional consistency and idempotent payment ledgers.
Configure read replicas and connection pooling.
Handle high-volume batch writes and archival pipelines.
Implement optimistic and pessimistic locking where required.
Ensure backup and disaster-recovery readiness.
Support analytical query workloads without impacting OLTP paths.

Distributed Systems & Messaging
Architect event-driven workflows using Apache Kafka.
Build fault-tolerant consumers with dead-letter queues and retries.
Implement distributed locks, rate limiting, and circuit breakers.
Prevent duplicate payment execution via idempotency keys.
Handle backpressure across asynchronous worker pools.
Design horizontally scalable stateless backend services.
Manage service discovery and inter-service RPC timeouts.
Ensure graceful degradation during downstream outages.
Coordinate distributed transactions via Saga / outbox patterns.
Profile tail latency (p95 / p99) under peak payment traffic.

Cloud Infrastructure & DevOps
Containerize services cleanly with multi-stage Docker builds.
Deploy and scale workloads on Kubernetes clusters.
Automate CI/CD pipelines with GitHub Actions and Jenkins.
Provision infrastructure as code using Terraform.
Manage IAM roles, secrets, and VPC networking on AWS / GCP / Azure.
Configure zero-downtime rolling and blue-green deployments.
Maintain structured logging, metrics, and distributed tracing.
Set up alerting SLOs and automated incident runbooks.
Optimize cloud compute, storage, and egress costs.
Conduct capacity planning and load testing before peak events.

Security & Compliance
Apply OWASP API Top 10 best practices across every endpoint.
Implement JWT, OAuth2, and mutual TLS service-to-service auth.
Enforce role-based access control (RBAC) and least privilege.
Encrypt sensitive PII and financial tokens in transit and at rest.
Sanitize inputs, validate payloads strictly, and prevent injection.
Maintain tamper-evident audit logs for financial operations.
Rotate credentials, webhook secrets, and signing keys safely.
Participate in threat modeling and periodic security audits.
Ensure strict PCI-DSS and data-privacy compliance in payments.
Follow secure coding and dependency vulnerability scanning practices.

Testing, Reliability & Collaboration
Write comprehensive unit, integration, and contract tests.
Build deterministic mocks for external payment gateways and webhooks.
Conduct thorough peer code reviews focused on correctness and clarity.
Participate in architecture RFCs and technical design reviews.
Mentor junior engineers and share debugging best practices.
Partner closely with Product, Frontend, Mobile, and Data teams.
Document APIs, system diagrams, and operational runbooks.
Lead blameless postmortems and drive systemic reliability fixes.
Participate in rotating on-call schedules with clear escalation paths.
Continuously simplify legacy bottlenecks without breaking SLA contracts.

Preferred Qualifications
3-6+ years of hands-on experience building production backend systems.
Strong proficiency in Python (FastAPI / Django) and/or Go.
Deep knowledge of PostgreSQL, Redis, and asynchronous messaging (Kafka).
Proven experience running containerized microservices in Kubernetes on AWS.
Solid foundation in data structures, algorithms, concurrency, and system design.
Bachelor's or Master's degree in Computer Science or equivalent practical experience.

Tech Stack Summary
Languages & Frameworks

✅ Python
✅ Go
✅ FastAPI
✅ REST & GraphQL APIs
✅ Microservices

Cloud & Containers

✅ AWS
✅ Azure
✅ GCP
✅ Kubernetes
✅ Docker

Databases

✅ PostgreSQL
✅ MySQL
✅ MongoDB
✅ Redis

DevOps

✅ Git
✅ Jenkins
✅ GitHub Actions
✅ Terraform
✅ Monitoring

Security

✅ OWASP
✅ JWT
✅ OAuth2
✅ Secure Coding""",
    },
    {
        "company": "Microsoft",
        "domain": "microsoft.com",
        "industry": "Cloud & AI",
        "source_name": "LinkedIn India",
        "source_type": "PARTNER",
        "title": "Full-Stack AI Engineer (React, FastAPI, PyTorch)",
        "location": "Hyderabad, India (Hybrid)",
        "is_remote": False,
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
        "is_remote": False,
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
        "is_remote": False,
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
        "is_remote": False,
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
        try:
            async with db.begin_nested():
                company = Company(name=name, domain=domain, industry=industry)
                db.add(company)
        except IntegrityError:
            company = (await db.execute(select(Company).where(Company.name == name))).scalar_one()
    return company


async def _get_or_create_source(db: AsyncSession, source_name: str, source_type: str = "API") -> JobSource:
    res = await db.execute(select(JobSource).where(JobSource.source_name == source_name))
    source = res.scalars().first()
    if not source:
        try:
            async with db.begin_nested():
                source = JobSource(source_name=source_name, source_type=source_type, is_active=True)
                db.add(source)
        except IntegrityError:
            source = (await db.execute(select(JobSource).where(JobSource.source_name == source_name))).scalars().first()
    return source


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@dataclass(frozen=True)
class _CachedJobSnapshot:
    job_id: str
    title: str
    company_id: Optional[str]
    company_name: str
    source_name: str
    source_url: str
    location: str
    is_remote: bool
    min_yoe: int
    salary_min: Optional[float]
    salary_max: Optional[float]
    description: str
    posted_at_iso: Optional[str]

    @classmethod
    def from_orm(cls, job: Job, company_name: str, source_name: str) -> "_CachedJobSnapshot":
        return cls(
            job_id=str(job.job_id),
            title=job.title,
            company_id=str(job.company_id) if job.company_id else None,
            company_name=company_name,
            source_name=source_name,
            source_url=job.source_url,
            location=job.location,
            is_remote=bool(job.is_remote),
            min_yoe=job.min_yoe or 0,
            salary_min=float(job.salary_min) if job.salary_min else None,
            salary_max=float(job.salary_max) if job.salary_max else None,
            description=job.description or "",
            posted_at_iso=job.posted_at.isoformat() if job.posted_at else None,
        )


_RECENT_SYNC_CACHE: Dict[str, datetime] = {}
_SYNC_COOLDOWN = timedelta(minutes=15)
_LAST_EXPIRY_RUN: Optional[datetime] = None
_MAX_CANDIDATE_SCAN = 50000
_SMALL_EXACT_FILTER_LIMIT = 12000
_LARGE_SQL_SCORE_WINDOW = 500
_SEARCH_CACHE_TTL = timedelta(minutes=3)
_PORTAL_COUNTS_TTL = timedelta(minutes=15)
_CATALOG_FP_TTL = timedelta(seconds=30)
_SEARCH_CACHE_MAX = 128
_STRICT_REMOTE_CACHE: "OrderedDict[Tuple[str, bool], bool]" = OrderedDict()
_STRICT_REMOTE_CACHE_MAX = 40000
_CATALOG_FP_CACHE: Dict[int, Tuple[datetime, Tuple[Any, ...]]] = {}
_PUBLIC_PORTAL_COUNTS_CACHE: "OrderedDict[Tuple[Any, ...], Tuple[datetime, Tuple[int, Dict[str, int], Dict[str, int]]]]" = OrderedDict()
_PORTAL_COUNTS_CACHE: "OrderedDict[Tuple[Any, ...], Tuple[datetime, Dict[str, Any]]]" = OrderedDict()
# Cache entry: (cached_at, auto_synced, mode, total_count, payload, page_memo)
_SEARCH_RESULTS_CACHE: "OrderedDict[Tuple[Any, ...], Tuple[datetime, int, str, int, List[Any], Dict[Any, Any]]]" = OrderedDict()


def _candidate_cache_fingerprint(user: User, profile: Optional[Any], resume: Optional[Any]) -> str:
    """Build a deterministic fingerprint covering every user/profile/resume scoring input."""
    edu_rows = getattr(profile, "_education_rows", None) or [] if profile else []
    edu_sig = tuple(
        (
            (getattr(e, "degree", None) or "").strip().lower(),
            (getattr(e, "field_of_study", None) or "").strip().lower(),
            (getattr(e, "institution", None) or "").strip().lower(),
        )
        for e in edu_rows
    )
    prof_sig = (
        (
            profile.target_role or "",
            str(profile.yoe) if profile.yoe is not None else "",
            profile.location or "",
            profile.remote_pref or "",
            tuple(str(s) for s in (profile.skills or [])),
            edu_sig,
        )
        if profile
        else ()
    )
    if resume:
        raw_txt = resume.raw_text or ""
        raw_hash = hashlib.md5(raw_txt.encode("utf-8", errors="replace")).hexdigest()
        parsed = resume.parsed_json or {}
        res_sig = (
            str(resume.resume_id),
            len(raw_txt),
            raw_hash,
            parsed.get("ats", {}).get("ats_score"),
            tuple(str(s) for s in parsed.get("skills", [])),
        )
    else:
        res_sig = ()
    blob = repr((str(user.user_id), prof_sig, res_sig))
    return hashlib.md5(blob.encode("utf-8", errors="replace")).hexdigest()


async def _catalog_fingerprint(db: AsyncSession) -> Tuple[Any, ...]:
    """Read an index-only aggregate signature of ACTIVE jobs so sync/edits bust cache cleanly."""
    bind = db.get_bind()
    bind_id = id(bind) if bind is not None else 0
    bind_url = str(getattr(bind, "url", "")).lower() if bind is not None else ""
    db_name = getattr(getattr(bind, "url", None), "database", None) if bind is not None else None
    is_memory_db = db_name == ":memory:" or ":memory:" in bind_url or "%3amemory%3a" in bind_url
    now = datetime.utcnow()
    if not is_memory_db:
        memo = _CATALOG_FP_CACHE.get(bind_id)
        if memo is not None and (now - memo[0]) <= _CATALOG_FP_TTL:
            return memo[1]

    row = (
        await db.execute(
            select(
                func.count(Job.job_id),
                func.max(Job.posted_at),
            ).where(Job.status == "ACTIVE")
        )
    ).first()
    sig = (
        (bind_id, int(row[0] or 0), row[1].isoformat() if row[1] else None)
        if row
        else (bind_id, 0, None)
    )
    if not is_memory_db:
        _CATALOG_FP_CACHE[bind_id] = (now, sig)
    return sig


def _build_base_job_item(
    job: Any,
    company_name: str,
    source_name: str,
    scores: Dict[str, Any],
) -> Dict[str, Any]:
    """Assemble lightweight job result with unstripped description for lazy page rendering."""
    posted_iso = getattr(job, "posted_at_iso", None)
    if posted_iso is None and getattr(job, "posted_at", None):
        posted_iso = job.posted_at.isoformat()
    return {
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
        "_raw_desc": job.description,
        "posted_at": posted_iso,
        **scores,
    }


def _materialize_page_items(items: List[Dict[str, Any]], saved_ids: set[str]) -> List[dict]:
    """Strip HTML and resolve current bookmark status only for the paginated slice."""
    out: List[dict] = []
    for item in items:
        clean = {k: v for k, v in item.items() if k != "_raw_desc"}
        if "description" not in clean:
            clean["description"] = strip_html(item.get("_raw_desc") or "")
        clean["is_saved"] = item["job_id"] in saved_ids
        out.append(clean)
    return out


_PORTAL_SYNC_SOURCES = frozenset(
    {
        "sulekha",
        "quikr",
        "quikrjobs",
        "manpowergroup",
        "manpowergroup india",
        "manpowergroup services india",
        "jobhai",
        "job hai",
        "placement",
        "placementindia",
        "placement india",
        "ncs",
        "national career service",
        "teamlease",
        "teamlease digital",
        "randstad",
        "randstad india",
        "randstand",
        "ciel",
        "ciel hr",
        "cielhr",
        "michael page",
        "michael page india",
        "jora",
        "jora india",
        "vahan",
        "apprenticeship",
        "apprenticeship india",
        "naps",
        "timesjobs",
        "timesjobs fresher",
        "timesjobs.com",
        "international timesjobs",
        "timesjobs global",
        "timesjobs (global)",
        "timesjobs international",
        "unstop",
        "unstop jobs",
        "unstop internships",
        "internshala",
        "internshala.com",
        "adzuna",
        "adzuna india",
        "jooble",
        "jooble india",
        "greenhouse",
        "greenhouse ats",
        "lever",
        "lever ats",
    }
)


def _normalize_source_filter(source_filter: Optional[str]) -> Tuple[str, str]:
    """Normalize portal aliases (e.g. 'JobHai' -> 'Job Hai') via canonical portal taxonomy."""
    raw = (source_filter or "").strip()
    low = raw.lower()
    if not low or low in ALL_JOBS_ALIASES or low in ALL_INDIA_ALIASES or low in GLOBAL_REMOTE_ALIASES:
        return (raw, low)
    pdef = resolve_portal_def(raw)
    if pdef is not None:
        return (pdef.value, pdef.value.lower())
    return (raw, low)


_GLOBAL_REMOTE_DISPLAY_NAMES = (
    "Himalayas Remote",
    "Jobicy Remote",
    "We Work Remotely",
    "Greenhouse Remote ATS",
    "Arbeitnow Remote",
    "RemoteOK",
    "Working Nomads Remote",
    "Remotive Remote",
    "Adzuna Remote",
    "Jobspresso",
    "DailyRemote",
    "Jobgether",
    "NoDesk",
)

_TRUSTED_REMOTE_DISPLAY_NAMES = frozenset(
    {
        "Himalayas Remote",
        "Jobicy Remote",
        "We Work Remotely",
        "RemoteOK",
        "Working Nomads Remote",
        "Remotive Remote",
        "Jobspresso",
        "DailyRemote",
        "NoDesk",
    }
)

_GLOBAL_REMOTE_ALIASES = GLOBAL_REMOTE_ALIASES
_ALL_INDIA_ALIASES = ALL_INDIA_ALIASES

_REMOTE_PORTAL_SYNC_SOURCES = GLOBAL_REMOTE_ALIASES | ALL_CANONICAL_REMOTE_DROPDOWN_LOWERS


class JobService:
    """Service layer for multi-portal & company career portal job aggregation."""

    @staticmethod
    async def expire_stale_jobs(db: AsyncSession, days: int = 90) -> int:
        """Close active listings not posted or synced within `days` so active jobs stay visible."""
        cutoff = datetime.utcnow() - timedelta(days=days)
        res = await db.execute(
            update(Job)
            .where(
                Job.status == "ACTIVE",
                Job.posted_at < cutoff,
                or_(Job.synced_at.is_(None), Job.synced_at < cutoff),
            )
            .values(status="CLOSED")
        )
        closed = int(res.rowcount or 0)
        if closed > 0:
            await db.commit()
            _SEARCH_RESULTS_CACHE.clear()
            _PORTAL_COUNTS_CACHE.clear()
            _PUBLIC_PORTAL_COUNTS_CACHE.clear()
            _CATALOG_FP_CACHE.clear()
        return closed

    @staticmethod
    async def _maybe_sync_on_demand(
        db: AsyncSession, sync_query: str, source_filter: Optional[str] = None
    ) -> int:
        """Run a throttled live fetch for a rare/new role or search query (15-min cooldown)."""
        src_low = (source_filter or "").strip().lower()
        default_q = "remote_global" if src_low in _REMOTE_PORTAL_SYNC_SOURCES else "software engineer"
        key = f"{src_low}:{(sync_query or default_q).strip().lower()}"
        now = datetime.utcnow()
        last = _RECENT_SYNC_CACHE.get(key)
        if last and (now - last) < _SYNC_COOLDOWN:
            return 0
        if len(_RECENT_SYNC_CACHE) >= 100:
            _RECENT_SYNC_CACHE.clear()
        _RECENT_SYNC_CACHE[key] = now
        return await JobService.sync_external_sources(
            db,
            query=sync_query,
            source_filter=source_filter,
            scope="remote_global" if src_low in _REMOTE_PORTAL_SYNC_SOURCES else "india",
        )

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
    async def sync_external_sources(
        db: AsyncSession,
        query: str = "Software Engineer",
        extra_queries: Optional[List[str]] = None,
        source_filter: Optional[str] = None,
        scope: str = "india",
    ) -> int:
        """Fetch live India or Global Remote jobs across ATS feeds, remote boards, and configured APIs."""
        jsearch_key = (settings.JSEARCH_RAPIDAPI_KEY or os.getenv("JSEARCH_RAPIDAPI_KEY", "")).strip()
        openweb_jsearch_key = (settings.OPENWEB_JSEARCH_API_KEY or os.getenv("OPENWEB_JSEARCH_API_KEY", "")).strip()
        adzuna_id = (settings.ADZUNA_APP_ID or os.getenv("ADZUNA_APP_ID", "")).strip()
        adzuna_key = (settings.ADZUNA_APP_KEY or os.getenv("ADZUNA_APP_KEY", "")).strip()
        jooble_key = (settings.JOOBLE_API_KEY or os.getenv("JOOBLE_API_KEY", "")).strip()

        src_low = (source_filter or "").strip().lower()
        scope_low = (scope or "india").strip().lower()
        is_remote_global = scope_low == "remote_global" or src_low in _REMOTE_PORTAL_SYNC_SOURCES

        if is_remote_global:
            remote_q = (query or "").strip()
            if remote_q.lower() in ("software engineer", "jobs", "remote", "global remote", "other remote portals"):
                remote_q = ""
            remote_sync_src = "Global Remote" if src_low == OTHER_REMOTE_PORTALS_VALUE.lower() else source_filter
            items_to_insert = list(
                await collect_all_remote_jobs(
                    query=remote_q,
                    adzuna_app_id=adzuna_id,
                    adzuna_app_key=adzuna_key,
                    source_filter=remote_sync_src,
                )
            )
        else:
            india_sync_src = None if (src_low in _ALL_INDIA_ALIASES or src_low in ALL_JOBS_ALIASES) else source_filter
            queries_to_run: List[str] = []
            for q in [query, *(extra_queries or [])]:
                clean = (q or "").strip()
                if clean and clean.lower() not in {x.lower() for x in queries_to_run}:
                    queries_to_run.append(clean)
            if not queries_to_run:
                queries_to_run = ["Software Engineer"]

            if src_low in _PORTAL_SYNC_SOURCES:
                selected_queries = queries_to_run[:1]
            elif jsearch_key or openweb_jsearch_key or adzuna_id or jooble_key:
                selected_queries = queries_to_run[:3]
            else:
                selected_queries = queries_to_run[:1]

            if len(selected_queries) == 1:
                items_to_insert = list(
                    await collect_all_india_jobs(
                        query=selected_queries[0],
                        jsearch_key=jsearch_key,
                        openweb_jsearch_key=openweb_jsearch_key,
                        adzuna_app_id=adzuna_id,
                        adzuna_app_key=adzuna_key,
                        jooble_key=jooble_key,
                        include_static_feeds=True,
                        include_openweb_portals=True,
                        source_filter=india_sync_src,
                    )
                )
            else:
                batches = await asyncio.gather(
                    *(
                        collect_all_india_jobs(
                            query=q,
                            jsearch_key=jsearch_key,
                            openweb_jsearch_key=openweb_jsearch_key,
                            adzuna_app_id=adzuna_id,
                            adzuna_app_key=adzuna_key,
                            jooble_key=jooble_key,
                            include_static_feeds=(idx == 0),
                            include_openweb_portals=(idx == 0),
                            source_filter=india_sync_src,
                        )
                        for idx, q in enumerate(selected_queries)
                    ),
                    return_exceptions=True,
                )
                items_to_insert = []
                for batch in batches:
                    if isinstance(batch, list):
                        items_to_insert.extend(batch)

        # Deduplicate & validate candidates before DB roundtrips
        candidates: List[Tuple[str, Dict[str, Any], str, str, str, str, int]] = []
        seen_hashes: set[str] = set()
        for item in items_to_insert:
            loc = (item.get("location") or "").strip()
            title = (item.get("title") or "").strip()
            desc = item.get("description") or ""
            source_raw = (item.get("source_name") or "API").strip()[:100] or "API"
            if not title:
                continue
            if is_remote_global:
                trusted_board = source_raw in _TRUSTED_REMOTE_DISPLAY_NAMES
                if not is_strictly_remote_job(title, loc, desc, trusted_remote_board=trusted_board):
                    continue
            elif src_low not in ("timesjobs", "timesjobs fresher", "timesjobs.com", "international timesjobs", "timesjobs global"):
                if not is_india_job(loc, title, desc):
                    continue
                if (
                    not bool(item.get("is_remote"))
                    and (
                        loc.lower().startswith(("remote,", "remote -", "work from home", "home based - worldwide"))
                        or loc.lower() == "worldwide"
                    )
                ):
                    item["is_remote"] = True
            elif loc.lower().startswith(("remote,", "remote -")) or loc.lower() in ("remote", "anywhere"):
                item["is_remote"] = True

            company_raw = (item.get("company") or "Company").strip()[:255] or "Company"
            raw_yoe = item.get("min_yoe")
            resolved_yoe = (
                max(0, min(20, int(raw_yoe)))
                if raw_yoe is not None
                else extract_required_yoe(title, desc)
            )
            extra_dedup_key = str(item.get("external_id") or "").strip()
            if not extra_dedup_key and source_raw.lower() == "timesjobs":
                extra_dedup_key = str(item.get("source_url") or "").split("&source=")[0].strip()
            d_hash = make_dedup_hash(company_raw, title, loc, extra_key=extra_dedup_key)
            if d_hash in seen_hashes:
                continue
            seen_hashes.add(d_hash)
            if is_remote_global:
                trusted_board = source_raw in _TRUSTED_REMOTE_DISPLAY_NAMES
                if len(_STRICT_REMOTE_CACHE) >= _STRICT_REMOTE_CACHE_MAX:
                    _STRICT_REMOTE_CACHE.popitem(last=False)
                _STRICT_REMOTE_CACHE[(d_hash, trusted_board)] = True
            candidates.append((d_hash, item, loc, title, desc, company_raw, resolved_yoe))

        if not candidates:
            await JobService.expire_stale_jobs(db, days=90)
            return 0

        # Batch fetch existing hashes, companies, and sources for O(N) fast bulk ingestion
        existing_by_hash: Dict[str, Job] = {}
        all_hashes = [c[0] for c in candidates]
        for idx in range(0, len(all_hashes), 400):
            chunk = all_hashes[idx : idx + 400]
            res = await db.execute(select(Job).where(Job.deduplication_hash.in_(chunk)))
            for row in res.scalars().all():
                existing_by_hash[row.deduplication_hash] = row

        needed_companies: Dict[str, str] = {}
        needed_sources: Dict[str, str] = {}
        to_insert: List[Tuple[str, Dict[str, Any], str, str, str, str, str, int]] = []
        now_utc = datetime.utcnow()
        updated_existing = False

        for d_hash, item, loc, title, desc, company_raw, resolved_yoe in candidates:
            existing_job = existing_by_hash.get(d_hash)
            if existing_job is not None:
                changed = False
                if desc and len(desc) > len(existing_job.description or ""):
                    existing_job.description = desc
                    changed = True
                if existing_job.min_yoe != resolved_yoe:
                    existing_job.min_yoe = resolved_yoe
                    changed = True
                if is_remote_global and not existing_job.is_remote:
                    existing_job.is_remote = True
                    changed = True
                if changed:
                    existing_job.synced_at = now_utc
                    updated_existing = True
                continue

            source_raw = (item.get("source_name") or "API").strip()[:100] or "API"
            needed_companies.setdefault(company_raw, (item.get("domain") or "")[:255])
            needed_sources.setdefault(source_raw, item.get("source_type", "API"))
            to_insert.append((d_hash, item, loc, title, desc, company_raw, source_raw, resolved_yoe))

        company_map: Dict[str, Company] = {}
        comp_names = list(needed_companies.keys())
        for idx in range(0, len(comp_names), 400):
            chunk = comp_names[idx : idx + 400]
            res = await db.execute(select(Company).where(Company.name.in_(chunk)))
            for comp in res.scalars().all():
                company_map[comp.name] = comp

        for cname, domain in needed_companies.items():
            if cname not in company_map:
                comp = Company(name=cname, domain=domain, industry="Technology")
                db.add(comp)
                company_map[cname] = comp

        source_map: Dict[str, JobSource] = {}
        src_names = list(needed_sources.keys())
        for idx in range(0, len(src_names), 400):
            chunk = src_names[idx : idx + 400]
            res = await db.execute(select(JobSource).where(JobSource.source_name.in_(chunk)))
            for src in res.scalars().all():
                source_map[src.source_name] = src

        for sname, stype in needed_sources.items():
            if sname not in source_map:
                src = JobSource(source_name=sname, source_type=stype, is_active=True)
                db.add(src)
                source_map[sname] = src

        if to_insert:
            await db.flush()

        new_jobs: List[Job] = []
        for d_hash, item, loc, title, desc, company_raw, source_raw, resolved_yoe in to_insert:
            comp_obj = company_map[company_raw]
            src_obj = source_map[source_raw]
            is_rem_val = True if is_remote_global else bool(item.get("is_remote"))
            new_jobs.append(
                Job(
                    company_id=comp_obj.company_id,
                    source_id=src_obj.source_id,
                    title=title[:255],
                    company_name=company_raw,
                    description=desc or title,
                    location=loc[:255],
                    is_remote=is_rem_val,
                    min_yoe=resolved_yoe,
                    salary_min=item.get("salary_min"),
                    salary_max=item.get("salary_max"),
                    source_url=(item.get("source_url") or "")[:1000],
                    source_platform=source_raw,
                    deduplication_hash=d_hash,
                    status="ACTIVE",
                    posted_at=item.get("posted_at") or now_utc,
                    synced_at=now_utc,
                )
            )

        inserted = 0
        if new_jobs:
            try:
                async with db.begin_nested():
                    db.add_all(new_jobs)
                inserted = len(new_jobs)
            except IntegrityError:
                for job_obj in new_jobs:
                    try:
                        async with db.begin_nested():
                            db.add(job_obj)
                        inserted += 1
                    except IntegrityError:
                        continue

        if inserted or updated_existing:
            await db.commit()
            _SEARCH_RESULTS_CACHE.clear()
            _PORTAL_COUNTS_CACHE.clear()
            _PUBLIC_PORTAL_COUNTS_CACHE.clear()
            _CATALOG_FP_CACHE.clear()
        await JobService.expire_stale_jobs(db, days=90)
        return inserted

    @staticmethod
    async def _query_public_portal_counts(
        db: AsyncSession,
    ) -> Tuple[int, Dict[str, int], Dict[str, int], Dict[str, int]]:
        src_expr = func.lower(func.coalesce(Job.source_platform, JobSource.source_name, ""))
        india_pred = build_sql_india_predicate()
        intl_pred = build_sql_international_predicate()
        strict_remote_pred = build_sql_strict_remote_predicate()
        pub_vis = Job.created_by_user_id.is_(None)
        base_all_cnt = int(
            (
                await db.execute(
                    select(func.count(Job.job_id)).where(Job.status == "ACTIVE", pub_vis)
                )
            ).scalar()
            or 0
        )
        ind_rows = (
            await db.execute(
                select(src_expr, func.count(Job.job_id))
                .select_from(Job)
                .outerjoin(JobSource, Job.source_id == JobSource.source_id)
                .where(Job.status == "ACTIVE", Job.is_remote.is_(False), pub_vis, india_pred)
                .group_by(src_expr)
            )
        ).all()
        rem_rows = (
            await db.execute(
                select(src_expr, func.count(Job.job_id))
                .select_from(Job)
                .outerjoin(JobSource, Job.source_id == JobSource.source_id)
                .where(Job.status == "ACTIVE", pub_vis, strict_remote_pred)
                .group_by(src_expr)
            )
        ).all()
        intl_rows = (
            await db.execute(
                select(src_expr, func.count(Job.job_id))
                .select_from(Job)
                .outerjoin(JobSource, Job.source_id == JobSource.source_id)
                .where(Job.status == "ACTIVE", pub_vis, intl_pred)
                .group_by(src_expr)
            )
        ).all()

        base_ind_raw = {p.value: 0 for p in INDIA_PORTAL_DEFS}
        for raw_src, cnt in ind_rows:
            n = int(cnt or 0)
            canon = canonicalize_raw_source(raw_src, is_remote=False, is_india=True)
            base_ind_raw[canon] = base_ind_raw.get(canon, 0) + n

        base_rem_raw = {p.value: 0 for p in REMOTE_PORTAL_DEFS}
        for raw_src, cnt in rem_rows:
            n = int(cnt or 0)
            canon = canonicalize_raw_source(raw_src, is_remote=True)
            base_rem_raw[canon] = base_rem_raw.get(canon, 0) + n

        base_intl_raw = {p.value: 0 for p in INTERNATIONAL_PORTAL_DEFS}
        for raw_src, cnt in intl_rows:
            n = int(cnt or 0)
            canon = canonicalize_raw_source(raw_src, is_remote=False, is_india=False)
            base_intl_raw[canon] = base_intl_raw.get(canon, 0) + n

        return base_all_cnt, base_ind_raw, base_rem_raw, base_intl_raw

    @staticmethod
    def _build_portal_summary_payload(
        all_jobs_cnt: int,
        india_counts: Dict[str, int],
        remote_counts: Dict[str, int],
        intl_counts: Dict[str, int],
    ) -> Dict[str, Any]:
        all_india_count = sum(india_counts.values())
        all_remote_count = sum(remote_counts.values())
        all_international_count = sum(intl_counts.values())

        def _order_portal_items(defs, counts_map: Dict[str, int]) -> List[Dict[str, Any]]:
            populated = []
            catchalls = []
            zeros = []
            for p in defs:
                item = {"value": p.value, "label": p.label, "count": counts_map.get(p.value, 0)}
                if p.is_catchall:
                    catchalls.append(item)
                elif item["count"] > 0:
                    populated.append(item)
                else:
                    zeros.append(item)
            populated.sort(key=lambda x: (-x["count"], x["label"]))
            return [*populated, *catchalls, *zeros]

        return {
            "total_active": all_jobs_cnt,
            "all_jobs_count": all_jobs_cnt,
            "all_india_count": all_india_count,
            "all_remote_count": all_remote_count,
            "all_international_count": all_international_count,
            "india_portals": _order_portal_items(INDIA_PORTAL_DEFS, india_counts),
            "remote_portals": _order_portal_items(REMOTE_PORTAL_DEFS, remote_counts),
            "international_portals": _order_portal_items(INTERNATIONAL_PORTAL_DEFS, intl_counts),
        }

    @staticmethod
    async def get_portal_sources_summary(db: AsyncSession, user: Optional[User] = None) -> Dict[str, Any]:
        """Return canonical normalized India Non-Remote, Global Remote, and International portals with exact complete counts."""
        await JobService.ensure_seed_jobs(db)
        cat_fp = await _catalog_fingerprint(db)
        uid_key = str(user.user_id) if user is not None else "__public__"
        cache_key = (cat_fp, uid_key)
        now = datetime.utcnow()
        cached = _PORTAL_COUNTS_CACHE.get(cache_key)
        if cached is not None and (now - cached[0]) <= _PORTAL_COUNTS_TTL:
            _PORTAL_COUNTS_CACHE.move_to_end(cache_key)
            return cached[1]

        src_expr = func.lower(func.coalesce(Job.source_platform, JobSource.source_name, ""))
        india_pred = build_sql_india_predicate()
        intl_pred = build_sql_international_predicate()
        strict_remote_pred = build_sql_strict_remote_predicate()

        pub_entry = _PUBLIC_PORTAL_COUNTS_CACHE.get(cat_fp)
        if pub_entry is not None and (now - pub_entry[0]) <= _PORTAL_COUNTS_TTL:
            base_all_cnt, base_ind_raw, base_rem_raw, base_intl_raw = pub_entry[1]
            all_jobs_cnt = int(base_all_cnt)
            india_counts: Dict[str, int] = dict(base_ind_raw)
            remote_counts: Dict[str, int] = dict(base_rem_raw)
            intl_counts: Dict[str, int] = dict(base_intl_raw)
        else:
            base_all_cnt, base_ind_raw, base_rem_raw, base_intl_raw = await JobService._query_public_portal_counts(db)
            if len(_PUBLIC_PORTAL_COUNTS_CACHE) >= _SEARCH_CACHE_MAX:
                _PUBLIC_PORTAL_COUNTS_CACHE.popitem(last=False)
            _PUBLIC_PORTAL_COUNTS_CACHE[cat_fp] = (now, (base_all_cnt, base_ind_raw, base_rem_raw, base_intl_raw))
            all_jobs_cnt = int(base_all_cnt)
            india_counts = dict(base_ind_raw)
            remote_counts = dict(base_rem_raw)
            intl_counts = dict(base_intl_raw)

        # Merge user-private jobs cleanly via indexed created_by_user_id lookup (1 ms when empty)
        if user is not None:
            user_vis = Job.created_by_user_id == user.user_id
            u_all = int(
                (await db.execute(select(func.count(Job.job_id)).where(Job.status == "ACTIVE", user_vis))).scalar()
                or 0
            )
            if u_all > 0:
                all_jobs_cnt += u_all
                u_ind_rows = (
                    await db.execute(
                        select(src_expr, func.count(Job.job_id))
                        .select_from(Job)
                        .outerjoin(JobSource, Job.source_id == JobSource.source_id)
                        .where(Job.status == "ACTIVE", Job.is_remote.is_(False), user_vis, india_pred)
                        .group_by(src_expr)
                    )
                ).all()
                for raw_src, cnt in u_ind_rows:
                    canon = canonicalize_raw_source(raw_src, is_remote=False, is_india=True)
                    india_counts[canon] = india_counts.get(canon, 0) + int(cnt or 0)

                u_rem_rows = (
                    await db.execute(
                        select(src_expr, func.count(Job.job_id))
                        .select_from(Job)
                        .outerjoin(JobSource, Job.source_id == JobSource.source_id)
                        .where(Job.status == "ACTIVE", user_vis, strict_remote_pred)
                        .group_by(src_expr)
                    )
                ).all()
                for raw_src, cnt in u_rem_rows:
                    canon = canonicalize_raw_source(raw_src, is_remote=True)
                    remote_counts[canon] = remote_counts.get(canon, 0) + int(cnt or 0)

                u_intl_rows = (
                    await db.execute(
                        select(src_expr, func.count(Job.job_id))
                        .select_from(Job)
                        .outerjoin(JobSource, Job.source_id == JobSource.source_id)
                        .where(Job.status == "ACTIVE", user_vis, intl_pred)
                        .group_by(src_expr)
                    )
                ).all()
                for raw_src, cnt in u_intl_rows:
                    canon = canonicalize_raw_source(raw_src, is_remote=False, is_india=False)
                    intl_counts[canon] = intl_counts.get(canon, 0) + int(cnt or 0)

        summary = JobService._build_portal_summary_payload(all_jobs_cnt, india_counts, remote_counts, intl_counts)
        if len(_PORTAL_COUNTS_CACHE) >= _SEARCH_CACHE_MAX:
            _PORTAL_COUNTS_CACHE.popitem(last=False)
        _PORTAL_COUNTS_CACHE[cache_key] = (now, summary)
        return summary

    @staticmethod
    async def get_user_target_roles(db: AsyncSession, user: User) -> List[str]:
        profile, _ = await MatchingService.get_candidate_context(db, user)
        return parse_target_roles(profile.target_role if profile else None)

    @staticmethod
    async def _fetch_candidate_rows(
        db: AsyncSession,
        location: Optional[str],
        remote: Optional[bool],
        query: Optional[str] = None,
        source_filter: Optional[str] = None,
        user_id: Optional[Any] = None,
        effective_international: bool = False,
    ):
        stmt = (
            select(Job, Company, JobSource)
            .outerjoin(Company, Job.company_id == Company.company_id)
            .outerjoin(JobSource, Job.source_id == JobSource.source_id)
            .where(Job.status == "ACTIVE")
        )
        if user_id is not None:
            stmt = stmt.where(or_(Job.created_by_user_id.is_(None), Job.created_by_user_id == user_id))
        else:
            stmt = stmt.where(Job.created_by_user_id.is_(None))
        if effective_international:
            stmt = stmt.where(build_sql_international_predicate())
        elif remote is True:
            stmt = stmt.where(build_sql_strict_remote_predicate())
        elif remote is False:
            stmt = stmt.where(Job.is_remote.is_(False))
        if location and location.strip():
            loc_terms = [part.strip() for part in re.split(r"[,/]", location) if part.strip()]
            if loc_terms:
                stmt = stmt.where(
                    or_(*[Job.location.ilike(f"%{_escape_like(term)}%", escape="\\") for term in loc_terms])
                )
        if query and query.strip():
            q_esc = _escape_like(query.strip())
            stmt = stmt.where(
                or_(
                    Job.title.ilike(f"%{q_esc}%", escape="\\"),
                    Job.company_name.ilike(f"%{q_esc}%", escape="\\"),
                    Job.description.ilike(f"%{q_esc}%", escape="\\"),
                    Company.name.ilike(f"%{q_esc}%", escape="\\"),
                )
            )
        if source_filter and source_filter.strip():
            src_pred = build_sql_source_predicate(source_filter, remote, effective_international)
            if src_pred is not None:
                stmt = stmt.where(src_pred)
        stmt = stmt.order_by(Job.posted_at.desc()).limit(_MAX_CANDIDATE_SCAN)
        res = await db.execute(stmt)
        return res.all()

    @staticmethod
    def _build_role_title_sql_clause(effective_role_str: Optional[str]):
        roles = parse_target_roles(effective_role_str)
        if not roles:
            return None
        generic_stops = {"engineer", "developer", "specialist", "lead", "senior", "junior", "associate", "and", "or"}
        kws: List[str] = []
        for role in roles:
            r_low = role.lower()
            kws.append(r_low)
            mapped = ROLE_KEYWORDS_MAP.get(r_low)
            if mapped:
                kws.extend(mapped)
            else:
                toks = [t for t in re.findall(r"[a-z0-9]+", r_low) if len(t) > 1 and t not in generic_stops]
                kws.extend(toks or [r_low])
        unique_kws = list(dict.fromkeys(k.strip() for k in kws if k and k.strip()))
        if not unique_kws:
            return None
        return or_(*[Job.title.ilike(f"%{_escape_like(kw)}%", escape="\\") for kw in unique_kws])

    @staticmethod
    def _build_sql_search_clauses(
        user: User,
        query: Optional[str],
        location: Optional[str],
        effective_remote: Optional[bool],
        effective_india_only: bool,
        source_filter: Optional[str],
        effective_role_str: Optional[str],
        apply_role_filter: bool,
        effective_international: bool = False,
    ) -> Tuple[List[Any], bool, bool]:
        clauses: List[Any] = [
            Job.status == "ACTIVE",
            or_(Job.created_by_user_id.is_(None), Job.created_by_user_id == user.user_id),
        ]
        need_company_join = False
        need_source_join = False

        if effective_international:
            clauses.append(build_sql_international_predicate())
        elif effective_remote is True:
            clauses.append(build_sql_strict_remote_predicate())
        elif effective_remote is False:
            clauses.append(Job.is_remote.is_(False))

        if effective_india_only:
            clauses.append(build_sql_india_predicate())

        if location and location.strip():
            loc_terms = [part.strip() for part in re.split(r"[,/]", location) if part.strip()]
            if loc_terms:
                clauses.append(
                    or_(*[Job.location.ilike(f"%{_escape_like(term)}%", escape="\\") for term in loc_terms])
                )

        if query and query.strip():
            need_company_join = True
            q_esc = _escape_like(query.strip())
            clauses.append(
                or_(
                    Job.title.ilike(f"%{q_esc}%", escape="\\"),
                    Job.company_name.ilike(f"%{q_esc}%", escape="\\"),
                    Job.description.ilike(f"%{q_esc}%", escape="\\"),
                    Company.name.ilike(f"%{q_esc}%", escape="\\"),
                )
            )

        if source_filter and source_filter.strip():
            src_pred = build_sql_source_predicate(source_filter, effective_remote, effective_international)
            if src_pred is not None:
                need_source_join = True
                clauses.append(src_pred)

        if apply_role_filter and effective_role_str:
            role_clause = JobService._build_role_title_sql_clause(effective_role_str)
            if role_clause is not None:
                clauses.append(role_clause)

        return clauses, need_company_join, need_source_join

    @staticmethod
    async def _fetch_sql_rows(
        db: AsyncSession,
        clauses: List[Any],
        extra_clauses: Optional[List[Any]] = None,
        limit: Optional[int] = None,
        offset: int = 0,
    ):
        stmt = (
            select(Job, Company, JobSource)
            .outerjoin(Company, Job.company_id == Company.company_id)
            .outerjoin(JobSource, Job.source_id == JobSource.source_id)
            .where(*clauses, *(extra_clauses or []))
            .order_by(Job.posted_at.desc(), Job.job_id.desc())
        )
        if offset > 0:
            stmt = stmt.offset(offset)
        if limit is not None:
            stmt = stmt.limit(limit)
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
        override_roles: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
        auto_sync_if_low: bool = True,
    ) -> Dict[str, Any]:
        global _LAST_EXPIRY_RUN
        now = datetime.utcnow()
        if _LAST_EXPIRY_RUN is None or (now - _LAST_EXPIRY_RUN) >= timedelta(hours=1):
            _LAST_EXPIRY_RUN = now
            try:
                await JobService.expire_stale_jobs(db, days=90)
            except Exception:
                await db.rollback()

        await JobService.ensure_seed_jobs(db)
        profile, resume = await MatchingService.get_candidate_context(db, user)
        target_role_str = profile.target_role if profile else None
        target_roles = parse_target_roles(target_role_str)
        effective_role_str = override_roles.strip() if override_roles is not None else target_role_str
        effective_roles = parse_target_roles(effective_role_str)

        q_low = query.strip().lower() if query else ""
        loc_terms = [part.strip().lower() for part in re.split(r"[,/]", location or "") if part.strip()]
        _, src_low = _normalize_source_filter(source_filter)
        is_all_jobs_filter = src_low in ALL_JOBS_ALIASES
        is_global_remote_filter = not is_all_jobs_filter and is_remote_portal_filter(source_filter)
        is_intl_filter = (
            not is_all_jobs_filter
            and not is_global_remote_filter
            and is_international_portal_filter(source_filter)
        )
        is_all_india_filter = not is_all_jobs_filter and not is_intl_filter and src_low in _ALL_INDIA_ALIASES
        effective_india_only = (
            False
            if (is_all_jobs_filter or is_global_remote_filter or is_intl_filter)
            else (True if is_all_india_filter else bool(india_only))
        )
        effective_international = is_intl_filter
        effective_remote: Optional[bool] = (
            None
            if is_all_jobs_filter
            else (
                True
                if is_global_remote_filter
                else (
                    False
                    if (is_all_india_filter or is_intl_filter)
                    else (bool(remote) if remote is not None else None)
                )
            )
        )
        min_score_val = float(min_score or 0.0)
        safe_page_size = max(1, min(100, page_size))

        cand_fp = _candidate_cache_fingerprint(user, profile, resume)
        cat_fp = await _catalog_fingerprint(db)
        cache_key = (
            cand_fp,
            cat_fp,
            q_low,
            tuple(loc_terms),
            effective_remote,
            src_low,
            min_score_val,
            sort_by,
            effective_india_only,
            effective_international,
            bool(match_roles),
            (effective_role_str or "").strip().lower(),
        )

        saved_res = await db.execute(select(SavedJob.job_id).where(SavedJob.user_id == user.user_id))
        saved_ids = {str(jid) for jid in saved_res.scalars().all()}

        _exempt_role_sources = (
            _PORTAL_SYNC_SOURCES
            | _REMOTE_PORTAL_SYNC_SOURCES
            | _ALL_INDIA_ALIASES
            | ALL_INTERNATIONAL_ALIASES
            | ALL_JOBS_ALIASES
            | ALL_CANONICAL_INDIA_DROPDOWN_LOWERS
            | ALL_CANONICAL_REMOTE_DROPDOWN_LOWERS
            | ALL_CANONICAL_INTERNATIONAL_DROPDOWN_LOWERS
        )
        apply_role_filter = bool(match_roles and effective_role_str and not q_low and src_low not in _exempt_role_sources)
        sql_clauses, need_company_join, need_source_join = JobService._build_sql_search_clauses(
            user=user,
            query=query,
            location=location,
            effective_remote=effective_remote,
            effective_india_only=effective_india_only,
            source_filter=source_filter,
            effective_role_str=effective_role_str,
            apply_role_filter=apply_role_filter,
            effective_international=effective_international,
        )

        def _score_rows_sync(raw_rows) -> List[dict]:
            c_ctx = build_candidate_match_context(profile, resume, precompute_lexical=True)
            out_items: List[dict] = []
            for row in raw_rows:
                job, company, source = row
                c_name = (company.name if company else None) or job.company_name or "Company"
                s_name = (source.source_name if source else None) or job.source_platform or "Direct Portal"
                scores = compute_job_scores(
                    job.title,
                    job.description,
                    job.location,
                    bool(job.is_remote),
                    job.min_yoe or 0,
                    profile,
                    resume,
                    use_neural=False,
                    candidate_context=c_ctx,
                )
                out_items.append(_build_base_job_item(job, c_name, s_name, scores))
            return out_items

        cached_entry = _SEARCH_RESULTS_CACHE.get(cache_key)
        if cached_entry is not None and (now - cached_entry[0]) <= _SEARCH_CACHE_TTL:
            _SEARCH_RESULTS_CACHE.move_to_end(cache_key)
            _, cached_auto_synced, mode, cached_total, cached_payload, page_memo = cached_entry
            total = int(cached_total)
            total_pages = max(1, math.ceil(total / safe_page_size)) if total > 0 else 1
            safe_page = max(1, min(page, total_pages))
            start = (safe_page - 1) * safe_page_size
            slice_key = (start, safe_page_size)

            if mode == "scored":
                raw_slice = cached_payload[start : start + safe_page_size]
                return {
                    "jobs": _materialize_page_items(raw_slice, saved_ids),
                    "total": total,
                    "page": safe_page,
                    "page_size": safe_page_size,
                    "total_pages": total_pages,
                    "target_roles": target_roles,
                    "auto_synced": cached_auto_synced,
                }

            if mode == "sql_paged":
                if start + safe_page_size <= len(cached_payload) or (
                    cached_payload and start < len(cached_payload) and start + safe_page_size >= total
                ):
                    raw_slice = cached_payload[start : start + safe_page_size]
                else:
                    raw_slice = page_memo.get(slice_key)
                    if raw_slice is None:
                        db_rows = await JobService._fetch_sql_rows(
                            db, sql_clauses, limit=safe_page_size, offset=start
                        )
                        raw_slice = await asyncio.to_thread(_score_rows_sync, db_rows)
                        page_memo[slice_key] = raw_slice
                return {
                    "jobs": _materialize_page_items(raw_slice, saved_ids),
                    "total": total,
                    "page": safe_page,
                    "page_size": safe_page_size,
                    "total_pages": total_pages,
                    "target_roles": target_roles,
                    "auto_synced": cached_auto_synced,
                }

            # Lazy / hybrid slice mode: compute snapshots lazily on demand
            memo_slice = page_memo.get(slice_key)
            if memo_slice is None:
                slice_snaps = cached_payload[start : start + safe_page_size]

                def _score_recent_slice() -> List[dict]:
                    c_ctx = build_candidate_match_context(profile, resume, precompute_lexical=True)
                    out_slice: List[dict] = []
                    for item in slice_snaps:
                        if isinstance(item, dict):
                            out_slice.append(item)
                            continue
                        scores = compute_job_scores(
                            item.title,
                            item.description,
                            item.location,
                            bool(item.is_remote),
                            item.min_yoe,
                            profile,
                            resume,
                            use_neural=False,
                            candidate_context=c_ctx,
                        )
                        out_slice.append(_build_base_job_item(item, item.company_name, item.source_name, scores))
                    return out_slice

                memo_slice = await asyncio.to_thread(_score_recent_slice)
                page_memo[slice_key] = memo_slice

            return {
                "jobs": _materialize_page_items(memo_slice, saved_ids),
                "total": total,
                "page": safe_page,
                "page_size": safe_page_size,
                "total_pages": total_pages,
                "target_roles": target_roles,
                "auto_synced": cached_auto_synced,
            }

        _global_remote_lower = {name.lower() for name in _GLOBAL_REMOTE_DISPLAY_NAMES}

        def _filter_rows(raw_rows):
            matched = []
            for job, company, source in raw_rows:
                company_name = (company.name if company else None) or job.company_name or "Company"
                source_name = (source.source_name if source else None) or job.source_platform or "Direct Portal"

                if effective_india_only and not is_india_job(job.location or "", job.title, job.description):
                    continue
                if effective_international and is_india_job(job.location or "", job.title, job.description):
                    continue
                if match_roles and effective_role_str and not q_low and src_low not in _exempt_role_sources and not matches_target_roles(job.title, job.description, effective_role_str):
                    continue
                if q_low and q_low not in job.title.lower() and q_low not in company_name.lower() and q_low not in job.description.lower():
                    continue
                if loc_terms and not any(term in (job.location or "").lower() for term in loc_terms):
                    continue
                if effective_remote is True:
                    if not job.is_remote:
                        continue
                    cache_rem_key = (job.deduplication_hash, True)
                    is_strict = _STRICT_REMOTE_CACHE.get(cache_rem_key)
                    if is_strict is None:
                        is_strict = is_strictly_remote_job(
                            job.title,
                            job.location or "",
                            job.description or "",
                            trusted_remote_board=True,
                        )
                        if len(_STRICT_REMOTE_CACHE) >= _STRICT_REMOTE_CACHE_MAX:
                            _STRICT_REMOTE_CACHE.popitem(last=False)
                        _STRICT_REMOTE_CACHE[cache_rem_key] = is_strict
                    if not is_strict:
                        continue
                elif effective_remote is False and job.is_remote:
                    continue
                if src_low:
                    if (
                        src_low in _GLOBAL_REMOTE_ALIASES
                        or src_low in _ALL_INDIA_ALIASES
                        or src_low in ALL_INTERNATIONAL_ALIASES
                        or src_low in ALL_JOBS_ALIASES
                    ):
                        pass
                    elif not matches_source_bucket(source_name, source_filter, effective_remote, effective_international):
                        continue
                matched.append((job, company_name, source_name))
            return matched

        async def _count_sql() -> int:
            cached_summary_entry = _PORTAL_COUNTS_CACHE.get((cat_fp, str(user.user_id)))
            if cached_summary_entry is None:
                pub_summary = _PORTAL_COUNTS_CACHE.get((cat_fp, "__public__"))
                if pub_summary is not None and (now - pub_summary[0]) <= _PORTAL_COUNTS_TTL:
                    u_priv = int(
                        (
                            await db.execute(
                                select(func.count(Job.job_id)).where(
                                    Job.status == "ACTIVE", Job.created_by_user_id == user.user_id
                                )
                            )
                        ).scalar()
                        or 0
                    )
                    if u_priv == 0:
                        cached_summary_entry = pub_summary
            if (
                cached_summary_entry is not None
                and (now - cached_summary_entry[0]) <= _PORTAL_COUNTS_TTL
                and not q_low
                and not loc_terms
                and not apply_role_filter
            ):
                s_data = cached_summary_entry[1]
                if is_all_jobs_filter:
                    return int(s_data.get("all_jobs_count", s_data["total_active"]))
                if effective_remote is False and effective_india_only:
                    if not src_low or src_low in _ALL_INDIA_ALIASES:
                        return int(s_data["all_india_count"])
                    pdef = resolve_portal_def(source_filter, False)
                    if pdef is not None:
                        return int(next((x["count"] for x in s_data["india_portals"] if x["value"] == pdef.value), 0))
                elif effective_remote is False and effective_international and not effective_india_only:
                    if src_low in ALL_INTERNATIONAL_ALIASES:
                        return int(s_data.get("all_international_count", 0))
                    pdef = resolve_portal_def(source_filter, False, True)
                    if pdef is not None:
                        return int(next((x["count"] for x in s_data.get("international_portals", []) if x["value"] == pdef.value), 0))
                elif effective_remote is True and not effective_india_only:
                    if not src_low or src_low in _GLOBAL_REMOTE_ALIASES:
                        return int(s_data["all_remote_count"])
                    pdef = resolve_portal_def(source_filter, True)
                    if pdef is not None:
                        return int(next((x["count"] for x in s_data["remote_portals"] if x["value"] == pdef.value), 0))
            cnt_q = select(func.count(Job.job_id)).select_from(Job)
            if need_company_join:
                cnt_q = cnt_q.outerjoin(Company, Job.company_id == Company.company_id)
            if need_source_join:
                cnt_q = cnt_q.outerjoin(JobSource, Job.source_id == JobSource.source_id)
            cnt_q = cnt_q.where(*sql_clauses)
            return int((await db.execute(cnt_q)).scalar() or 0)

        sql_total = await _count_sql()
        auto_synced = 0
        portal_specific_sync = src_low in _PORTAL_SYNC_SOURCES
        remote_auto_sync = effective_remote is True and (not src_low or is_global_remote_filter)
        if auto_sync_if_low and sql_total < 5 and (
            (not src_low or portal_specific_sync) and effective_remote is not True and (q_low or effective_roles or portal_specific_sync)
            or remote_auto_sync
        ):
            if remote_auto_sync:
                sync_term = (query or "").strip()
                sync_src = (
                    "Global Remote"
                    if (not source_filter or src_low == OTHER_REMOTE_PORTALS_VALUE.lower())
                    else source_filter
                )
            else:
                default_portal_term = "ManpowerGroup Services India" if "manpower" in src_low else "jobs"
                sync_term = (query or "").strip() or (default_portal_term if portal_specific_sync else effective_roles[0])
                sync_src = source_filter if portal_specific_sync else None
            auto_synced = await JobService._maybe_sync_on_demand(
                db, sync_term, source_filter=sync_src
            )
            cat_fp = await _catalog_fingerprint(db)
            cache_key = (
                cand_fp,
                cat_fp,
                q_low,
                tuple(loc_terms),
                effective_remote,
                src_low,
                min_score_val,
                sort_by,
                effective_india_only,
                bool(match_roles),
                (effective_role_str or "").strip().lower(),
            )
            if auto_synced > 0:
                sql_total = await _count_sql()

        empty_candidate_baseline = (
            min_score_val <= 0.0
            and not profile
            and not resume
        ) or (
            min_score_val <= 0.0
            and (resume is None or not ((resume.raw_text or "").strip() or (resume.parsed_json or {}).get("skills")))
            and (profile is None or (not (profile.skills or []) and not parse_target_roles(profile.target_role) and not (profile.location or "").strip()))
        )

        # Fast unlimited SQL path for 4L+ catalogs / large portals (>12k rows): exact SQL COUNT(*), zero truncation
        if sql_total > _SMALL_EXACT_FILTER_LIMIT:
            total = sql_total
            total_pages = max(1, math.ceil(total / safe_page_size)) if total > 0 else 1
            safe_page = max(1, min(page, total_pages))
            start = (safe_page - 1) * safe_page_size
            slice_key = (start, safe_page_size)

            if min_score_val <= 0.0 and (sort_by == "recent" or empty_candidate_baseline or start >= _LARGE_SQL_SCORE_WINDOW):
                page_rows = await JobService._fetch_sql_rows(
                    db, sql_clauses, limit=safe_page_size, offset=start
                )
                scored_slice = await asyncio.to_thread(_score_rows_sync, page_rows)
                page_memo_sql: Dict[Any, Any] = {slice_key: scored_slice}
                if len(_SEARCH_RESULTS_CACHE) >= _SEARCH_CACHE_MAX:
                    _SEARCH_RESULTS_CACHE.popitem(last=False)
                _SEARCH_RESULTS_CACHE[cache_key] = (now, auto_synced, "sql_paged", total, [], page_memo_sql)
                return {
                    "jobs": _materialize_page_items(scored_slice, saved_ids),
                    "total": total,
                    "page": safe_page,
                    "page_size": safe_page_size,
                    "total_pages": total_pages,
                    "target_roles": target_roles,
                    "auto_synced": auto_synced,
                }

            # Pull a bounded blend of recent rows + role/skill SQL title matches so top pages are both fast & relevant
            c_ctx_fast = build_candidate_match_context(profile, resume, precompute_lexical=False)
            priority_terms: List[str] = []
            if profile and profile.target_role:
                for role in parse_target_roles(profile.target_role):
                    priority_terms.append(role.lower())
                    priority_terms.extend(ROLE_KEYWORDS_MAP.get(role.lower(), ()))
            for sk in c_ctx_fast.candidate_skills[:8]:
                priority_terms.append(sk.lower())
            priority_kws = list(dict.fromkeys(t.strip() for t in priority_terms if len(t.strip()) >= 2))[:14]

            recent_rows = await JobService._fetch_sql_rows(
                db, sql_clauses, limit=250, offset=0
            )
            matched_rows = []
            if priority_kws:
                prio_clause = or_(*[Job.title.ilike(f"%{_escape_like(kw)}%", escape="\\") for kw in priority_kws])
                matched_rows = await JobService._fetch_sql_rows(
                    db, sql_clauses, extra_clauses=[prio_clause], limit=250, offset=0
                )

            dedup_rows = []
            seen_jids = set()
            for r in (*matched_rows, *recent_rows):
                jid_str = str(r[0].job_id)
                if jid_str not in seen_jids:
                    seen_jids.add(jid_str)
                    dedup_rows.append(r)

            scored_top = await asyncio.to_thread(_score_rows_sync, dedup_rows)
            if min_score_val > 0.0:
                scored_top = [item for item in scored_top if item["best_match_score"] >= min_score_val]
            if sort_by in ("ats_score", "resume_match", "cv_alignment"):
                scored_top.sort(
                    key=lambda x: (x["resume_match_score"], x["best_match_score"], x["posted_at"] or ""),
                    reverse=True,
                )
            else:
                scored_top.sort(
                    key=lambda x: (x["best_match_score"], x["resume_match_score"], x["posted_at"] or ""),
                    reverse=True,
                )

            if min_score_val > 0.0:
                filtered_total = len(scored_top)
                total_pages = max(1, math.ceil(filtered_total / safe_page_size)) if filtered_total > 0 else 1
                safe_page = max(1, min(page, total_pages))
                start = (safe_page - 1) * safe_page_size
                if len(_SEARCH_RESULTS_CACHE) >= _SEARCH_CACHE_MAX:
                    _SEARCH_RESULTS_CACHE.popitem(last=False)
                _SEARCH_RESULTS_CACHE[cache_key] = (now, auto_synced, "scored", filtered_total, scored_top, {})
                return {
                    "jobs": _materialize_page_items(scored_top[start : start + safe_page_size], saved_ids),
                    "total": filtered_total,
                    "page": safe_page,
                    "page_size": safe_page_size,
                    "total_pages": total_pages,
                    "target_roles": target_roles,
                    "auto_synced": auto_synced,
                }

            if len(_SEARCH_RESULTS_CACHE) >= _SEARCH_CACHE_MAX:
                _SEARCH_RESULTS_CACHE.popitem(last=False)
            _SEARCH_RESULTS_CACHE[cache_key] = (now, auto_synced, "sql_paged", total, scored_top, {})
            return {
                "jobs": _materialize_page_items(scored_top[start : start + safe_page_size], saved_ids),
                "total": total,
                "page": safe_page,
                "page_size": safe_page_size,
                "total_pages": total_pages,
                "target_roles": target_roles,
                "auto_synced": auto_synced,
            }

        rows = await JobService._fetch_candidate_rows(
            db,
            location,
            effective_remote,
            query=query,
            source_filter=source_filter,
            user_id=user.user_id,
            effective_international=effective_international,
        )
        filtered = _filter_rows(rows)
        snapshots = [_CachedJobSnapshot.from_orm(job, c_name, s_name) for job, c_name, s_name in filtered]

        if (sort_by == "recent" and min_score_val <= 0.0) or (empty_candidate_baseline and sort_by != "ats_score"):
            snapshots.sort(
                key=lambda snap: snap.posted_at_iso or "",
                reverse=True,
            )
            total = len(snapshots)
            total_pages = max(1, math.ceil(total / safe_page_size)) if total > 0 else 1
            safe_page = max(1, min(page, total_pages))
            start = (safe_page - 1) * safe_page_size
            slice_key = (start, safe_page_size)
            slice_snaps = snapshots[start : start + safe_page_size]

            def _score_initial_recent() -> List[dict]:
                c_ctx = build_candidate_match_context(profile, resume, precompute_lexical=True)
                out_slice: List[dict] = []
                for snap in slice_snaps:
                    scores = compute_job_scores(
                        snap.title,
                        snap.description,
                        snap.location,
                        bool(snap.is_remote),
                        snap.min_yoe,
                        profile,
                        resume,
                        use_neural=False,
                        candidate_context=c_ctx,
                    )
                    out_slice.append(_build_base_job_item(snap, snap.company_name, snap.source_name, scores))
                return out_slice

            scored_slice = await asyncio.to_thread(_score_initial_recent)

            page_memo: Dict[Tuple[int, int], List[dict]] = {slice_key: scored_slice}
            if len(_SEARCH_RESULTS_CACHE) >= _SEARCH_CACHE_MAX:
                _SEARCH_RESULTS_CACHE.popitem(last=False)
            _SEARCH_RESULTS_CACHE[cache_key] = (now, auto_synced, "recent", total, snapshots, page_memo)

            return {
                "jobs": _materialize_page_items(scored_slice, saved_ids),
                "total": total,
                "page": safe_page,
                "page_size": safe_page_size,
                "total_pages": total_pages,
                "target_roles": target_roles,
                "auto_synced": auto_synced,
            }

        if len(snapshots) > 2000 and min_score_val <= 0.0:
            def _score_hybrid_catalog() -> List[Any]:
                c_ctx = build_candidate_match_context(profile, resume, precompute_lexical=True)
                cand_terms = tuple(s.lower() for s in c_ctx.candidate_skills if len(s) >= 2)[:25]
                ranked: List[Tuple[Tuple[int, int, float, str], _CachedJobSnapshot]] = []
                for snap in snapshots:
                    t_low = snap.title.lower()
                    role_hit = 1 if (c_ctx.has_target_role and profile is not None and matches_target_roles(snap.title, "", profile.target_role)) else 0
                    skill_hits = sum(1 for tok in cand_terms if tok in t_low) if cand_terms else 0
                    if c_ctx.lexical_tokens is not None and hasattr(embedding_engine, "tokenize_lexical"):
                        lex_tok, lex_norm = embedding_engine.tokenize_lexical(f"{snap.title}\n{snap.description[:2500]}")
                        lex_sim = embedding_engine.lexical_cosine_tokens(
                            c_ctx.lexical_tokens, c_ctx.lexical_norm, lex_tok, lex_norm
                        )
                    else:
                        lex_sim = 0.0
                    ranked.append(((role_hit, skill_hits, round(lex_sim, 4), snap.posted_at_iso or ""), snap))
                ranked.sort(key=lambda pair: pair[0], reverse=True)
                head_snaps = [pair[1] for pair in ranked[:800]]
                tail_snaps = [pair[1] for pair in ranked[800:]]
                head_scored: List[dict] = []
                for snap in head_snaps:
                    scores = compute_job_scores(
                        snap.title,
                        snap.description,
                        snap.location,
                        bool(snap.is_remote),
                        snap.min_yoe,
                        profile,
                        resume,
                        use_neural=False,
                        candidate_context=c_ctx,
                    )
                    head_scored.append(_build_base_job_item(snap, snap.company_name, snap.source_name, scores))
                if sort_by in ("ats_score", "resume_match", "cv_alignment"):
                    head_scored.sort(
                        key=lambda x: (x["resume_match_score"], x["best_match_score"], x["posted_at"] or ""),
                        reverse=True,
                    )
                else:
                    head_scored.sort(
                        key=lambda x: (x["best_match_score"], x["resume_match_score"], x["posted_at"] or ""),
                        reverse=True,
                    )
                return [*head_scored, *tail_snaps]

            hybrid_payload = await asyncio.to_thread(_score_hybrid_catalog)
            total = len(hybrid_payload)
            total_pages = max(1, math.ceil(total / safe_page_size)) if total > 0 else 1
            safe_page = max(1, min(page, total_pages))
            start = (safe_page - 1) * safe_page_size
            slice_key = (start, safe_page_size)
            slice_raw = hybrid_payload[start : start + safe_page_size]
            scored_slice: List[dict] = []
            need_ctx = any(not isinstance(it, dict) for it in slice_raw)
            c_ctx_slice = build_candidate_match_context(profile, resume, precompute_lexical=True) if need_ctx else None
            for it in slice_raw:
                if isinstance(it, dict):
                    scored_slice.append(it)
                else:
                    scores = compute_job_scores(
                        it.title,
                        it.description,
                        it.location,
                        bool(it.is_remote),
                        it.min_yoe,
                        profile,
                        resume,
                        use_neural=False,
                        candidate_context=c_ctx_slice,
                    )
                    scored_slice.append(_build_base_job_item(it, it.company_name, it.source_name, scores))

            page_memo_hybrid: Dict[Tuple[int, int], List[dict]] = {slice_key: scored_slice}
            if len(_SEARCH_RESULTS_CACHE) >= _SEARCH_CACHE_MAX:
                _SEARCH_RESULTS_CACHE.popitem(last=False)
            _SEARCH_RESULTS_CACHE[cache_key] = (now, auto_synced, "hybrid", total, hybrid_payload, page_memo_hybrid)

            return {
                "jobs": _materialize_page_items(scored_slice, saved_ids),
                "total": total,
                "page": safe_page,
                "page_size": safe_page_size,
                "total_pages": total_pages,
                "target_roles": target_roles,
                "auto_synced": auto_synced,
            }

        def _score_all_snapshots() -> List[dict]:
            c_ctx = build_candidate_match_context(profile, resume, precompute_lexical=True)
            out: List[dict] = []
            for snap in snapshots:
                scores = compute_job_scores(
                    snap.title,
                    snap.description,
                    snap.location,
                    bool(snap.is_remote),
                    snap.min_yoe,
                    profile,
                    resume,
                    use_neural=False,
                    candidate_context=c_ctx,
                )
                if scores["best_match_score"] < min_score_val:
                    continue
                out.append(_build_base_job_item(snap, snap.company_name, snap.source_name, scores))
            return out

        scored = await asyncio.to_thread(_score_all_snapshots)

        if sort_by in ("ats_score", "resume_match", "cv_alignment"):
            scored.sort(
                key=lambda x: (
                    x["resume_match_score"],
                    x["best_match_score"],
                    x["posted_at"] or "",
                ),
                reverse=True,
            )
        elif sort_by == "recent":
            scored.sort(key=lambda x: x["posted_at"] or "", reverse=True)
        else:
            scored.sort(
                key=lambda x: (
                    x["best_match_score"],
                    x["resume_match_score"],
                    x["posted_at"] or "",
                ),
                reverse=True,
            )

        total = len(scored)
        if len(_SEARCH_RESULTS_CACHE) >= _SEARCH_CACHE_MAX:
            _SEARCH_RESULTS_CACHE.popitem(last=False)
        _SEARCH_RESULTS_CACHE[cache_key] = (now, auto_synced, "scored", total, scored, {})
        total_pages = max(1, math.ceil(total / safe_page_size)) if total > 0 else 1
        safe_page = max(1, min(page, total_pages))
        start = (safe_page - 1) * safe_page_size
        page_items = _materialize_page_items(scored[start : start + safe_page_size], saved_ids)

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
        try:
            job_uuid = uuid.UUID(str(job_id))
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid job ID.") from exc

        visible_job = (
            await db.execute(
                select(Job.job_id).where(
                    Job.job_id == job_uuid,
                    or_(Job.created_by_user_id.is_(None), Job.created_by_user_id == user.user_id),
                )
            )
        ).scalar_one_or_none()
        if not visible_job:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

        existing = await db.execute(
            select(SavedJob).where(SavedJob.user_id == user.user_id, SavedJob.job_id == job_uuid)
        )
        if not existing.scalar_one_or_none():
            try:
                async with db.begin_nested():
                    db.add(SavedJob(user_id=user.user_id, job_id=job_uuid))
                await db.commit()
            except IntegrityError:
                await db.rollback()
        return {"job_id": str(job_uuid), "saved": True}

    @staticmethod
    async def unsave_job(db: AsyncSession, user: User, job_id: str) -> dict:
        try:
            job_uuid = uuid.UUID(str(job_id))
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid job ID.") from exc

        existing = await db.execute(
            select(SavedJob).where(SavedJob.user_id == user.user_id, SavedJob.job_id == job_uuid)
        )
        row = existing.scalar_one_or_none()
        if row:
            await db.delete(row)
            await db.commit()
        return {"job_id": str(job_uuid), "saved": False}
