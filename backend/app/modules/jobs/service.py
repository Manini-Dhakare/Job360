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

from app.core.config import settings
from app.modules.auth.models import User
from app.modules.jobs.aggregators import (
    collect_all_india_jobs,
    extract_required_yoe,
    is_india_job,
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
_MAX_CANDIDATE_SCAN = 1500
_SEARCH_CACHE_TTL = timedelta(minutes=3)
_SEARCH_CACHE_MAX = 128
# Cache entry: (cached_at, auto_synced, mode, payload, page_memo)
_SEARCH_RESULTS_CACHE: "OrderedDict[Tuple[Any, ...], Tuple[datetime, int, str, List[Any], Dict[Tuple[int, int], List[dict]]]]" = OrderedDict()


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
    """Read a fast aggregate signature of ACTIVE jobs so sync/edits bust pagination cache."""
    row = (
        await db.execute(
            select(
                func.count(Job.job_id),
                func.max(Job.synced_at),
                func.max(Job.posted_at),
                func.coalesce(func.sum(Job.min_yoe), 0),
            ).where(Job.status == "ACTIVE")
        )
    ).first()
    bind = db.get_bind()
    bind_id = id(bind) if bind is not None else 0
    if not row:
        return (bind_id, 0, None, None, 0)
    return (
        bind_id,
        int(row[0] or 0),
        row[1].isoformat() if row[1] else None,
        row[2].isoformat() if row[2] else None,
        int(row[3] or 0),
    )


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
            )
            items_to_insert.extend(batch)
            if idx == 0 and not (jsearch_key or adzuna_id or jooble_key):
                break

        inserted = 0
        seen_hashes: set[str] = set()
        for item in items_to_insert:
            loc = (item.get("location") or "").strip()
            title = (item.get("title") or "").strip()
            desc = item.get("description") or ""
            if not title or not is_india_job(loc, title, desc):
                continue

            company_raw = (item.get("company") or "Company").strip()[:255] or "Company"
            source_raw = (item.get("source_name") or "API").strip()[:100] or "API"
            raw_yoe = item.get("min_yoe")
            resolved_yoe = (
                max(0, min(20, int(raw_yoe)))
                if raw_yoe is not None
                else extract_required_yoe(title, desc)
            )
            d_hash = make_dedup_hash(company_raw, title, loc)
            if d_hash in seen_hashes:
                continue
            seen_hashes.add(d_hash)

            dup = await db.execute(select(Job).where(Job.deduplication_hash == d_hash))
            existing_job = dup.scalar_one_or_none()
            if existing_job is not None:
                changed = False
                if desc and len(desc) > len(existing_job.description or ""):
                    existing_job.description = desc
                    changed = True
                if existing_job.min_yoe != resolved_yoe:
                    existing_job.min_yoe = resolved_yoe
                    changed = True
                if changed:
                    existing_job.synced_at = datetime.utcnow()
                continue

            company = await _get_or_create_company(db, company_raw, (item.get("domain") or "")[:255])
            source = await _get_or_create_source(db, source_raw, item.get("source_type", "API"))
            try:
                async with db.begin_nested():
                    db.add(
                        Job(
                            company_id=company.company_id,
                            source_id=source.source_id,
                            title=title[:255],
                            company_name=company_raw,
                            description=desc or title,
                            location=loc[:255],
                            is_remote=bool(item.get("is_remote")),
                            min_yoe=resolved_yoe,
                            salary_min=item.get("salary_min"),
                            salary_max=item.get("salary_max"),
                            source_url=(item.get("source_url") or "")[:1000],
                            source_platform=source_raw,
                            deduplication_hash=d_hash,
                            status="ACTIVE",
                            posted_at=item.get("posted_at") or datetime.utcnow(),
                            synced_at=datetime.utcnow(),
                        )
                    )
                inserted += 1
            except IntegrityError:
                continue

        if inserted or seen_hashes:
            await db.commit()
            _SEARCH_RESULTS_CACHE.clear()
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
        if remote is True:
            stmt = stmt.where(Job.is_remote.is_(True))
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
            src_esc = _escape_like(source_filter.strip())
            stmt = stmt.where(
                or_(
                    Job.source_platform.ilike(f"%{src_esc}%", escape="\\"),
                    JobSource.source_name.ilike(f"%{src_esc}%", escape="\\"),
                )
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
        min_score_val = float(min_score or 0.0)
        safe_page_size = max(1, min(100, page_size))

        cand_fp = _candidate_cache_fingerprint(user, profile, resume)
        cat_fp = await _catalog_fingerprint(db)
        cache_key = (
            cand_fp,
            cat_fp,
            q_low,
            tuple(loc_terms),
            bool(remote) if remote is not None else None,
            src_low,
            min_score_val,
            sort_by,
            bool(india_only),
            bool(match_roles),
        )

        saved_res = await db.execute(select(SavedJob.job_id).where(SavedJob.user_id == user.user_id))
        saved_ids = {str(jid) for jid in saved_res.scalars().all()}

        cached_entry = _SEARCH_RESULTS_CACHE.get(cache_key)
        if cached_entry is not None and (now - cached_entry[0]) <= _SEARCH_CACHE_TTL:
            _SEARCH_RESULTS_CACHE.move_to_end(cache_key)
            _, cached_auto_synced, mode, cached_payload, page_memo = cached_entry
            total = len(cached_payload)
            total_pages = max(1, math.ceil(total / safe_page_size)) if total > 0 else 1
            safe_page = max(1, min(page, total_pages))
            start = (safe_page - 1) * safe_page_size
            slice_key = (start, safe_page_size)

            if mode == "scored":
                raw_slice = cached_payload[start : start + safe_page_size]
                page_items = _materialize_page_items(raw_slice, saved_ids)
                return {
                    "jobs": page_items,
                    "total": total,
                    "page": safe_page,
                    "page_size": safe_page_size,
                    "total_pages": total_pages,
                    "target_roles": target_roles,
                    "auto_synced": cached_auto_synced,
                }

            # Lazy recent-sort mode: only score & strip HTML for uncached page slices
            memo_slice = page_memo.get(slice_key)
            if memo_slice is None:
                slice_snaps = cached_payload[start : start + safe_page_size]

                def _score_recent_slice() -> List[dict]:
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

        def _filter_rows(raw_rows):
            matched = []
            for job, company, source in raw_rows:
                company_name = (company.name if company else None) or job.company_name or "Company"
                source_name = (source.source_name if source else None) or job.source_platform or "Direct Portal"

                if india_only and not is_india_job(job.location or "", job.title, job.description):
                    continue
                if match_roles and target_role_str and not q_low and not matches_target_roles(job.title, job.description, target_role_str):
                    continue
                if q_low and q_low not in job.title.lower() and q_low not in company_name.lower() and q_low not in job.description.lower():
                    continue
                if loc_terms and not any(term in (job.location or "").lower() for term in loc_terms):
                    continue
                if remote is True and not job.is_remote:
                    continue
                if src_low and src_low not in source_name.lower():
                    continue
                matched.append((job, company_name, source_name))
            return matched

        rows = await JobService._fetch_candidate_rows(
            db, location, remote, query=query, source_filter=source_filter, user_id=user.user_id
        )
        filtered = _filter_rows(rows)

        auto_synced = 0
        if auto_sync_if_low and len(filtered) < 5 and not src_low and remote is not True:
            sync_term = (query or "").strip() or (target_roles[0] if target_roles else "Software Engineer")
            auto_synced = await JobService._maybe_sync_on_demand(db, sync_term)
            cat_fp = await _catalog_fingerprint(db)
            cache_key = (
                cand_fp,
                cat_fp,
                q_low,
                tuple(loc_terms),
                bool(remote) if remote is not None else None,
                src_low,
                min_score_val,
                sort_by,
                bool(india_only),
                bool(match_roles),
            )
            if auto_synced > 0:
                rows = await JobService._fetch_candidate_rows(
                    db, location, remote, query=query, source_filter=source_filter, user_id=user.user_id
                )
                filtered = _filter_rows(rows)

        snapshots = [_CachedJobSnapshot.from_orm(job, c_name, s_name) for job, c_name, s_name in filtered]

        if sort_by == "recent" and min_score_val <= 0.0:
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
            _SEARCH_RESULTS_CACHE[cache_key] = (now, auto_synced, "recent", snapshots, page_memo)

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

        if len(_SEARCH_RESULTS_CACHE) >= _SEARCH_CACHE_MAX:
            _SEARCH_RESULTS_CACHE.popitem(last=False)
        _SEARCH_RESULTS_CACHE[cache_key] = (now, auto_synced, "scored", scored, {})

        total = len(scored)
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
