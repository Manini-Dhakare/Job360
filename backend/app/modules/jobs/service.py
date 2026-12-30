"""Job Exploration & Multi-Source Aggregation Service (Module 3)"""
import hashlib
import math
import os
import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import func, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from app.core.config import settings
from app.modules.auth.models import User
from app.modules.jobs.aggregators import (
    collect_all_india_jobs,
    is_india_job,
    is_india_or_global_remote_job,
    strip_html,
)
from app.modules.jobs.models import Company, Job, JobSource, SavedJob
from app.modules.matching.service import (
    MatchingService,
    build_candidate_match_context,
    compute_job_scores,
)


def make_dedup_hash(company: str, title: str, location: str) -> str:
    raw = f"{company.strip().lower()}|{title.strip().lower()}|{location.strip().lower()}"
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


FRESHNESS_HOURS_MAP: Dict[str, int] = {
    "24h": 24,
    "1d": 24,
    "2d": 48,
    "3d": 72,
    "7d": 24 * 7,
    "1w": 24 * 7,
    "15d": 24 * 15,
    "30d": 24 * 30,
}


def resolve_freshness_cutoff(freshness: Optional[str]) -> Optional[datetime]:
    """Convert a freshness window code (e.g. '24h', '2d', '7d') to a UTC cutoff datetime."""
    if not freshness:
        return None
    hours = FRESHNESS_HOURS_MAP.get(freshness.strip().lower())
    if hours is None:
        return None
    return datetime.utcnow() - timedelta(hours=hours)


_NON_IT_SQL_KEYWORDS: Tuple[str, ...] = (
    "sales",
    "business development",
    "account executive",
    "account manager",
    "relationship manager",
    "marketing",
    "content",
    "copywriter",
    "brand manager",
    "recruiter",
    "talent acquisition",
    "human resource",
    "people operations",
    "finance",
    "financial",
    "accounting",
    "accountant",
    "audit",
    "operations",
    "supply chain",
    "procurement",
    "logistics",
    "warehouse",
    "customer support",
    "customer service",
    "customer success",
    "telecaller",
    "telesales",
    "process associate",
    "bpo",
    "legal",
    "compliance",
    "admin",
    "healthcare",
    "clinical",
    "nurse",
    "civil",
    "mechanical",
    "electrical",
    "teacher",
    "trainer",
    "consultant",
    "analyst",
)

_IT_SQL_KEYWORDS: Tuple[str, ...] = (
    "software",
    "developer",
    "engineer",
    "sde",
    "full stack",
    "full-stack",
    "fullstack",
    "frontend",
    "front-end",
    "backend",
    "back-end",
    "devops",
    "sre",
    "cloud",
    "data scientist",
    "data analyst",
    "data engineer",
    "machine learning",
    "mlops",
    "genai",
    "llm",
    "nlp",
    "python",
    "java",
    "react",
    "node",
    "angular",
    "flutter",
    "android",
    "ios",
    "sdet",
    "cyber",
    "infosec",
    "security",
    "architect",
    "ui/ux",
    "ui ux",
    "blockchain",
    "database",
    "dba",
    "sap",
    "erp",
    "embedded",
    "firmware",
    "tech",
)

_NON_IT_ROLE_OVERRIDE_RE = re.compile(
    r"\b(?:recruiter|recruitment|talent\s+acquisition|human\s+resources?|hr|hrbp|"
    r"civil\s+engineer|mechanical\s+engineer|electrical\s+engineer|chemical\s+engineer|"
    r"structural\s+engineer|sales\s+engineer|field\s+(?:engineer|executive)|"
    r"maintenance\s+engineer)\b",
    re.IGNORECASE,
)

_IT_TITLE_RE = re.compile(
    r"\b(?:software|developer|sde|full[\s-]?stack|front[\s-]?end|back[\s-]?end|"
    r"devops|sre|site\s+reliability|cloud|data\s+scientist|data\s+engineer|"
    r"data\s+analyst|data\s+consultant|analytics\s+engineer|bi\s+(?:developer|engineer|analyst)|"
    r"machine\s+learning|mlops|ml\s+engineer|ai\s+engineer|ai\s*/\s*ml|genai|llm|nlp|"
    r"python|java|golang|rust|react|node\.?js|angular|vue|next\.?js|typescript|"
    r"flutter|android|ios|mobile\s+engineer|qa\s+engineer|qa\s*/\s*sdet|sdet|test\s+engineer|"
    r"automation\s+test|cyber\s*security|infosec|appsec|soc\s+analyst|security\s+engineer|"
    r"network\s+engineer|systems?\s+engineer|platform\s+engineer|product\s+engineer|"
    r"solutions?\s+architect|cloud\s+architect|enterprise\s+architect|technical\s+architect|"
    r"ui\s*/\s*ux|ux\s+(?:designer|researcher)|ui\s+designer|product\s+designer|"
    r"database\s+admin|dba|sysadmin|system\s+admin|blockchain|web3|solidity|"
    r"sap|erp|embedded|firmware|it\s+consultant|technical\s+support|tech\s+support)\b",
    re.IGNORECASE,
)

_NON_IT_TITLE_RE = re.compile(
    r"\b(?:sales|business\s+development|bde|bdr|sdr|account\s+executive|account\s+manager|"
    r"relationship\s+manager|marketing|seo|sem|paid\s+media|growth\s+marketer|content\s+(?:strategist|writer|marketing)|"
    r"copywriter|brand\s+manager|social\s+media|hr|human\s+resources?|hrbp|people\s+operations|"
    r"recruiter|talent\s+acquisition|finance|financial|accounting|accountant|chartered\s+accountant|"
    r"audit|tax|fp&a|credit\s+analyst|collections|investment\s+analyst|risk\s+analyst|"
    r"operations\s+(?:manager|associate|executive|consultant|lead)|supply\s+chain|procurement|logistics|"
    r"warehouse|inventory|customer\s+(?:support|service|success)|bpo|telecaller|telesales|"
    r"process\s+associate|admin(?:istrative|istration)?|office\s+manager|executive\s+assistant|"
    r"legal|compliance|counsel|healthcare|clinical|nurse|medical|pharma|"
    r"teacher|professor|tutor|faculty|business\s+strategy|market\s+research|"
    r"project\s+coordinator|scrum\s+master|product\s+manager|program\s+manager|"
    r"retail|store\s+manager|hospitality|insurance)\b",
    re.IGNORECASE,
)

_IT_DESC_RE = re.compile(
    r"\b(?:python|java|javascript|typescript|react|node\.?js|fastapi|django|flask|spring\s+boot|"
    r"kubernetes|docker|aws|azure|gcp|terraform|postgresql|mongodb|microservices|rest\s+api|ci/cd|"
    r"pytorch|tensorflow|sql|git)\b",
    re.IGNORECASE,
)


def normalize_job_track(job_track: Optional[str]) -> Optional[str]:
    """Normalize job_track filter ('it' -> 'IT', 'non_it' -> 'NON_IT', else None)."""
    raw = (job_track or "").strip().lower().replace("-", "_")
    if raw == "it":
        return "IT"
    if raw in {"non_it", "nonit"}:
        return "NON_IT"
    return None


def classify_job_track_sector(
    title: str,
    description: str = "",
    industry: str = "",
) -> str:
    """Classify a job posting as 'IT' or 'NON_IT' using title, industry, and description signals."""
    title_str = title or ""
    if _NON_IT_ROLE_OVERRIDE_RE.search(title_str):
        return "NON_IT"
    if _IT_TITLE_RE.search(title_str):
        return "IT"
    if _NON_IT_TITLE_RE.search(title_str):
        return "NON_IT"
    ind_low = (industry or "").lower()
    if any(k in ind_low for k in ("finance", "fintech", "e-commerce", "consulting", "marketing", "retail", "healthcare")):
        if not _IT_DESC_RE.search(description[:1200] if description else ""):
            return "NON_IT"
    if _IT_DESC_RE.search(description[:1200] if description else ""):
        return "IT"
    if _NON_IT_TITLE_RE.search(description[:800] if description else ""):
        return "NON_IT"
    return "IT"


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


def _target_role_sql_keywords(target_role_str: Optional[str]) -> List[str]:
    """Collect lowercase keywords for SQL pre-filtering of target roles."""
    keywords: List[str] = []
    seen = set()
    for role in parse_target_roles(target_role_str):
        role_low = role.lower()
        candidates = [role_low]
        mapped = ROLE_KEYWORDS_MAP.get(role_low)
        if mapped:
            candidates.extend(mapped)
        else:
            tokens = [
                tok
                for tok in re.findall(r"[a-z0-9]+", role_low)
                if len(tok) > 1 and tok not in _GENERIC_ROLE_STOPWORDS
            ]
            candidates.extend(tokens)
        for kw in candidates:
            if kw and kw not in seen:
                seen.add(kw)
                keywords.append(kw)
    return keywords


def _apply_job_sql_filters(
    stmt,
    *,
    user_id: Optional[Any] = None,
    location: Optional[str] = None,
    remote: Optional[bool] = None,
    query: Optional[str] = None,
    source_filter: Optional[str] = None,
    target_role_str: Optional[str] = None,
    match_roles: bool = False,
    posted_cutoff: Optional[datetime] = None,
    job_track: Optional[str] = None,
):
    """Apply active, user, remote, location, query, source, role, freshness, and IT/Non-IT filters in SQL."""
    stmt = stmt.where(Job.status == "ACTIVE")
    if user_id is not None:
        stmt = stmt.where(or_(Job.created_by_user_id.is_(None), Job.created_by_user_id == user_id))
    else:
        stmt = stmt.where(Job.created_by_user_id.is_(None))
    if posted_cutoff is not None:
        stmt = stmt.where(Job.posted_at >= posted_cutoff)
    if remote is True:
        stmt = stmt.where(Job.is_remote.is_(True))

    loc_terms = [part.strip() for part in re.split(r"[,/]", location or "") if part.strip()]
    if loc_terms:
        stmt = stmt.where(or_(*[Job.location.ilike(f"%{term}%") for term in loc_terms]))

    q_low = query.strip().lower() if query else ""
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

    src_low = source_filter.strip().lower() if source_filter else ""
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
            src_clauses = [
                JobSource.source_name.ilike(like_s),
                Job.source_platform.ilike(like_s),
            ]
            compact = src_low.replace(" ", "")
            if compact and compact != src_low:
                like_s_compact = f"%{compact}%"
                src_clauses.extend(
                    [
                        JobSource.source_name.ilike(like_s_compact),
                        Job.source_platform.ilike(like_s_compact),
                    ]
                )
            stmt = stmt.where(or_(*src_clauses))

    if match_roles and target_role_str and not q_low:
        role_kws = _target_role_sql_keywords(target_role_str)
        if role_kws:
            stmt = stmt.where(or_(*[Job.title.ilike(f"%{kw}%") for kw in role_kws]))

    if job_track == "NON_IT":
        stmt = stmt.where(or_(*[Job.title.ilike(f"%{kw}%") for kw in _NON_IT_SQL_KEYWORDS]))
    elif job_track == "IT":
        stmt = stmt.where(or_(*[Job.title.ilike(f"%{kw}%") for kw in _IT_SQL_KEYWORDS]))

    return stmt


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
_COUNT_CACHE: Dict[tuple, tuple[int, datetime]] = {}
_COUNT_CACHE_TTL = timedelta(minutes=5)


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
        return closed

    @staticmethod
    async def _maybe_sync_on_demand(db: AsyncSession, sync_query: str) -> int:
        """Run a throttled live fetch for a rare/new role or search query (15-min cooldown)."""
        key = (sync_query or "software engineer").strip().lower()
        now = datetime.utcnow()
        last = _RECENT_SYNC_CACHE.get(key)
        if last and (now - last) < _SYNC_COOLDOWN:
            return 0
        if len(_RECENT_SYNC_CACHE) >= 100:
            _RECENT_SYNC_CACHE.clear()
        _RECENT_SYNC_CACHE[key] = now
        return await JobService.sync_external_sources(db, query=sync_query)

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
    ) -> int:
        """Fetch live India-only jobs across Greenhouse, Lever, JSearch, Adzuna India, and Jooble."""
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
        apify_indeed_actor_id = (settings.APIFY_INDEED_ACTOR_ID or os.getenv("APIFY_INDEED_ACTOR_ID", "misceres/indeed-scraper")).strip()
        searchapi_key = (settings.SEARCHAPI_KEY or os.getenv("SEARCHAPI_KEY", "")).strip()

        queries_to_run: List[str] = []
        for q in [query, *(extra_queries or [])]:
            clean = (q or "").strip()
            if clean and clean.lower() not in {x.lower() for x in queries_to_run}:
                queries_to_run.append(clean)
        if not queries_to_run:
            queries_to_run = ["Software Engineer"]

        items_to_insert: List[Dict[str, Any]] = []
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
                apify_indeed_actor_id=apify_indeed_actor_id,
                searchapi_key=searchapi_key,
                include_static_sources=(idx == 0),
            )
            items_to_insert.extend(batch)
            if idx == 0 and not (jsearch_key or adzuna_id or jooble_key or careerjet_key):
                break

        inserted = 0
        seen_hashes: set[str] = set()
        for item in items_to_insert:
            loc = item.get("location") or ""
            title = item.get("title") or ""
            desc = item.get("description") or ""
            is_rem = bool(item.get("is_remote"))
            if not is_india_or_global_remote_job(loc, title, desc, is_remote=is_rem):
                continue

            d_hash = make_dedup_hash(item["company"], title, loc)
            if d_hash in seen_hashes:
                continue
            dup = await db.execute(select(Job).where(Job.deduplication_hash == d_hash))
            if dup.scalar_one_or_none():
                seen_hashes.add(d_hash)
                continue
            seen_hashes.add(d_hash)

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
        await JobService.expire_stale_jobs(db, days=90)
        return inserted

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
        target_role_str: Optional[str] = None,
        match_roles: bool = False,
        posted_cutoff: Optional[datetime] = None,
        job_track: Optional[str] = None,
    ):
        try:
            is_pg = db.get_bind().dialect.name == "postgresql"
        except Exception:
            is_pg = False
        has_ilike_filter = bool(
            (query and query.strip())
            or (location and location.strip())
            or (source_filter and source_filter.strip())
            or (match_roles and target_role_str and not (query and query.strip()))
            or posted_cutoff is not None
            or job_track is not None
        )

        # On large PostgreSQL tables (600k+ rows), unindexed ILIKE + ORDER BY posted_at
        # can trigger 69s+ sequential scans. Scan a bounded recent window first.
        if is_pg and has_ilike_filter:
            recent_where = [
                Job.status == "ACTIVE",
                or_(Job.created_by_user_id.is_(None), Job.created_by_user_id == user_id)
                if user_id is not None
                else Job.created_by_user_id.is_(None),
            ]
            if posted_cutoff is not None:
                recent_where.append(Job.posted_at >= posted_cutoff)
            recent_ids_subq = (
                select(Job.job_id)
                .where(*recent_where)
                .order_by(Job.posted_at.desc())
                .limit(2500)
                .subquery()
            )
            fast_stmt = (
                select(Job, Company, JobSource)
                .join(recent_ids_subq, Job.job_id == recent_ids_subq.c.job_id)
                .outerjoin(Company, Job.company_id == Company.company_id)
                .outerjoin(JobSource, Job.source_id == JobSource.source_id)
                .options(defer(Job.embedding))
            )
            fast_stmt = _apply_job_sql_filters(
                fast_stmt,
                user_id=user_id,
                location=location,
                remote=remote,
                query=query,
                source_filter=source_filter,
                target_role_str=target_role_str,
                match_roles=match_roles,
                posted_cutoff=posted_cutoff,
                job_track=job_track,
            )
            fast_stmt = fast_stmt.order_by(Job.posted_at.desc()).limit(_MAX_CANDIDATE_SCAN)
            try:
                await db.execute(text("SET LOCAL statement_timeout = '8000ms'"))
                fast_rows = (await db.execute(fast_stmt)).all()
                if fast_rows:
                    return fast_rows
            except Exception as exc:
                await db.rollback()
                print(f"[JobService] Fast candidate scan failed/timed out: {exc}")

        stmt = (
            select(Job, Company, JobSource)
            .outerjoin(Company, Job.company_id == Company.company_id)
            .outerjoin(JobSource, Job.source_id == JobSource.source_id)
            .options(defer(Job.embedding))
        )
        stmt = _apply_job_sql_filters(
            stmt,
            user_id=user_id,
            location=location,
            remote=remote,
            query=query,
            source_filter=source_filter,
            target_role_str=target_role_str,
            match_roles=match_roles,
            posted_cutoff=posted_cutoff,
            job_track=job_track,
        )
        stmt = stmt.order_by(Job.posted_at.desc()).limit(_MAX_CANDIDATE_SCAN)
        if is_pg:
            try:
                await db.execute(text("SET LOCAL statement_timeout = '8000ms'"))
                res = await db.execute(stmt)
                return res.all()
            except Exception as exc:
                await db.rollback()
                print(f"[JobService] Full candidate scan timed out/skipped: {exc}")
                return []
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
        freshness: Optional[str] = None,
        job_track: Optional[str] = None,
        min_score: float = 0.0,
        sort_by: str = "best_match",
        india_only: bool = True,
        match_roles: bool = True,
        page: int = 1,
        page_size: int = 20,
        auto_sync_if_low: bool = True,
    ) -> Dict[str, Any]:
        await JobService.ensure_seed_jobs(db)
        profile, resume = await MatchingService.get_candidate_context(db, user)
        target_role_str = profile.target_role if profile else None
        target_roles = parse_target_roles(target_role_str)

        q_low = query.strip().lower() if query else ""
        loc_terms = [part.strip().lower() for part in re.split(r"[,/]", location or "") if part.strip()]
        src_low = source_filter.strip().lower() if source_filter else ""
        posted_cutoff = resolve_freshness_cutoff(freshness)
        freshness_key = (freshness or "").strip().lower() if posted_cutoff is not None else ""
        normalized_track = normalize_job_track(job_track)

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
            for job, company, source in raw_rows:
                company_name = (company.name if company else None) or job.company_name or "Company"
                company_industry = (company.industry if company else None) or ""
                source_name = (source.source_name if source else None) or job.source_platform or "Direct Portal"
                sector = classify_job_track_sector(job.title, job.description, company_industry)

                if posted_cutoff is not None:
                    posted_dt = (
                        job.posted_at.replace(tzinfo=None)
                        if job.posted_at and job.posted_at.tzinfo
                        else job.posted_at
                    )
                    if not posted_dt or posted_dt < posted_cutoff:
                        continue
                if normalized_track and sector != normalized_track:
                    continue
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
                matched.append((job, company_name, source_name, sector))
            return matched

        rows = await JobService._fetch_candidate_rows(
            db,
            location,
            remote,
            query=query,
            source_filter=source_filter,
            user_id=user.user_id,
            target_role_str=target_role_str,
            match_roles=match_roles,
            posted_cutoff=posted_cutoff,
            job_track=normalized_track,
        )
        filtered = _filter_rows(rows)

        auto_synced = 0
        if auto_sync_if_low and len(filtered) < 5 and not src_low and remote is not True:
            sync_term = (query or "").strip() or (target_roles[0] if target_roles else "Software Engineer")
            auto_synced = await JobService._maybe_sync_on_demand(db, sync_term)
            if auto_synced > 0:
                rows = await JobService._fetch_candidate_rows(
                    db,
                    location,
                    remote,
                    query=query,
                    source_filter=source_filter,
                    user_id=user.user_id,
                    target_role_str=target_role_str,
                    match_roles=match_roles,
                    posted_cutoff=posted_cutoff,
                    job_track=normalized_track,
                )
                filtered = _filter_rows(rows)

        saved_res = await db.execute(select(SavedJob.job_id).where(SavedJob.user_id == user.user_id))
        saved_ids = {str(jid) for jid in saved_res.scalars().all()}

        candidate_ctx = build_candidate_match_context(profile, resume, precompute_lexical=True)
        scored: List[dict] = []
        for job, company_name, source_name, sector in filtered:
            scores = compute_job_scores(
                job.title,
                job.description,
                job.location,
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
                    "description": job.description,
                    "posted_at": job.posted_at.isoformat() if job.posted_at else None,
                    "is_saved": str(job.job_id) in saved_ids,
                    "job_track": sector,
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
        if min_score <= 0 and len(rows) >= _MAX_CANDIDATE_SCAN:
            now_ts = datetime.utcnow()
            cache_key = (
                str(user.user_id),
                q_low,
                tuple(loc_terms),
                bool(remote) if remote is not None else None,
                src_low,
                freshness_key,
                normalized_track or "",
                target_role_str if match_roles and not q_low else "",
                bool(match_roles),
            )
            cached = _COUNT_CACHE.get(cache_key)
            if cached and (now_ts - cached[1]) < _COUNT_CACHE_TTL:
                db_total = cached[0]
            else:
                db_total = total
                try:
                    try:
                        is_pg = db.get_bind().dialect.name == "postgresql"
                    except Exception:
                        is_pg = False
                    if is_pg:
                        has_sql_filter = bool(
                            q_low
                            or loc_terms
                            or src_low
                            or remote is True
                            or posted_cutoff is not None
                            or normalized_track is not None
                            or (match_roles and target_role_str)
                        )
                        if not has_sql_filter:
                            # Instant <1ms row estimate on large Postgres tables (avoids 5-min full scan)
                            est = await db.execute(
                                text("SELECT GREATEST(reltuples, 0)::bigint FROM pg_class WHERE relname = 'jobs'")
                            )
                            est_val = int(est.scalar() or 0)
                            if est_val > 0:
                                db_total = est_val
                                if len(_COUNT_CACHE) >= 256:
                                    _COUNT_CACHE.clear()
                                _COUNT_CACHE[cache_key] = (db_total, now_ts)
                            else:
                                await db.execute(text("SET LOCAL statement_timeout = '3000ms'"))
                                count_stmt = _apply_job_sql_filters(
                                    select(func.count(Job.job_id)),
                                    user_id=user.user_id,
                                    location=location,
                                    remote=remote,
                                    query=query,
                                    source_filter=source_filter,
                                    target_role_str=target_role_str,
                                    match_roles=match_roles,
                                    posted_cutoff=posted_cutoff,
                                    job_track=normalized_track,
                                )
                                db_total = int((await db.execute(count_stmt)).scalar() or 0)
                                if len(_COUNT_CACHE) >= 256:
                                    _COUNT_CACHE.clear()
                                _COUNT_CACHE[cache_key] = (db_total, now_ts)
                        else:
                            await db.execute(text("SET LOCAL statement_timeout = '3000ms'"))
                            count_stmt = select(func.count(Job.job_id))
                            if q_low:
                                count_stmt = count_stmt.outerjoin(Company, Job.company_id == Company.company_id)
                            if src_low:
                                count_stmt = count_stmt.outerjoin(JobSource, Job.source_id == JobSource.source_id)
                            count_stmt = _apply_job_sql_filters(
                                count_stmt,
                                user_id=user.user_id,
                                location=location,
                                remote=remote,
                                query=query,
                                source_filter=source_filter,
                                target_role_str=target_role_str,
                                match_roles=match_roles,
                                posted_cutoff=posted_cutoff,
                                job_track=normalized_track,
                            )
                            db_total = int((await db.execute(count_stmt)).scalar() or 0)
                            if len(_COUNT_CACHE) >= 256:
                                _COUNT_CACHE.clear()
                            _COUNT_CACHE[cache_key] = (db_total, now_ts)
                    else:
                        count_stmt = select(func.count(Job.job_id))
                        if q_low:
                            count_stmt = count_stmt.outerjoin(Company, Job.company_id == Company.company_id)
                        if src_low:
                            count_stmt = count_stmt.outerjoin(JobSource, Job.source_id == JobSource.source_id)
                        count_stmt = _apply_job_sql_filters(
                            count_stmt,
                            user_id=user.user_id,
                            location=location,
                            remote=remote,
                            query=query,
                            source_filter=source_filter,
                            target_role_str=target_role_str,
                            match_roles=match_roles,
                            posted_cutoff=posted_cutoff,
                            job_track=normalized_track,
                        )
                        db_total = int((await db.execute(count_stmt)).scalar() or 0)
                        if len(_COUNT_CACHE) >= 256:
                            _COUNT_CACHE.clear()
                        _COUNT_CACHE[cache_key] = (db_total, now_ts)
                except Exception as exc:
                    await db.rollback()
                    print(f"[JobService] Count query skipped after error: {exc}")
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
        freshness: Optional[str] = None,
        job_track: Optional[str] = None,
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
            freshness=freshness,
            job_track=job_track,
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
