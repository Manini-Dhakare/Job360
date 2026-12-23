"""Resume Parsing & Normalization Service (Module 2)"""
import asyncio
from datetime import datetime
import io
import re
import uuid
import zipfile
from pathlib import Path
from typing import Any, Dict, FrozenSet, List, Optional, Set, Tuple

import fitz  # PyMuPDF
from docx import Document
from fastapi import HTTPException, UploadFile, status
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.validators import (
    UPLOAD_ROOT,
    read_upload_bounded,
    sanitize_upload_filename,
    validate_document_magic_bytes,
)
from app.modules.auth.models import User
from app.modules.profiles.models import Profile
from app.modules.resumes.models import Resume

MAX_RESUME_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_PDF_PAGES = 25
MAX_EXTRACTED_TEXT_CHARS = 200_000
MAX_DOCX_UNCOMPRESSED_BYTES = 25 * 1024 * 1024
MAX_DOCX_ARCHIVE_ENTRIES = 200


def _validate_docx_archive(content: bytes) -> None:
    """Reject ZIP-bomb / oversized DOCX archives before loading python-docx."""
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as zf:
            infos = zf.infolist()
            if len(infos) > MAX_DOCX_ARCHIVE_ENTRIES:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="DOCX archive contains too many entries.",
                )
            total_uncompressed = sum(max(0, info.file_size) for info in infos)
            if total_uncompressed > MAX_DOCX_UNCOMPRESSED_BYTES:
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail="DOCX uncompressed contents exceed maximum safe size limit.",
                )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Failed to read DOCX file. Ensure it is a valid DOCX archive.",
        ) from exc

# Canonical skill catalog used for deterministic skill extraction & matching across all domains
CANONICAL_SKILLS: List[str] = [
    # Languages & Core CS
    "Python", "JavaScript", "TypeScript", "Java", "C++", "C#", "Rust", "Kotlin", "Swift", "Dart", "SQL",
    "OOP", "Data Structures", "Algorithms", "System Design", "Microservices",
    # Web / Full-Stack / Mobile
    "React", "Next.js", "Redux", "Zustand", "TanStack Query", "Angular", "Vue.js", "Svelte", "SvelteKit",
    "Node.js", "Express", "NestJS", "Fastify", "FastAPI", "Django", "Flask", "SQLAlchemy", "Pydantic",
    "Spring Boot", "PHP", "Laravel", "Ruby on Rails", ".NET", "ASP.NET",
    "GraphQL", "REST API", "gRPC", "WebSockets", "Tailwind CSS", "HTML", "CSS", "Streamlit", "Zod",
    "React Native", "Flutter", "Android", "iOS", "Supabase", "Firebase", "Prisma", "Vercel", "Cloudflare",
    # Databases & Messaging
    "PostgreSQL", "MySQL", "MongoDB", "Redis", "pgvector", "Elasticsearch", "ClickHouse", "DuckDB",
    "DynamoDB", "Cassandra", "Neo4j", "Snowflake", "BigQuery", "Redshift", "Qdrant", "Pinecone",
    "dbt", "Looker", "Metabase", "Superset", "Kafka", "RabbitMQ", "Celery", "Temporal", "NATS",
    # Cloud, DevOps, Networking & Security
    "Docker", "Kubernetes", "AWS", "GCP", "Azure", "Terraform", "Helm", "ArgoCD", "CI/CD",
    "GitHub Actions", "Jenkins", "Ansible", "Prometheus", "Grafana", "Datadog", "Splunk",
    "OpenTelemetry", "Monitoring", "Nginx", "Vault", "Istio", "Git", "GitHub", "Linux", "Bash",
    "DevSecOps", "OWASP", "SIEM", "Cloud Security", "Cyber Security", "Networking", "CCNA",
    "System Administration", "Troubleshooting", "Postman", "SonarQube",
    # Hardware / Embedded / Core Engineering
    "AutoCAD", "SolidWorks", "MATLAB", "Embedded C", "RTOS", "Verilog", "VHDL", "FPGA", "PLC", "SCADA",
    # AI / ML / Data Science / Analytics
    "PyTorch", "TensorFlow", "Keras", "Scikit-learn", "NumPy", "Pandas", "Polars", "Matplotlib", "Seaborn",
    "OpenCV", "OCR", "EasyOCR", "Computer Vision", "Deep Learning", "Machine Learning",
    "Time-Series", "LSTM", "GRU", "Feature Engineering", "Predictive Modeling",
    "NLP", "LLM", "RAG", "LangChain", "LangGraph", "LlamaIndex", "OpenAI", "Transformers",
    "Hugging Face", "Prompt Engineering", "Embeddings", "AI Agents", "MLflow", "vLLM", "Ollama",
    "Data Analytics", "Statistical Modeling", "Experimentation", "Power BI", "Tableau", "Excel",
    "Spark", "Airflow", "Prefect", "Dagster", "Airbyte", "Fivetran", "Trino", "Flink", "Databricks",
    "ETL", "Financial Modeling",
    # Product, UI/UX, Marketing, Sales, Finance, Operations & Recruiting
    "Figma", "UI/UX", "User Research", "Prototyping", "Design Systems",
    "Adobe Illustrator", "InDesign", "After Effects", "Canva", "Brand Identity", "Typography",
    "Product Management", "Project Management", "Jira", "Confluence", "Notion", "Linear",
    "Salesforce", "HubSpot", "SAP", "ERP", "Tally", "QuickBooks", "Stripe", "ServiceNow", "Workday",
    "Accounting", "Audit", "Budgeting", "Forecasting", "Risk Management",
    "Supply Chain", "Procurement", "Operations", "Six Sigma",
    "Business Development", "B2B Sales", "Lead Generation", "Account Management", "Negotiation",
    "Human Resources", "SEO", "Google Ads", "Meta Ads", "Google Analytics", "Mixpanel", "PostHog",
    "CRM", "Copywriting", "Content Marketing", "Technical Recruiting", "Agile", "Scrum",
    "Documentation", "Communication", "Leadership",
    # QA & Security Auth
    "Unit Testing", "Pytest", "Playwright", "Selenium", "Cypress", "Jest", "Vitest", "JUnit", "k6",
    "OAuth", "JWT",
    # Desktop / Legacy IT Tools
    "Windows", "Mac OS", "Photoshop",
]

CASE_SENSITIVE_SKILLS: List[str] = ["C", "R"]

_GO_LANG_RE = re.compile(
    r"(?<![A-Za-z0-9+#.])Go(?![A-Za-z0-9+#.])"
    r"(?!\s+(?:to|live|through|ahead|beyond|into|back|forward|on|out|up|down|with|for|over|further)\b)",
)
_GOLANG_ALIAS_RE = re.compile(r"(?<![a-z0-9])golang(?![a-z0-9])", re.IGNORECASE)

SKILL_ALIASES: Dict[str, str] = {
    "reactjs": "React",
    "react.js": "React",
    "nextjs": "Next.js",
    "next.js": "Next.js",
    "nodejs": "Node.js",
    "node.js": "Node.js",
    "postgres": "PostgreSQL",
    "postgresql": "PostgreSQL",
    "k8s": "Kubernetes",
    "golang": "Go",
    "restful": "REST API",
    "rest api": "REST API",
    "rest apis": "REST API",
    "restful api": "REST API",
    "restful apis": "REST API",
    "tailwind": "Tailwind CSS",
    "ci/cd": "CI/CD",
    "ml": "Machine Learning",
    "machine learning": "Machine Learning",
    "machine-learning": "Machine Learning",
    "deep learning": "Deep Learning",
    "deep-learning": "Deep Learning",
    "dl": "Deep Learning",
    "computer vision": "Computer Vision",
    "sklearn": "Scikit-learn",
    "scikit learn": "Scikit-learn",
    "object oriented programming": "OOP",
    "object-oriented programming": "OOP",
    "unit test": "Unit Testing",
    "unit tests": "Unit Testing",
    "unit testing": "Unit Testing",
    "microservices architecture": "Microservices",
    "github actions": "GitHub Actions",
    "huggingface": "Hugging Face",
    "llms": "LLM",
    "llm orchestration": "LLM",
    "rag pipelines": "RAG",
    "time series": "Time-Series",
    "time-series modeling": "Time-Series",
    "time-series forecasting": "Time-Series",
    "data cleaning": "Data Analytics",
    "exploratory data analysis": "Data Analytics",
    "funnel analytics": "Data Analytics",
    "analytics": "Data Analytics",
    "model evaluation": "Predictive Modeling",
    "predictive modelling": "Predictive Modeling",
    "observability": "Monitoring",
    "ec2": "AWS",
    "s3": "AWS",
    "iam": "AWS",
    "iac": "Terraform",
    "macos": "Mac OS",
    "ui/ux design": "UI/UX",
    "ui/ux": "UI/UX",
    "ui design": "UI/UX",
    "ux design": "UI/UX",
    "user experience": "UI/UX",
    "user interface": "UI/UX",
    "ux research": "User Research",
    "a/b testing": "Experimentation",
    "dsa": "Data Structures",
    "data structure": "Data Structures",
    "algorithm": "Algorithms",
    "data structures & algorithms": "Data Structures",
    "data structures and algorithms": "Data Structures",
    "algorithms & data structures": "Data Structures",
    "algorithms and data structures": "Data Structures",
    "oops": "OOP",
    "object oriented": "OOP",
    "object-oriented": "OOP",
    "object oriented design": "OOP",
    "object-oriented design": "OOP",
    "ood": "OOP",
    "html5": "HTML",
    "css3": "CSS",
    "js": "JavaScript",
    "es6": "JavaScript",
    "es2015": "JavaScript",
    "ecmascript": "JavaScript",
    "react js": "React",
    "next js": "Next.js",
    "node js": "Node.js",
    "vuejs": "Vue.js",
    "vue.js": "Vue.js",
    "expressjs": "Express",
    "express.js": "Express",
    "tailwindcss": "Tailwind CSS",
    "tailwind-css": "Tailwind CSS",
    "springboot": "Spring Boot",
    "spring-boot": "Spring Boot",
    "spring framework": "Spring Boot",
    "dotnet": ".NET",
    ".net core": ".NET",
    "aspnet": "ASP.NET",
    "asp.net core": "ASP.NET",
    "continuous integration": "CI/CD",
    "continuous deployment": "CI/CD",
    "continuous delivery": "CI/CD",
    "ci cd": "CI/CD",
    "ci-cd": "CI/CD",
    "rest-api": "REST API",
    "restful web services": "REST API",
    "microservice": "Microservices",
    "websocket": "WebSockets",
    "embedding": "Embeddings",
    "transformer": "Transformers",
    "ai agent": "AI Agents",
    "agentic ai": "AI Agents",
    "design system": "Design Systems",
    "distributed systems": "System Design",
    "system architecture": "System Design",
    "high level design": "System Design",
    "low level design": "System Design",
    "cybersecurity": "Cyber Security",
    "infosec": "Cyber Security",
    "information security": "Cyber Security",
    "appsec": "Cyber Security",
    "application security": "Cyber Security",
    "genai": "LLM",
    "gen ai": "LLM",
    "generative ai": "LLM",
    "large language model": "LLM",
    "large language models": "LLM",
    "natural language processing": "NLP",
    "retrieval augmented generation": "RAG",
    "retrieval-augmented generation": "RAG",
    "powerbi": "Power BI",
    "t-sql": "SQL",
    "tsql": "SQL",
    "pl/sql": "SQL",
    "plsql": "SQL",
    "sqlite": "SQL",
    "scikit-learn": "Scikit-learn",
    "unit-testing": "Unit Testing",
    "automated testing": "Unit Testing",
    "hrbp": "Human Resources",
    "people operations": "Human Resources",
    "talent acquisition": "Technical Recruiting",
}

# Skills that end in 's' as proper names and should NOT have trailing 's' stripped
_NON_SINGULAR_S_SKILLS: Set[str] = {
    "aws", "kubernetes", "pandas", "keras", "jenkins", "redis", "postgres", "nats",
    "css", "devops", "devsecops", "analytics", "express", "nestjs", "nextjs", "vuejs",
    "reactjs", "nodejs", "windows", "human resources", "operations",
}

# Collective skill groups where possessing any member satisfies the collective family
EQUIVALENT_SKILL_GROUPS: Tuple[FrozenSet[str], ...] = (
    frozenset({"data structures", "algorithms", "dsa"}),
)

# Concrete skills that satisfy broader umbrella keywords in JD/ATS matching (one-way)
SKILL_IMPLIED_BY: Dict[str, FrozenSet[str]] = {
    "sql": frozenset({"postgresql", "mysql", "sqlite", "t-sql", "pl/sql", "snowflake", "bigquery", "redshift", "clickhouse", "duckdb", "trino"}),
    "javascript": frozenset({"typescript"}),
    "unit testing": frozenset({"pytest", "jest", "vitest", "junit"}),
    "monitoring": frozenset({"prometheus", "grafana", "datadog", "splunk", "opentelemetry"}),
    ".net": frozenset({"asp.net"}),
    "ci/cd": frozenset({"github actions", "jenkins", "argocd"}),
}


def _skill_regex(skill_name: str) -> re.Pattern[str]:
    low = skill_name.strip().lower()
    if low.endswith("s") and len(low) >= 6 and low not in _NON_SINGULAR_S_SKILLS and not low.endswith(("ss", "us", "is", "js", "ts")):
        stem = re.escape(low[:-1])
        return re.compile(rf"(?<![a-z0-9]){stem}s?(?![a-z0-9])")
    plural_opt = "s?" if len(low) >= 4 and not low.endswith(("s", "x", "z", "#", "+")) else ""
    return re.compile(rf"(?<![a-z0-9]){re.escape(low)}{plural_opt}(?![a-z0-9])")


def _equivalent_skill_terms(skill_low: str) -> Set[str]:
    canon = SKILL_ALIASES.get(skill_low, skill_low).lower()
    out: Set[str] = {skill_low, canon}
    for group in EQUIVALENT_SKILL_GROUPS:
        if skill_low in group or canon in group:
            out.update(group)
    return out


def expand_candidate_skill_set(skills: List[str]) -> Set[str]:
    """Expand candidate skills with canonical aliases, collective equivalents, and implied parent skills."""
    expanded: Set[str] = set()
    for raw_s in skills:
        s_low = (raw_s or "").strip().lower()
        if not s_low:
            continue
        expanded.update(_equivalent_skill_terms(s_low))
    # Expand one-way parent skills implied by concrete candidate skills
    snapshot = set(expanded)
    for parent_sk, child_sks in SKILL_IMPLIED_BY.items():
        if snapshot & child_sks:
            expanded.add(parent_sk)
    return expanded


def candidate_has_skill(skill: str, candidate_set: Set[str], raw_text: str = "") -> bool:
    """Return True if candidate's normalized skill set or resume text satisfies the required skill."""
    sk_low = (skill or "").strip().lower()
    if not sk_low:
        return False
    equivalents = _equivalent_skill_terms(sk_low)
    if equivalents & candidate_set:
        return True
    implied_children = SKILL_IMPLIED_BY.get(sk_low) or SKILL_IMPLIED_BY.get(SKILL_ALIASES.get(sk_low, sk_low).lower())
    if implied_children and (implied_children & candidate_set):
        return True
    if raw_text and skill_in_text(skill, raw_text):
        return True
    return False

ROLE_DEFAULT_SKILLS: List[tuple[re.Pattern[str], List[str]]] = [
    (
        re.compile(r"\b(recruiter|talent\s+acquisition|sourcer|hr)\b", re.I),
        ["Technical Recruiting", "Communication", "Agile", "CRM", "Leadership"],
    ),
    (
        re.compile(r"\b(product manager|product owner|product lead)\b", re.I),
        ["Product Management", "Data Analytics", "Experimentation", "UI/UX", "Agile", "Communication"],
    ),
    (
        re.compile(r"\b(ui/ux|product designer|ux designer|ui designer|graphic designer)\b", re.I),
        ["Figma", "UI/UX", "User Research", "Prototyping", "Design Systems", "Adobe Illustrator", "Photoshop"],
    ),
    (
        re.compile(r"\b(financial analyst|accountant|finance|fp&a|audit)\b", re.I),
        ["Excel", "SQL", "Financial Modeling", "Budgeting", "Forecasting", "Accounting", "SAP", "Risk Management"],
    ),
    (
        re.compile(r"\b(sales|business development|account executive)\b", re.I),
        ["CRM", "Salesforce", "B2B Sales", "Lead Generation", "Account Management", "Negotiation", "Communication"],
    ),
    (
        re.compile(r"\b(project manager|operations|supply chain)\b", re.I),
        ["Project Management", "Operations", "Agile", "Scrum", "Jira", "Excel", "Leadership", "Communication"],
    ),
    (
        re.compile(r"\b(embedded|mechanical|electrical|hardware|firmware|vlsi)\b", re.I),
        ["C", "C++", "Embedded C", "RTOS", "Linux", "AutoCAD", "SolidWorks", "MATLAB", "Python"],
    ),
    (
        re.compile(r"\b(ai/ml|aiml|machine learning|deep learning|data scientist|ml engineer)\b", re.I),
        ["Python", "Machine Learning", "Deep Learning", "SQL", "Scikit-learn", "TensorFlow", "PyTorch", "Pandas", "NumPy", "Git"],
    ),
    (
        re.compile(r"\b(full[\s-]*stack|mern|mean)\b", re.I),
        ["JavaScript", "TypeScript", "React", "Next.js", "Node.js", "Python", "REST API", "SQL", "PostgreSQL", "Docker", "Git"],
    ),
    (
        re.compile(r"\b(frontend|front-end|ui engineer|web developer)\b", re.I),
        ["JavaScript", "TypeScript", "React", "Next.js", "HTML", "CSS", "Tailwind CSS", "REST API", "Git"],
    ),
    (
        re.compile(r"\b(backend|back-end|api engineer|platform engineer)\b", re.I),
        ["Python", "Java", "SQL", "PostgreSQL", "REST API", "Microservices", "Docker", "AWS", "Linux", "Git"],
    ),
    (
        re.compile(r"\b(devops|sre|site reliability|cloud engineer|infrastructure)\b", re.I),
        ["Linux", "Docker", "Kubernetes", "AWS", "Terraform", "CI/CD", "Jenkins", "Git", "Bash", "Monitoring"],
    ),
    (
        re.compile(r"\b(data analyst|business analyst|bi analyst|analytics)\b", re.I),
        ["SQL", "Excel", "Python", "Power BI", "Tableau", "Data Analytics", "Pandas", "Communication"],
    ),
    (
        re.compile(r"\b(cyber\s*security|appsec|security engineer|infosec)\b", re.I),
        ["Cyber Security", "OWASP", "DevSecOps", "SIEM", "AWS", "Linux", "Networking", "Python"],
    ),
    (
        re.compile(r"\b(sde|software engineer|software developer|programmer)\b", re.I),
        ["Python", "Java", "SQL", "Data Structures", "Algorithms", "OOP", "REST API", "Git", "Linux", "Unit Testing"],
    ),
]


def skill_in_text(skill: str, text: str, _visited: Optional[Set[str]] = None) -> bool:
    """Case-insensitive token-boundary check handling plurals, aliases, collective groups, and umbrella skills."""
    low = (text or "").lower()
    sk = (skill or "").strip().lower()
    if not sk or not low:
        return False
    seen = set(_visited) if _visited else set()
    if sk in seen:
        return False
    seen.add(sk)

    if sk == "go":
        return bool(_GO_LANG_RE.search(text or "") or _GOLANG_ALIAS_RE.search(low))
    if sk in {"c", "r"}:
        return bool(re.search(rf"(?<![A-Za-z0-9+#.]){re.escape(skill.strip())}(?![A-Za-z0-9+#.])", text or ""))

    if _skill_regex(sk).search(low):
        return True
    if sk.endswith("ing") and re.search(rf"(?<![a-z0-9]){re.escape(sk[:-3])}s?(?![a-z0-9])", low):
        return True

    canon = SKILL_ALIASES.get(sk)
    if canon and canon.lower() not in seen and skill_in_text(canon, text, seen):
        return True
    for alias, mapped in SKILL_ALIASES.items():
        if mapped.lower() == sk and re.search(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])", low):
            return True

    for eq in _equivalent_skill_terms(sk):
        if eq not in seen and skill_in_text(eq, text, seen):
            return True

    implied_children = SKILL_IMPLIED_BY.get(sk) or (SKILL_IMPLIED_BY.get(canon.lower()) if canon else None)
    if implied_children:
        for child in implied_children:
            if child not in seen and skill_in_text(child, text, seen):
                return True

    return False


def _extract_labeled_skills(text: str) -> List[str]:
    """Capture explicit comma/pipe/bullet-separated tools & skills listed in Skills sections or labeled rows."""
    if not text:
        return []
    skill_section_headings = {
        "skills", "core skills", "technical skills", "key skills", "competencies",
        "core competencies", "tools", "tools & technologies", "tools & software",
        "technologies", "tech stack", "required skills", "preferred skills",
    }
    stop_headings = {
        "summary", "professional summary", "profile", "objective", "about",
        "experience", "work experience", "employment", "work history", "internships",
        "internship experience", "projects", "key projects", "academic projects",
        "personal projects", "relevant projects", "education", "certifications",
        "certificates", "achievements", "awards", "publications", "languages",
        "interests", "hobbies", "references", "key responsibilities",
    }
    label_prefix_re = re.compile(
        r"^(?:programming|languages|tools(?:\s*&\s*software|\s*&\s*technologies)?|"
        r"technologies|frameworks|libraries|databases|cloud|platforms|software|"
        r"operating\s+systems|required\s+skills|core\s+skills|technical\s+skills|"
        r"key\s+skills|skills|model\s+evaluation|generative\s+ai|computer\s+vision|"
        r"data\s+processing|ai/ml\s*&\s*deep\s*learning)\s*:\s*(.+)$",
        re.IGNORECASE,
    )

    extracted: List[str] = []
    seen_low: set[str] = set()
    in_skills = False

    def add_chunk(chunk: str) -> None:
        item = re.sub(r"\s+", " ", chunk.strip(" •-*▪●–◦‣\t.")).strip()
        # Strip trailing version digits like "Python 2.7.3" or "Java 7" or "(basic)"
        item = re.sub(r"\s*\([^)]*\)\s*$", "", item).strip()
        item = re.sub(r"\s+v?\d+(?:\.\d+)+$", "", item, flags=re.IGNORECASE).strip()
        if not item or len(item) < 2 or len(item) > 36:
            return
        words = item.split()
        if len(words) > 4:
            return
        if re.search(r"[.!?]|\b(?:years?|experience|working|seeking|building|using|ability|strong)\b", item, re.I):
            return
        canon = SKILL_ALIASES.get(item.lower(), item)
        low = canon.lower()
        if low in {"and", "or", "etc", "with", "basics", "fundamentals", "english", "hindi", "marathi"}:
            return
        if low not in seen_low:
            seen_low.add(low)
            extracted.append(canon)

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        norm = line.rstrip(":").lower()
        if norm in skill_section_headings:
            in_skills = True
            continue
        if in_skills and norm in stop_headings:
            in_skills = False
            continue

        m = label_prefix_re.match(line)
        content = m.group(1) if m else (line if in_skills else "")
        if not content:
            continue
        # Only parse lines that actually look like a skill list (delimited or multi-token item under Skills)
        if m or any(sep in content for sep in (",", "|", "•", "▪", ";")):
            for part in re.split(r"[,|•▪;/]+", content):
                add_chunk(part)

    return extracted


_FAST_LOWER_TOKEN_RE = re.compile(r"[a-z0-9]+")
_FAST_RAW_TOKEN_RE = re.compile(r"[A-Za-z0-9+#.]+")
_IS_ALNUM_WORD_RE = re.compile(r"^[a-z0-9]+$")


def _build_lower_pat_entry(canonical: str, needle: str, pat: re.Pattern[str], allow_plural_s: bool = False) -> Tuple[str, str, Optional[Tuple[str, ...]], re.Pattern[str]]:
    if _IS_ALNUM_WORD_RE.match(needle):
        tokens = (needle, f"{needle}s") if allow_plural_s else (needle,)
        return (canonical, needle, tokens, pat)
    return (canonical, needle, None, pat)


_ALIAS_SEARCH_PATTERNS = tuple(
    _build_lower_pat_entry(canonical, alias.lower(), re.compile(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])"))
    for alias, canonical in SKILL_ALIASES.items()
)
_ALIAS_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = tuple(
    (canonical, pat) for canonical, _, _, pat in _ALIAS_SEARCH_PATTERNS
)


def _canonical_needle(skill_name: str) -> Tuple[str, bool]:
    low = skill_name.strip().lower()
    if low.endswith("s") and len(low) >= 6 and low not in _NON_SINGULAR_S_SKILLS and not low.endswith(("ss", "us", "is", "js", "ts")):
        return low[:-1], True
    plural_opt = len(low) >= 4 and not low.endswith(("s", "x", "z", "#", "+"))
    return low, plural_opt


_CANONICAL_SEARCH_PATTERNS = tuple(
    _build_lower_pat_entry(skill, needle, _skill_regex(skill), allow_plural_s=plural_opt)
    for skill in CANONICAL_SKILLS
    for needle, plural_opt in (_canonical_needle(skill),)
)
_CANONICAL_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = tuple(
    (skill, pat) for skill, _, _, pat in _CANONICAL_SEARCH_PATTERNS
)

_CASE_SENSITIVE_SEARCH_PATTERNS: Tuple[Tuple[str, str, re.Pattern[str]], ...] = tuple(
    (cs_skill, cs_skill, re.compile(rf"(?<![A-Za-z0-9+#.]){re.escape(cs_skill)}(?![A-Za-z0-9+#.])"))
    for cs_skill in CASE_SENSITIVE_SKILLS
)
_CASE_SENSITIVE_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = tuple(
    (cs_skill, pat) for cs_skill, _, pat in _CASE_SENSITIVE_SEARCH_PATTERNS
)

_PROSE_TOOL_CONTEXT_RE = re.compile(
    r"(?:hands[\s-]*on\s+(?:experience\s+)?(?:with|in)|experience\s+(?:with|in)|"
    r"proficient\s+(?:with|in)|familiar\s+with|knowledge\s+of|expertise\s+in|"
    r"built\s+with|using)\s+([^\n;()]+?)(?=(?:\.\s|\.$|\n|;|\(|$))",
    re.IGNORECASE,
)
_PROSE_LEADING_NOISE_RE = re.compile(
    r"^(?:the|a|an|our|modern|strong|solid|such\s+as|including|like|e\.g\.?)\s+",
    re.IGNORECASE,
)
_PROSE_TECH_TOKEN_RE = re.compile(
    r"^(?:[A-Z][A-Za-z0-9+#.\-]+|[a-z]+[A-Z][A-Za-z0-9+#.\-]*|[a-z0-9]+\.(?:js|ts|py|io|rs|go))$",
)
_PROSE_NON_TOOL_WORDS: Set[str] = {
    "and", "or", "etc", "with", "both", "all", "any", "other", "various", "multiple",
    "experience", "experiences", "skills", "knowledge", "team", "teams", "client", "clients",
    "customer", "customers", "user", "users", "system", "systems", "service", "services",
    "product", "products", "project", "projects", "application", "applications", "workflow",
    "workflows", "pipeline", "pipelines", "model", "models", "code", "data", "api", "apis",
    "tool", "tools", "technology", "technologies", "framework", "frameworks", "library",
    "libraries", "database", "databases", "platform", "platforms", "cloud", "cloud-native",
    "software", "engineering", "development", "design", "testing", "management", "analytics",
    "solutions", "production", "scale", "scalable", "distributed", "enterprise", "backend",
    "frontend", "fullstack", "full-stack", "india", "bengaluru", "bangalore", "hyderabad",
    "pune", "mumbai", "delhi", "noida", "gurugram", "chennai", "kolkata", "remote",
    "english", "hindi", "marathi", "fast", "best", "practices", "high", "large", "real-time",
    "go", "ci", "cd", "ui", "ux", "ai", "ml", "dl", "bi", "qa", "hr",
}


def _extract_prose_tools(text: str) -> List[str]:
    """Capture unlisted proper-noun / CamelCase / dotted tools mentioned in prose clauses."""
    if not text:
        return []
    found: List[str] = []
    seen_low: Set[str] = set()
    for match in _PROSE_TOOL_CONTEXT_RE.finditer(text):
        clause = match.group(1).strip()
        for raw_part in re.split(r"[,|]+|\s+/\s+|\s+(?:and|or)\s+", clause):
            item = re.sub(r"\s+", " ", raw_part.strip(" •-*▪●–◦‣\t:.")).strip()
            item = _PROSE_LEADING_NOISE_RE.sub("", item).strip()
            if not item or len(item) < 2 or len(item) > 30:
                continue
            words = item.split()
            if len(words) > 2:
                continue
            if any(w.lower() in _PROSE_NON_TOOL_WORDS for w in words):
                continue
            if not all(_PROSE_TECH_TOKEN_RE.match(w) for w in words):
                continue
            canon = SKILL_ALIASES.get(item.lower(), item)
            low = canon.lower()
            if low not in seen_low and low not in _PROSE_NON_TOOL_WORDS:
                seen_low.add(low)
                found.append(canon)
    return found


def extract_skills_from_text(text: str) -> List[str]:
    """Deterministically extract canonical & domain-specific skills from resume or job text."""
    raw = text or ""
    lower = raw.lower()
    lower_tokens = set(_FAST_LOWER_TOKEN_RE.findall(lower)) if lower else set()
    found: List[str] = []
    seen_low: Set[str] = set()

    for canonical, needle, req_tokens, pat in _ALIAS_SEARCH_PATTERNS:
        if req_tokens is not None:
            if not any(tok in lower_tokens for tok in req_tokens):
                continue
        elif needle not in lower:
            continue
        if pat.search(lower):
            c_low = canonical.lower()
            if c_low not in seen_low:
                found.append(canonical)
                seen_low.add(c_low)

    for skill, needle, req_tokens, pat in _CANONICAL_SEARCH_PATTERNS:
        if req_tokens is not None:
            if not any(tok in lower_tokens for tok in req_tokens):
                continue
        elif needle not in lower:
            continue
        if pat.search(lower):
            s_low = skill.lower()
            if s_low not in seen_low:
                found.append(skill)
                seen_low.add(s_low)

    raw_tokens: Optional[Set[str]] = None
    if "Go" in raw or "C" in raw or "R" in raw:
        raw_tokens = set(_FAST_RAW_TOKEN_RE.findall(raw))

    if raw_tokens and "Go" in raw_tokens and _GO_LANG_RE.search(raw) and "go" not in seen_low:
        found.append("Go")
        seen_low.add("go")

    for cs_skill, needle, pat in _CASE_SENSITIVE_SEARCH_PATTERNS:
        if not raw_tokens or needle not in raw_tokens:
            continue
        if pat.search(raw):
            cs_low = cs_skill.lower()
            if cs_low not in seen_low:
                found.append(cs_skill)
                seen_low.add(cs_low)

    for dyn_skill in _extract_labeled_skills(raw):
        d_low = dyn_skill.lower()
        if d_low not in seen_low and (d_low != "go" or _GO_LANG_RE.search(raw)):
            found.append(dyn_skill)
            seen_low.add(d_low)

    for prose_skill in _extract_prose_tools(raw):
        p_low = prose_skill.lower()
        if p_low not in seen_low:
            found.append(prose_skill)
            seen_low.add(p_low)

    return found


def extract_job_skills_detailed(job_title: str, job_description: str) -> Tuple[List[str], Set[str]]:
    """Extract job skills and identify which were explicitly present vs role-default inferred."""
    jd_skills = extract_skills_from_text(f"{job_title}\n{job_description}")
    explicit_low: Set[str] = {s.lower() for s in jd_skills}
    if len(jd_skills) < 2:
        seen = set(explicit_low)
        # Match against job_title first, then fall back to description if title didn't match
        matched_defaults: Optional[List[str]] = None
        for pat, defaults in ROLE_DEFAULT_SKILLS:
            if pat.search(job_title or ""):
                matched_defaults = defaults
                break
        if matched_defaults is None:
            for pat, defaults in ROLE_DEFAULT_SKILLS:
                if pat.search(job_description or ""):
                    matched_defaults = defaults
                    break
        if matched_defaults:
            for sk in matched_defaults:
                if sk.lower() not in seen:
                    jd_skills.append(sk)
                    seen.add(sk.lower())
                    if len(jd_skills) >= 8:
                        break
    return jd_skills, explicit_low


def extract_job_skills(job_title: str, job_description: str) -> List[str]:
    """Extract job skills from title + description, supplementing sparse custom JDs (<2 skills) with role defaults."""
    jd_skills, _ = extract_job_skills_detailed(job_title, job_description)
    return jd_skills


ACTION_VERBS = (
    "achieved", "architected", "automated", "built", "created", "delivered",
    "designed", "developed", "drove", "engineered", "enhanced", "executed",
    "implemented", "improved", "increased", "launched", "led", "managed",
    "mentored", "migrated", "optimized", "reduced", "refactored", "scaled",
    "shipped", "spearheaded", "streamlined", "tested",
)


def extract_job_title_from_text(raw_text: str, filename: str = "") -> str:
    """Extract the candidate's target/current job title from resume content (never username/email)."""
    lines = [re.sub(r"\s+", " ", line).strip() for line in raw_text.splitlines() if line.strip()]
    if not lines:
        return ""

    role_keywords = re.compile(
        r"\b(engineer|developer|scientist|analyst|intern|architect|designer|manager|"
        r"consultant|specialist|researcher|associate|lead|fellow|trainee|sde|devops|"
        r"ml|ai/ml|aiml|full[\s-]*stack|frontend|backend|data|software|cloud|security|qa)\b",
        re.IGNORECASE,
    )
    heading_words = {
        "summary", "professional summary", "profile", "objective", "about",
        "skills", "core skills", "technical skills", "competencies", "key skills",
        "experience", "work experience", "employment", "work history", "internships",
        "projects", "key projects", "education", "certifications", "achievements",
    }
    contact_re = re.compile(r"(@|https?://|linkedin\.com|github\.com|\+?\d[\d\s\-]{7,}|www\.)", re.IGNORECASE)

    # 1. Inspect header lines right under candidate name (lines[0..6])
    for idx, line in enumerate(lines[:7]):
        norm = line.strip(":").lower()
        if norm in heading_words or contact_re.search(line):
            continue
        # Skip likely all-caps or short pure-name first line unless it clearly names a role
        if idx == 0 and not role_keywords.search(line) and "|" not in line:
            continue
        if role_keywords.search(line) or ("|" in line and len(line) <= 110):
            primary_part = line.split("|")[0].strip(" -•|·")
            # Strip trailing dates or locations
            primary_part = re.sub(r"\s*[-–—]\s*(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|\d{4}).*$", "", primary_part, flags=re.I).strip()
            if 2 <= len(primary_part) <= 65 and role_keywords.search(primary_part):
                return primary_part
            for seg in line.split("|"):
                seg_clean = seg.strip(" -•|·")
                if 2 <= len(seg_clean) <= 65 and role_keywords.search(seg_clean):
                    return seg_clean

    # 2. Check Summary / Objective intent phrase ("seeking an AIML Intern role", etc.)
    summary_match = re.search(
        r"\b(?:seeking|looking for|aspiring|targeting)\s+(?:an?\s+)?([A-Za-z0-9/+#&.\-\s]{3,45}?)\s+(?:role|position|opportunity|internship)\b",
        raw_text,
        re.IGNORECASE,
    )
    if summary_match:
        cand = re.sub(r"\s+", " ", summary_match.group(1)).strip(" ,.-")
        if role_keywords.search(cand):
            return cand

    exp_in = False
    for line in lines:
        norm = line.strip(":").lower()
        if norm in {"experience", "work experience", "employment", "work history", "employment history", "internships", "internship experience"}:
            exp_in = True
            continue
        if exp_in and norm in heading_words:
            break
        if exp_in:
            if line.startswith(("•", "-", "*", "▪", "●", "–", "◦", "‣")):
                continue
            cand = re.split(r"\s{2,}|\s*[|—–@]\s*|\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|20\d{2})\b", line, maxsplit=1, flags=re.I)[0].strip(" ,.-")
            if 3 <= len(cand) <= 60 and (role_keywords.search(cand) or len(cand.split()) <= 4):
                # Skip "Company, City, ST" lines when next line holds the actual role
                if "," in cand and any(st in cand.lower() for st in (", md", ", ca", ", ny", ", tx", ", india")):
                    continue
                return cand

    # 4. Education field or degree fallback (e.g. "Bachelor of Science, Information Technology")
    edu_match = re.search(
        r"\b(?:bachelor|master|b\.tech|m\.tech|b\.e\.|b\.s\.|m\.s\.)[^,\n]{0,20},\s*([A-Za-z &/]{4,45})",
        raw_text,
        re.IGNORECASE,
    )
    if edu_match:
        return f"{edu_match.group(1).strip()} Candidate"

    # 5. Last fallback: role words inside filename (excluding generic terms like resume/cv/v3)
    if filename:
        stem = Path(filename).stem.replace("_", " ").replace("-", " ")
        tokens = [
            t for t in stem.split()
            if t.lower() not in {"resume", "cv", "uts", "updated", "final", "new", "primary"}
            and not re.match(r"^v\d+$", t, re.I)
        ]
        joined = " ".join(tokens[-3:]).strip()
        if role_keywords.search(joined):
            return joined

    return ""


_MONTH_MAP: Dict[str, int] = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}


def _merge_month_intervals(intervals: List[tuple[int, int]]) -> int:
    """Compute total unique months covered by half-open [start, end) month intervals."""
    if not intervals:
        return 0
    ordered = sorted(intervals)
    merged: List[List[int]] = [[ordered[0][0], ordered[0][1]]]
    for s, e in ordered[1:]:
        if s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    return sum(max(0, e - s) for s, e in merged)


def _extract_date_intervals_from_line(line: str, now_ym: int) -> List[tuple[int, int]]:
    """Extract [start_ym, end_ym) intervals from Month YYYY, MM/YYYY, or YYYY date ranges."""
    intervals: List[tuple[int, int]] = []
    # 1. Month YYYY - Month YYYY / Present
    month_pat = (
        r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
        r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
        r"\.?\s*,?\s*((?:19|20)\d{2})"
    )
    end_present_pat = r"(present|current|now|till\s*date|ongoing|to\s*date)"
    sep_pat = r"\s*(?:-|–|—|to)\s*"

    for m in re.finditer(
        rf"{month_pat}{sep_pat}(?:{month_pat}|{end_present_pat})",
        line,
        re.IGNORECASE,
    ):
        sm = _MONTH_MAP.get(m.group(1).lower()[:3], 1)
        if m.group(1).lower().startswith("sept"):
            sm = 9
        sy = int(m.group(2))
        s_ym = sy * 12 + (sm - 1)
        if m.group(5):
            e_ym = now_ym + 1
        else:
            em = _MONTH_MAP.get(m.group(3).lower()[:3], 12)
            if m.group(3).lower().startswith("sept"):
                em = 9
            ey = int(m.group(4))
            e_ym = ey * 12 + em
        if 1980 * 12 <= s_ym < e_ym <= now_ym + 13:
            intervals.append((s_ym, min(e_ym, now_ym + 1)))

    if intervals:
        return intervals

    # 2. MM/YYYY - MM/YYYY / Present
    for m in re.finditer(
        rf"\b(0?[1-9]|1[0-2])[/\-]((?:19|20)\d{{2}}){sep_pat}(?:(0?[1-9]|1[0-2])[/\-]((?:19|20)\d{{2}})|{end_present_pat})\b",
        line,
        re.IGNORECASE,
    ):
        s_ym = int(m.group(2)) * 12 + (int(m.group(1)) - 1)
        if m.group(5):
            e_ym = now_ym + 1
        else:
            e_ym = int(m.group(4)) * 12 + int(m.group(3))
        if 1980 * 12 <= s_ym < e_ym <= now_ym + 13:
            intervals.append((s_ym, min(e_ym, now_ym + 1)))

    if intervals:
        return intervals

    # 3. YYYY - YYYY / Present
    for m in re.finditer(
        rf"\b((?:19|20)\d{{2}}){sep_pat}(?:((?:19|20)\d{{2}})|{end_present_pat})\b",
        line,
        re.IGNORECASE,
    ):
        sy = int(m.group(1))
        s_ym = sy * 12
        e_ym = (now_ym + 1) if m.group(3) else (int(m.group(2)) * 12)
        if 1980 * 12 <= s_ym < e_ym <= now_ym + 13:
            intervals.append((s_ym, min(e_ym, now_ym + 1)))

    return intervals


def extract_experience_from_text(raw_text: str) -> Dict[str, Any]:
    """Accurately determine candidate experience (fresher, student, intern, or experienced YOE) from resume text."""
    text = (raw_text or "").strip()
    if not text:
        return {"yoe": 0, "level": "fresher", "label": "Fresher (0 yrs exp)"}

    now = datetime.now()
    now_ym = now.year * 12 + (now.month - 1)

    work_headings = {
        "experience", "work experience", "professional experience", "employment",
        "employment history", "work history", "career history", "relevant experience",
        "industry experience",
    }
    intern_headings = {
        "internship", "internships", "internship experience", "relevant training",
        "training", "apprenticeship", "co-op experience",
    }
    other_headings = {
        "summary", "professional summary", "profile", "objective", "about",
        "summary of qualifications", "career objective", "executive summary",
        "skills", "core skills", "technical skills", "competencies", "core competencies",
        "key skills", "tools", "tools & technologies", "skills & tools",
        "projects", "key projects", "academic projects", "personal projects",
        "relevant projects", "relevant information technology projects",
        "education", "academic background", "qualifications",
        "certifications", "certificates", "achievements", "awards", "publications",
        "languages", "interests", "hobbies", "references", "volunteer",
        "volunteering", "extracurricular", "coursework", "relevant coursework",
    }
    intern_role_re = re.compile(
        r"\b(intern|internship|trainee|apprentice|co[\s-]*op|student\s+assistant)\b",
        re.IGNORECASE,
    )

    mode = "header"
    work_intervals: List[tuple[int, int]] = []
    intern_intervals: List[tuple[int, int]] = []
    pending_intern_role = False
    summary_or_header_lines: List[str] = []

    for raw_line in text.splitlines():
        line = re.sub(r"\s+", " ", raw_line).strip()
        if not line:
            continue
        norm = line.rstrip(":").lower()
        if norm in work_headings:
            mode = "work"
            pending_intern_role = False
            continue
        if norm in intern_headings:
            mode = "intern"
            pending_intern_role = True
            continue
        if norm in other_headings:
            mode = "summary" if "summary" in norm or norm in {"profile", "objective", "about", "career objective", "executive summary"} else "other"
            pending_intern_role = False
            continue

        if mode in {"header", "summary"}:
            summary_or_header_lines.append(line)
            continue

        if mode in {"work", "intern"}:
            if line.startswith(("•", "-", "*", "▪", "●", "–", "◦", "‣")):
                continue
            found_dates = _extract_date_intervals_from_line(line, now_ym)
            line_is_intern = bool(intern_role_re.search(line))
            if found_dates:
                is_intern = (mode == "intern") or line_is_intern or pending_intern_role
                if is_intern:
                    intern_intervals.extend(found_dates)
                else:
                    work_intervals.extend(found_dates)
                pending_intern_role = False
            else:
                # Track job/role header lines that precede a separate date line
                if len(line) <= 100:
                    pending_intern_role = line_is_intern or (mode == "intern")

    work_months = _merge_month_intervals(work_intervals)
    intern_months = _merge_month_intervals(intern_intervals)

    # Check explicit years stated in Summary / Header (excluding internship claims)
    explicit_yoe: Optional[float] = None
    summary_blob = " ".join(summary_or_header_lines)
    explicit_pats = [
        r"\b(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:work\s+|industry\s+|professional\s+|relevant\s+|full[\s-]*time\s+|hands[\s-]*on\s+|software\s+|engineering\s+|development\s+)?experience\b",
        r"\bexperience\s*(?::|of)\s*(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)\b",
    ]
    for pat in explicit_pats:
        m = re.search(pat, summary_blob, re.IGNORECASE)
        if m:
            ctx = summary_blob[max(0, m.start() - 25) : min(len(summary_blob), m.end() + 25)].lower()
            if "intern" not in ctx and "b.tech" not in ctx and "bachelor" not in ctx:
                explicit_yoe = float(m.group(1))
                break

    if work_months >= 12:
        raw_years = max(work_months / 12.0, explicit_yoe or 0.0)
        rounded_yoe: float | int = (
            int(round(raw_years))
            if abs(raw_years - round(raw_years)) < 0.25
            else round(raw_years, 1)
        )
        return {
            "yoe": rounded_yoe,
            "level": "experienced",
            "label": f"{rounded_yoe}+ years exp",
        }

    if explicit_yoe is not None and explicit_yoe >= 1:
        y_val: float | int = int(explicit_yoe) if explicit_yoe.is_integer() else round(explicit_yoe, 1)
        return {
            "yoe": y_val,
            "level": "experienced",
            "label": f"{y_val}+ years exp",
        }

    if work_months > 0:
        return {
            "yoe": round(work_months / 12.0, 1),
            "level": "early_career",
            "label": f"{work_months} mos exp",
        }

    # No full-time experience: classify cleanly as Fresher / Intern / Student (0 yrs)
    has_internship = intern_months > 0 or bool(
        re.search(r"\b(internship|ai intern|software intern|ml intern|data intern|summer intern)\b", text, re.IGNORECASE)
        or any(line.rstrip(":").lower() in intern_headings for line in text.splitlines())
    )
    if has_internship:
        label = (
            f"Fresher / Intern ({intern_months} mos)"
            if intern_months > 0
            else "Fresher / Intern (0 yrs exp)"
        )
        return {"yoe": 0, "level": "intern", "label": label}

    has_student_markers = bool(
        re.search(
            r"\b(student|b\.?tech|b\.?e\.?|bachelor|master|university|college|undergraduate|fresher|recent\s+graduate|recently\s+completed|cgpa|gpa)\b",
            text,
            re.IGNORECASE,
        )
    )
    if has_student_markers:
        return {"yoe": 0, "level": "student", "label": "Fresher / Student (0 yrs exp)"}

    return {"yoe": 0, "level": "fresher", "label": "Fresher (0 yrs exp)"}


def compute_ats_structure_score(
    text: str,
    skills: List[str] | None = None,
    bullets: List[str] | None = None,
) -> Dict[str, Any]:
    """Compute content-aware ATS readiness score (0-99) unique to each resume."""
    lower = text.lower()
    words = text.split()
    word_count = len(words)
    lines = [line.strip() for line in text.splitlines() if line.strip()]

    has_experience = any(h in lower for h in ["experience", "work history", "employment", "internship"])
    has_education = any(h in lower for h in ["education", "university", "b.tech", "b.e", "bachelor", "master", "m.tech", "bca", "mca"])
    has_skills = "skills" in lower
    has_summary = any(h in lower for h in ["summary", "objective", "profile", "about me"])
    has_email = bool(re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text))
    has_phone_or_link = bool(
        re.search(r"(\+?\d[\d\s\-()]{8,}\d|linkedin\.com|github\.com|portfolio)", lower)
    )

    # 1. Section & Contact Completeness (25%)
    section_checks = [
        has_experience,
        has_education,
        has_skills,
        has_summary,
        has_email,
        has_phone_or_link,
    ]
    section_score = (sum(section_checks) / len(section_checks)) * 100.0

    # 2. Quantified Impact, Action Verbs & Bullets (25%)
    metric_hits = len(re.findall(r"\b\d+(?:\.\d+)?\s*(?:%|\+|x|k|m|ms|s|sec|users|req|rps)\b|[₹$]\s*\d+", lower))
    verb_hits = sum(1 for v in ACTION_VERBS if re.search(rf"\b{v}\b", lower))
    bullet_count = len(bullets) if bullets is not None else sum(
        1 for line in lines if line.startswith(("•", "-", "*"))
    )
    impact_score = min(
        100.0,
        min(40.0, metric_hits * 8.0)
        + min(35.0, verb_hits * 4.5)
        + min(25.0, bullet_count * 2.5),
    )

    # 3. Skill Density & Technical Breadth (20%)
    skill_count = len(skills) if skills is not None else len(extract_skills_from_text(text))
    skill_score = min(100.0, skill_count * 6.5)

    # 4. Chronology & Formatting Signals (15%)
    year_matches = re.findall(r"\b(?:20\d{2}|19\d{2})\b", text)
    has_chronology = len(year_matches) >= 2
    chron_score = min(100.0, len(year_matches) * 18.0 + (20.0 if "present" in lower else 0.0))
    structure_score = min(100.0, 0.7 * chron_score + 0.3 * min(100.0, len(lines) * 2.5))

    # 5. Word Count & Density (15%)
    if 350 <= word_count <= 850:
        density_score = 100.0
    elif 220 <= word_count < 350:
        density_score = 72.0 + ((word_count - 220) / 130.0) * 28.0
    elif 850 < word_count <= 1200:
        density_score = 100.0 - ((word_count - 850) / 350.0) * 25.0
    elif word_count > 1200:
        density_score = max(45.0, 75.0 - ((word_count - 1200) / 500.0) * 30.0)
    else:
        density_score = max(25.0, (word_count / 220.0) * 72.0)

    s_ats = round(
        min(
            99.0,
            0.25 * section_score
            + 0.25 * impact_score
            + 0.20 * skill_score
            + 0.15 * structure_score
            + 0.15 * density_score,
        ),
        1,
    )
    return {
        "ats_score": s_ats,
        "word_count": word_count,
        "checks": {
            "standard_headings": has_experience and has_education,
            "skills_section": has_skills,
            "contact_email": has_email,
            "chronology_dates": has_chronology,
        },
    }


def parse_resume_bytes(filename: str, content: bytes) -> Dict[str, Any]:
    """Extract raw text, skills, and ATS metrics from PDF or DOCX bytes."""
    ext = Path(filename).suffix.lower()
    raw_text = ""
    extracted_links: List[str] = []

    if ext == ".pdf":
        validate_document_magic_bytes(ext, content)
        pages: List[str] = []
        seen_links: set[str] = set()
        try:
            with fitz.open(stream=content, filetype="pdf") as doc:
                char_count = 0
                for p_idx, page in enumerate(doc):
                    if p_idx >= MAX_PDF_PAGES or char_count >= MAX_EXTRACTED_TEXT_CHARS:
                        break
                    p_txt = page.get_text("text", sort=True)
                    pages.append(p_txt)
                    char_count += len(p_txt)
                    try:
                        for lnk in page.get_links() or []:
                            uri = str(lnk.get("uri") or "").strip()
                            if uri.lower().startswith(("http://", "https://", "www.")):
                                norm = uri.lower().rstrip("/")
                                if norm not in seen_links:
                                    seen_links.add(norm)
                                    extracted_links.append(uri)
                    except Exception:
                        pass
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Failed to read PDF file. Ensure it is a valid, unencrypted PDF.",
            ) from exc
        raw_text = "\n".join(pages).strip()[:MAX_EXTRACTED_TEXT_CHARS]
        raw_text = re.sub(r"[\uf020-\uf0ff]", "▪", raw_text)
    elif ext == ".docx":
        validate_document_magic_bytes(ext, content)
        _validate_docx_archive(content)
        try:
            doc = Document(io.BytesIO(content))
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Failed to read DOCX file. Ensure it is a valid DOCX archive.",
            ) from exc
        parts: List[str] = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        seen_table_cells: set[str] = set()
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    for cell_line in cell.text.splitlines():
                        txt = re.sub(r"\s+", " ", cell_line).strip()
                        if txt and txt not in seen_table_cells:
                            seen_table_cells.add(txt)
                            parts.append(txt)
        try:
            seen_links = set()
            for rel in doc.part.rels.values():
                if "hyperlink" in str(getattr(rel, "reltype", "")).lower():
                    uri = str(getattr(rel, "target_ref", "") or "").strip()
                    if uri.lower().startswith(("http://", "https://", "www.")):
                        norm = uri.lower().rstrip("/")
                        if norm not in seen_links:
                            seen_links.add(norm)
                            extracted_links.append(uri)
        except Exception:
            pass
        raw_text = "\n".join(parts).strip()
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file type. Please upload a PDF or DOCX resume.",
        )

    if not raw_text:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Could not extract text from this file. Please upload a text-based PDF or DOCX.",
        )

    # Strip invisible zero-width / BOM characters injected by Google Docs / Canva / Word PDFs
    raw_text = re.sub(r"[\u200b-\u200f\u2060\ufeff]", "", raw_text).replace("\u00a0", " ")

    skills = extract_skills_from_text(raw_text)
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    bullets = [
        line.lstrip("•-*▪●–◦‣ ").strip()
        for line in lines
        if line.startswith(("•", "-", "*", "▪", "●", "–", "◦", "‣"))
    ][:20]
    ats = compute_ats_structure_score(raw_text, skills=skills, bullets=bullets)
    job_title = extract_job_title_from_text(raw_text, filename)
    exp_info = extract_experience_from_text(raw_text)

    return {
        "raw_text": raw_text,
        "parsed_json": {
            "skills": skills,
            "bullets": bullets,
            "ats": ats,
            "links": extracted_links,
            "job_title": job_title,
            "experience_years": exp_info["yoe"],
            "experience_level": exp_info["level"],
            "experience_label": exp_info["label"],
            "preview_lines": lines[:25],
        },
    }


class ResumeService:
    """Service layer for resume ingestion and management."""

    @staticmethod
    async def upload_and_parse(db: AsyncSession, user: User, file: UploadFile) -> dict:
        content = await read_upload_bounded(file, MAX_RESUME_BYTES, label="Resume file")

        filename = sanitize_upload_filename(file.filename, default="resume.pdf")
        parsed = await asyncio.to_thread(parse_resume_bytes, filename, content)

        prof_res = await db.execute(select(Profile).where(Profile.user_id == user.user_id))
        profile = prof_res.scalar_one_or_none()
        extracted_title = parsed["parsed_json"].get("job_title") or ""
        if not profile:
            profile = Profile(
                user_id=user.user_id,
                headline=extracted_title or "Candidate",
            )
            db.add(profile)
            await db.flush()
        elif extracted_title and (
            not profile.headline
            or profile.headline.strip().lower() == user.email.split("@")[0].strip().lower()
        ):
            profile.headline = extracted_title

        await db.execute(
            update(Resume)
            .where(Resume.profile_id == profile.profile_id)
            .values(is_primary=False)
        )

        upload_dir = UPLOAD_ROOT / str(user.user_id)
        upload_dir.mkdir(parents=True, exist_ok=True)
        stored_name = f"{uuid.uuid4().hex}_{filename}"
        file_path = upload_dir / stored_name
        if not file_path.resolve().is_relative_to(upload_dir.resolve()):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid file path.")
        await asyncio.to_thread(file_path.write_bytes, content)

        profile.updated_at = datetime.utcnow()
        resume = Resume(
            profile_id=profile.profile_id,
            title=Path(filename).stem,
            file_url=str(file_path),
            raw_text=parsed["raw_text"],
            parsed_json=parsed["parsed_json"],
            is_primary=True,
        )
        db.add(resume)
        await db.commit()
        await db.refresh(resume)

        return {
            "resume_id": str(resume.resume_id),
            "title": resume.title,
            "is_primary": resume.is_primary,
            "parsed_json": resume.parsed_json,
            "created_at": resume.created_at.isoformat(),
        }

    @staticmethod
    async def list_resumes(db: AsyncSession, user: User) -> List[dict]:
        prof_res = await db.execute(select(Profile).where(Profile.user_id == user.user_id))
        profile = prof_res.scalar_one_or_none()
        if not profile:
            return []

        res = await db.execute(
            select(Resume)
            .where(Resume.profile_id == profile.profile_id)
            .order_by(Resume.created_at.desc())
        )
        resumes = res.scalars().all()
        output: List[dict] = []
        for r in resumes:
            parsed_data = dict(r.parsed_json or {})
            if r.raw_text:
                fresh_skills = extract_skills_from_text(r.raw_text)
                existing = parsed_data.get("skills") or []
                merged = list(fresh_skills)
                existing_low = {s.lower() for s in merged}
                for sk in existing:
                    if sk and sk.lower() not in existing_low:
                        merged.append(sk)
                        existing_low.add(sk.lower())
                parsed_data["skills"] = merged
                if not parsed_data.get("job_title"):
                    parsed_data["job_title"] = extract_job_title_from_text(r.raw_text, r.title)
                exp_info = extract_experience_from_text(r.raw_text)
                parsed_data["experience_years"] = exp_info["yoe"]
                parsed_data["experience_level"] = exp_info["level"]
                parsed_data["experience_label"] = exp_info["label"]
            output.append(
                {
                    "resume_id": str(r.resume_id),
                    "title": r.title,
                    "is_primary": r.is_primary,
                    "parsed_json": parsed_data,
                    "created_at": r.created_at.isoformat(),
                }
            )
        return output

    @staticmethod
    async def set_primary(db: AsyncSession, user: User, resume_id: str) -> dict:
        try:
            res_uuid = uuid.UUID(str(resume_id))
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid resume ID.") from exc

        prof_res = await db.execute(select(Profile).where(Profile.user_id == user.user_id))
        profile = prof_res.scalar_one_or_none()
        if not profile:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found.")

        await db.execute(
            update(Resume)
            .where(Resume.profile_id == profile.profile_id)
            .values(is_primary=False)
        )
        res = await db.execute(
            select(Resume).where(Resume.resume_id == res_uuid, Resume.profile_id == profile.profile_id)
        )
        resume = res.scalar_one_or_none()
        if not resume:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")
        resume.is_primary = True
        profile.updated_at = datetime.utcnow()
        await db.commit()
        return {"resume_id": str(resume.resume_id), "is_primary": True}

    @staticmethod
    async def delete_resume(db: AsyncSession, user: User, resume_id: str) -> dict:
        try:
            res_uuid = uuid.UUID(str(resume_id))
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid resume ID.") from exc

        prof_res = await db.execute(select(Profile).where(Profile.user_id == user.user_id))
        profile = prof_res.scalar_one_or_none()
        if not profile:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found.")

        res = await db.execute(
            select(Resume).where(Resume.resume_id == res_uuid, Resume.profile_id == profile.profile_id)
        )
        resume = res.scalar_one_or_none()
        if not resume:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")

        was_primary = resume.is_primary
        file_url = resume.file_url

        from app.modules.tracker.models import Application
        from app.modules.customizer.models import CustomizedResume
        from app.modules.cover_letter.models import CoverLetter
        from app.modules.resumes.models import ResumeAnalysis, ResumeBuild

        await db.execute(
            update(Application)
            .where(Application.resume_id == resume.resume_id)
            .values(resume_id=None)
        )
        for stmt in (
            update(ResumeBuild).where(ResumeBuild.resume_id == resume.resume_id).values(resume_id=None),
            delete(ResumeAnalysis).where(ResumeAnalysis.resume_id == resume.resume_id),
            delete(CustomizedResume).where(CustomizedResume.resume_id == resume.resume_id),
            delete(CoverLetter).where(CoverLetter.resume_id == resume.resume_id),
        ):
            try:
                async with db.begin_nested():
                    await db.execute(stmt)
            except Exception:
                pass

        await db.delete(resume)
        await db.flush()

        new_primary_id = None
        new_primary_ats_score = None
        if was_primary:
            next_res = await db.execute(
                select(Resume)
                .where(Resume.profile_id == profile.profile_id)
                .order_by(Resume.created_at.desc())
            )
            next_resume = next_res.scalars().first()
            if next_resume:
                next_resume.is_primary = True
                new_primary_id = str(next_resume.resume_id)
                new_primary_ats_score = (next_resume.parsed_json or {}).get("ats", {}).get("ats_score")

        profile.updated_at = datetime.utcnow()
        await db.commit()
        if file_url:
            try:
                file_p = Path(file_url).resolve()
                if file_p.is_relative_to(UPLOAD_ROOT.resolve()):
                    file_p.unlink(missing_ok=True)
            except OSError:
                pass
        return {
            "deleted_resume_id": str(res_uuid),
            "new_primary_id": new_primary_id,
            "new_primary_ats_score": new_primary_ats_score,
        }
