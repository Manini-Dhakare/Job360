"""AI Job Matching & Tri-Score Engine (Module 4 - PDF Section 10.3)"""
import asyncio
import hashlib
import re
import threading
import uuid
from collections import Counter, OrderedDict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, FrozenSet, List, Optional, Sequence, Set, Tuple
from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.embeddings import embedding_engine
from app.modules.auth.models import User
from app.modules.jobs.aggregators import is_india_job
from app.modules.jobs.models import Company, Job
from app.modules.matching.models import JobMatch
from app.modules.profiles.models import Education, Profile
from app.modules.resumes.models import Resume
from app.modules.resumes.service import (
    SKILL_ALIASES,
    candidate_has_skill,
    expand_candidate_skill_set,
    extract_experience_from_text,
    extract_job_skills_detailed,
    extract_skills_from_text,
    skill_in_text,
)


_GENERIC_LOCATION_TOKENS = {"india", "pan india"}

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
    """Split comma-delimited user target roles into clean role names."""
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

_NO_DEGREE_REQ_RE = re.compile(
    r"\b(?:no\s+(?:formal\s+)?degree\s+required|degree\s+(?:is\s+)?not\s+required|"
    r"without\s+(?:a\s+)?(?:formal\s+)?degree)\b",
    re.IGNORECASE,
)

_PG_DIPLOMA_RE = re.compile(r"\b(?:post[\s-]*graduate\s+diploma|pg\s+diploma|pgdm)\b", re.IGNORECASE)
_JD_SEGMENT_SPLIT_RE = re.compile(r"[\n;]+|(?<=[a-z]{4})\.\s+")

_EDU_TIER_PATTERNS: Tuple[Tuple[int, re.Pattern[str]], ...] = (
    (
        4,
        re.compile(
            r"\b(?:ph\.?\s*d\.?|doctorate|doctor\s+of\s+philosophy|d\.?\s*phil\.?|sc\.?\s*d\.?|ed\.?\s*d\.?)(?![a-z0-9])",
            re.IGNORECASE,
        ),
    ),
    (
        3,
        re.compile(
            r"\b(?:master['’]s|masters\s+(?:degree|of|in)|master\s+(?:of|in|degree)|"
            r"m\.?\s*tech|m\.?\s*sc\.?|m\.?\s*b\.?\s*a\.?|mba|m\.?\s*c\.?\s*a\.?|mca|"
            r"m\.?\s*com|post[\s-]*graduate(?:\s+diploma)?|pgdm|pg\s+diploma|"
            r"m\.s\.|m\.e\.|m\.a\.|bs[\s\-/]*ms)(?![a-z0-9])",
            re.IGNORECASE,
        ),
    ),
    (
        3,
        re.compile(r"\b(?:MS|ME|MA)(?=\s+(?:in|of|degree)\b)"),
    ),
    (
        2,
        re.compile(
            r"\b(?:bachelor['’]s|bachelors\s+(?:degree|of|in)|bachelor\s+(?:of|in|degree)|"
            r"b\.?\s*tech|b\.?\s*sc\.?|b\.?\s*c\.?\s*a\.?|bca|b\.?\s*com|"
            r"b\.?\s*b\.?\s*a\.?|bba|undergraduate\s+degree|4[\s-]*year\s+degree|"
            r"university\s+degree|college\s+degree|b\.s\.|b\.e\.|b\.a\.)(?![a-z0-9])",
            re.IGNORECASE,
        ),
    ),
    (
        2,
        re.compile(r"\b(?:BS|BE|BA)(?=\s+(?:in|of|degree)\b)"),
    ),
    (
        1,
        re.compile(
            r"\b(?:associate['’]s\s+degree|associates\s+degree|associate\s+degree|"
            r"diploma|polytechnic|high\s+school|"
            r"12th\s+(?:pass|grade|standard)|10th\s+(?:pass|grade|standard)|"
            r"higher\s+secondary|secondary\s+school|hsc|ssc)(?![a-z0-9])",
            re.IGNORECASE,
        ),
    ),
)

_EDU_FIELD_GROUPS: Dict[str, re.Pattern[str]] = {
    "cs_tech": re.compile(
        r"\b(?:computer\s+science|information\s+technology|software\s+engineering|"
        r"computer\s+engineering|computer\s+applications|artificial\s+intelligence|"
        r"machine\s+learning|data\s+science|data\s+analytics|cyber\s*security|"
        r"electronics|electrical|telecommunications|stem|computing|informatics|"
        r"bca|mca)(?![a-z0-9])",
        re.IGNORECASE,
    ),
    "math_stats": re.compile(
        r"\b(?:mathematics|statistics|applied\s+math|quantitative|physics|econometrics)(?![a-z0-9])",
        re.IGNORECASE,
    ),
    "business_finance": re.compile(
        r"\b(?:business|finance|accounting|economics|commerce|marketing|management|mba|bba|b\.?\s*com|m\.?\s*com)(?![a-z0-9])",
        re.IGNORECASE,
    ),
    "design_media": re.compile(
        r"\b(?:design|fine\s+arts|human[\s-]*computer\s+interaction|hci|visual\s+communication|multimedia)(?![a-z0-9])",
        re.IGNORECASE,
    ),
    "arts_humanities": re.compile(
        r"\b(?:history|literature|english|sociology|psychology|philosophy|political\s+science|liberal\s+arts)(?![a-z0-9])",
        re.IGNORECASE,
    ),
    "mechanical_core": re.compile(
        r"\b(?:mechanical|civil|chemical|aerospace|industrial\s+engineering|biotech|biotechnology)(?![a-z0-9])",
        re.IGNORECASE,
    ),
}

_EDU_SECTION_HEADINGS = {
    "education", "academic background", "qualifications", "educational qualifications", "academics",
}
_NON_EDU_SECTION_HEADINGS = {
    "summary", "professional summary", "profile", "objective", "about",
    "skills", "core skills", "technical skills", "competencies", "key skills",
    "experience", "work experience", "professional experience", "employment",
    "employment history", "work history", "internships", "internship experience",
    "projects", "key projects", "academic projects", "personal projects",
    "certifications", "certificates", "achievements", "awards", "publications",
    "languages", "interests", "hobbies", "references",
}


def _match_education_tiers(text: str) -> List[int]:
    """Return all degree tiers (1-4) matched in text, keeping PG Diploma at tier 3 only."""
    clean = (text or "").replace("\u200b", " ")
    if not clean.strip():
        return []
    tiers: List[int] = []
    # Mask PG Diploma before checking tier 1 'diploma' so it doesn't downgrade min(tiers)
    tier1_text = _PG_DIPLOMA_RE.sub(" ", clean)
    for tier, pat in _EDU_TIER_PATTERNS:
        target = tier1_text if tier == 1 else clean
        if pat.search(target):
            tiers.append(tier)
    return tiers


def _extract_education_fields(text: str) -> FrozenSet[str]:
    """Extract academic field groups from education-scoped text."""
    clean = (text or "").replace("\u200b", " ")
    if not clean.strip():
        return frozenset()
    return frozenset(name for name, pat in _EDU_FIELD_GROUPS.items() if pat.search(clean))


def _extract_candidate_education(
    raw_text: str,
    edu_rows: Sequence[Education],
) -> Tuple[int, FrozenSet[str]]:
    """Extract highest candidate degree tier and academic fields from Education section + Profile rows."""
    clean_raw = (raw_text or "").replace("\u200b", " ")
    all_tiers: List[int] = []
    field_sources: List[str] = []

    in_edu_section = False
    for raw_line in clean_raw.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        norm = line.rstrip(":").lower()
        if norm in _EDU_SECTION_HEADINGS:
            in_edu_section = True
            continue
        if in_edu_section and norm in _NON_EDU_SECTION_HEADINGS:
            in_edu_section = False
            continue
        line_tiers = _match_education_tiers(line)
        if line_tiers:
            all_tiers.extend(line_tiers)
        if in_edu_section or line_tiers:
            field_sources.append(line)

    for edu in edu_rows:
        chunk = " ".join(
            part.strip()
            for part in (
                getattr(edu, "degree", None) or "",
                getattr(edu, "field_of_study", None) or "",
                getattr(edu, "institution", None) or "",
            )
            if part and part.strip()
        )
        if chunk:
            all_tiers.extend(_match_education_tiers(chunk))
            field_sources.append(chunk)

    edu_tier = max(all_tiers) if all_tiers else 0
    edu_fields = _extract_education_fields("\n".join(field_sources))
    return edu_tier, edu_fields


def _extract_job_education(job_title: str, job_description: str) -> Tuple[int, FrozenSet[str]]:
    """Return minimum required education tier (0 if none) and fields from degree-mentioning sentences."""
    blob = f"{job_title or ''}\n{job_description or ''}".replace("\u200b", " ")
    if _NO_DEGREE_REQ_RE.search(blob):
        return 0, frozenset()

    matched_tiers: List[int] = []
    degree_segments: List[str] = []
    for segment in _JD_SEGMENT_SPLIT_RE.split(blob):
        seg = segment.strip()
        if not seg:
            continue
        seg_tiers = _match_education_tiers(seg)
        if seg_tiers:
            matched_tiers.extend(seg_tiers)
            degree_segments.append(seg)

    if not matched_tiers:
        return 0, frozenset()
    fields = _extract_education_fields("\n".join(degree_segments))
    # A JD listing "Bachelor's or Master's" requires at least the lowest stated tier
    return min(matched_tiers), fields


def _score_education(
    cand_tier: int,
    cand_fields: FrozenSet[str],
    req_tier: int,
    req_fields: FrozenSet[str],
) -> float:
    """Compute education fit score (0-100) comparing candidate degree vs JD requirement."""
    if req_tier >= 1:
        if cand_tier == 0:
            return 0.0
        if cand_tier >= req_tier:
            if req_fields and cand_fields and not (req_fields & cand_fields):
                return 85.0
            return 100.0
        gap = req_tier - cand_tier
        return 60.0 if gap == 1 else 30.0
    if cand_tier >= 2:
        return 50.0
    if cand_tier == 1:
        return 35.0
    return 0.0


def _extract_location_parts(location: Optional[str]) -> Tuple[str, ...]:
    """Split comma/slash-delimited locations and drop generic country tokens when cities exist."""
    if not location:
        return ()
    raw_parts = [part.strip().lower() for part in re.split(r"[,/]", location) if part.strip()]
    if not raw_parts:
        return ()
    specific_parts = [p for p in raw_parts if p not in _GENERIC_LOCATION_TOKENS]
    chosen = specific_parts if specific_parts else raw_parts
    return tuple(dict.fromkeys(chosen))


@dataclass(frozen=True)
class CandidateMatchContext:
    """Precomputed candidate resume/profile signals reused across bulk job scoring."""

    raw_text: str
    candidate_skills: List[str]
    candidate_set: Set[str]
    cand_yoe: float
    edu_tier: int
    edu_fields: FrozenSet[str]
    resume_text: str
    comparison_text: str
    base_ats: float
    location_parts: Tuple[str, ...] = ()
    has_parsed_resume: bool = False
    has_profile_skills: bool = False
    has_target_role: bool = False
    has_location: bool = False
    lexical_tokens: Optional[Counter] = None
    lexical_norm: float = 0.0
    _skill_check_cache: Dict[str, bool] = field(default_factory=dict, compare=False, repr=False)


@dataclass
class _ParsedJobFeatures:
    """Cached job-side extracted skills, education requirement, and lexical vector."""

    jd_skills: List[str]
    explicit_jd_low: FrozenSet[str]
    req_edu_tier: int
    req_edu_fields: FrozenSet[str]
    lexical_tokens: Optional[Counter] = None
    lexical_norm: float = 0.0


_MAX_PARSED_JOB_CACHE = 20000
_PARSED_JOB_CACHE: "OrderedDict[str, _ParsedJobFeatures]" = OrderedDict()
_PARSED_JOB_CACHE_LOCK = threading.Lock()


def _get_parsed_job_features(
    job_title: str,
    job_description: str,
    need_lexical: bool,
) -> _ParsedJobFeatures:
    """Extract and cache deterministic job-side signals keyed by title+description hash."""
    raw_key = f"{job_title or ''}\0{job_description or ''}"
    cache_key = hashlib.md5(raw_key.encode("utf-8", errors="replace")).hexdigest()
    with _PARSED_JOB_CACHE_LOCK:
        cached = _PARSED_JOB_CACHE.get(cache_key)
        if cached is not None:
            _PARSED_JOB_CACHE.move_to_end(cache_key)
            if not need_lexical or cached.lexical_tokens is not None:
                return cached

    if cached is not None and need_lexical and cached.lexical_tokens is None:
        tokens, norm = embedding_engine.tokenize_lexical(f"{job_title}\n{job_description}")
        updated = _ParsedJobFeatures(
            jd_skills=cached.jd_skills,
            explicit_jd_low=cached.explicit_jd_low,
            req_edu_tier=cached.req_edu_tier,
            req_edu_fields=cached.req_edu_fields,
            lexical_tokens=tokens,
            lexical_norm=norm,
        )
        with _PARSED_JOB_CACHE_LOCK:
            _PARSED_JOB_CACHE[cache_key] = updated
            _PARSED_JOB_CACHE.move_to_end(cache_key)
        return updated

    jd_skills, explicit_jd_low = extract_job_skills_detailed(job_title, job_description)
    req_edu_tier, req_edu_fields = _extract_job_education(job_title, job_description)
    lex_tokens: Optional[Counter] = None
    lex_norm = 0.0
    if need_lexical:
        lex_tokens, lex_norm = embedding_engine.tokenize_lexical(f"{job_title}\n{job_description}")

    feat = _ParsedJobFeatures(
        jd_skills=jd_skills,
        explicit_jd_low=frozenset(explicit_jd_low),
        req_edu_tier=req_edu_tier,
        req_edu_fields=req_edu_fields,
        lexical_tokens=lex_tokens,
        lexical_norm=lex_norm,
    )
    with _PARSED_JOB_CACHE_LOCK:
        if len(_PARSED_JOB_CACHE) >= _MAX_PARSED_JOB_CACHE:
            _PARSED_JOB_CACHE.popitem(last=False)
        _PARSED_JOB_CACHE[cache_key] = feat
    return feat


def build_candidate_match_context(
    profile: Optional[Profile],
    resume: Optional[Resume],
    precompute_lexical: bool = True,
    educations: Optional[Sequence[Education]] = None,
) -> CandidateMatchContext:
    """Extract candidate skills (resume + profile), YOE, education, and lexical tokens once per request."""
    resume_json = (resume.parsed_json or {}) if resume else {}
    stored_skills: List[str] = list(resume_json.get("skills", []))
    profile_skills: List[str] = (
        [str(s).strip() for s in (profile.skills or []) if str(s).strip()] if profile else []
    )
    raw_text = (resume.raw_text or "") if resume else ""
    raw_extracted = extract_skills_from_text(raw_text) if raw_text else []

    candidate_skills: List[str] = list(raw_extracted)
    seen_low = {s.lower() for s in candidate_skills}
    for s in [*stored_skills, *profile_skills]:
        if s and s.lower() not in seen_low:
            candidate_skills.append(s)
            seen_low.add(s.lower())

    candidate_set: Set[str] = expand_candidate_skill_set(candidate_skills)

    if resume and resume.raw_text:
        cand_yoe = float(extract_experience_from_text(resume.raw_text)["yoe"])
    elif resume and resume_json.get("experience_years") is not None:
        cand_yoe = float(resume_json["experience_years"])
    else:
        cand_yoe = float(profile.yoe) if profile and profile.yoe is not None else 0.0

    edu_rows = (
        educations
        if educations is not None
        else (getattr(profile, "_education_rows", None) if profile else None)
    ) or ()
    edu_tier, edu_fields = _extract_candidate_education(raw_text, edu_rows)

    resume_text = (resume.raw_text or " ".join(candidate_skills)) if resume else ""
    if resume_text:
        extra_profile_skills = [
            s for s in profile_skills if not skill_in_text(s, resume_text)
        ]
        comparison_text = (
            f"{resume_text}\n{' '.join(extra_profile_skills)}"
            if extra_profile_skills
            else resume_text
        )
    else:
        role_part = profile.target_role if profile and profile.target_role else ""
        skills_part = " ".join(candidate_skills)
        comparison_text = "\n".join(p for p in (role_part, skills_part) if p)
    base_ats = float(resume_json.get("ats", {}).get("ats_score", 62.0)) if resume else 50.0

    lexical_tokens: Optional[Counter] = None
    lexical_norm = 0.0
    if precompute_lexical and comparison_text.strip() and hasattr(embedding_engine, "tokenize_lexical"):
        lexical_tokens, lexical_norm = embedding_engine.tokenize_lexical(comparison_text)

    return CandidateMatchContext(
        raw_text=raw_text,
        candidate_skills=candidate_skills,
        candidate_set=candidate_set,
        cand_yoe=cand_yoe,
        edu_tier=edu_tier,
        edu_fields=edu_fields,
        resume_text=resume_text,
        comparison_text=comparison_text,
        base_ats=base_ats,
        location_parts=_extract_location_parts(profile.location if profile else None),
        has_parsed_resume=bool(resume is not None and (raw_text.strip() or stored_skills)),
        has_profile_skills=bool(profile_skills),
        has_target_role=bool(profile and parse_target_roles(profile.target_role)),
        has_location=bool(profile and (profile.location or "").strip()),
        lexical_tokens=lexical_tokens,
        lexical_norm=lexical_norm,
    )


_SOFT_GENERIC_SKILLS: FrozenSet[str] = frozenset({
    "communication", "leadership", "negotiation", "windows", "mac os",
})

_SUPPORTING_METHODOLOGY_SKILLS: FrozenSet[str] = frozenset({
    "agile", "scrum", "unit testing", "oop", "monitoring", "documentation",
    "troubleshooting", "data structures", "algorithms", "experimentation",
    "prototyping", "user research", "project management", "product management",
    "risk management", "audit", "budgeting",
})


def _skill_weight(skill: str, is_explicit: bool) -> float:
    """Assign higher weight to core technical/domain skills than generic soft skills or inferred defaults."""
    low = skill.lower()
    if low in _SOFT_GENERIC_SKILLS:
        base = 0.35
    elif low in _SUPPORTING_METHODOLOGY_SKILLS:
        base = 0.60
    else:
        base = 1.0
    return base if is_explicit else base * 0.5


def compute_job_scores(
    job_title: str,
    job_description: str,
    job_location: Optional[str],
    job_is_remote: bool,
    job_min_yoe: int,
    profile: Optional[Profile],
    resume: Optional[Resume],
    use_neural: bool = True,
    candidate_context: Optional[CandidateMatchContext] = None,
) -> Dict[str, Any]:
    """Compute Job Match, Resume Match, Best Match, and ATS Compatibility scores."""
    ctx = candidate_context or build_candidate_match_context(
        profile, resume, precompute_lexical=not use_neural
    )
    need_lexical = bool(
        ctx.comparison_text.strip()
        and not (use_neural and ctx.resume_text.strip())
        and ctx.lexical_tokens is not None
    )
    job_feat = _get_parsed_job_features(job_title, job_description, need_lexical=need_lexical)
    jd_skills = job_feat.jd_skills
    explicit_jd_low = job_feat.explicit_jd_low
    raw_text = ctx.raw_text
    candidate_skills = ctx.candidate_skills
    candidate_set = ctx.candidate_set

    # Compute semantic / lexical similarity up front so sparse-JD skills and role fit share it
    if not ctx.comparison_text.strip():
        semantic_sim = 0.0
    elif use_neural and ctx.resume_text.strip():
        job_text = f"{job_title}\n{job_description}"
        semantic_sim = embedding_engine.semantic_similarity(ctx.comparison_text, job_text)
    elif ctx.lexical_tokens is not None and job_feat.lexical_tokens is not None:
        semantic_sim = embedding_engine.lexical_cosine_tokens(
            ctx.lexical_tokens, ctx.lexical_norm, job_feat.lexical_tokens, job_feat.lexical_norm
        )
    else:
        job_text = f"{job_title}\n{job_description}"
        semantic_sim = embedding_engine.lexical_cosine(ctx.comparison_text, job_text)
    cos_sim_pct = semantic_sim * 100.0

    if jd_skills:
        matched: List[str] = []
        missing: List[str] = []
        matched_weight = 0.0
        total_weight = 0.0
        for s in jd_skills:
            s_low = s.lower()
            w = _skill_weight(s, is_explicit=(s_low in explicit_jd_low))
            total_weight += w
            in_cand = candidate_has_skill(s, candidate_set)
            if not in_cand and raw_text:
                cached_hit = ctx._skill_check_cache.get(s_low)
                if cached_hit is None:
                    cached_hit = skill_in_text(s, raw_text)
                    ctx._skill_check_cache[s_low] = cached_hit
                in_cand = cached_hit
            if in_cand:
                matched.append(s)
                matched_weight += w
            else:
                missing.append(s)
        s_skills = (matched_weight / total_weight) * 100.0 if total_weight > 0 else 0.0
    else:
        matched = candidate_skills[:6]
        missing = []
        s_skills = cos_sim_pct if candidate_skills else 0.0

    # Target role alignment (S_role)
    if ctx.has_target_role and profile is not None:
        role_matches = matches_target_roles(job_title, job_description, profile.target_role)
        s_role = 100.0 if role_matches else 0.0
    else:
        role_matches = False
        s_role = 0.0

    # Experience fit (S_yoe) — no inflated baseline when unready or under-qualified
    cand_yoe = ctx.cand_yoe
    req_yoe = max(0, job_min_yoe or 0)
    if req_yoe == 0 or cand_yoe >= req_yoe:
        s_yoe = 100.0 if (ctx.has_parsed_resume or ctx.has_profile_skills) else 0.0
    else:
        s_yoe = max(0.0, min(100.0, (cand_yoe / req_yoe) * 100.0))

    # Education & Location fit (S_edu, S_loc)
    s_edu = _score_education(ctx.edu_tier, ctx.edu_fields, job_feat.req_edu_tier, job_feat.req_edu_fields)
    if ctx.has_location:
        if job_is_remote and (not profile or profile.remote_pref == "REMOTE"):
            s_loc = 100.0
        elif job_location and any(part in job_location.lower() for part in ctx.location_parts):
            s_loc = 100.0
        elif job_location:
            s_loc = 20.0
        else:
            s_loc = 0.0
    elif job_is_remote and profile and profile.remote_pref == "REMOTE" and ctx.has_parsed_resume:
        s_loc = 40.0
    else:
        s_loc = 0.0

    raw_role_fit = 0.45 * s_skills + 0.20 * s_role + 0.15 * s_yoe + 0.10 * s_edu + 0.10 * s_loc
    if jd_skills and s_skills == 0.0:
        raw_role_fit = min(raw_role_fit, 20.0)
    if ctx.has_target_role and not role_matches:
        raw_role_fit = min(raw_role_fit, 35.0)
    if profile is not None and not ctx.has_target_role:
        raw_role_fit = min(raw_role_fit, 55.0)

    # Strict Role Fit Readiness Gate (Option A):
    # - 0% when no parsed resume AND missing any of {profile skills, target role, location}
    # - <= 25% when profile skills + target role + location exist without a parsed resume
    if not ctx.has_parsed_resume and (
        not ctx.has_profile_skills or not ctx.has_target_role or not ctx.has_location
    ):
        job_match_score = 0.0
    elif not ctx.has_parsed_resume:
        job_match_score = round(min(25.0, max(0.0, raw_role_fit)), 1)
    else:
        job_match_score = round(min(99.0, max(0.0, raw_role_fit)), 1)

    resume_match_score = round(
        min(99.0, 0.60 * cos_sim_pct + 0.40 * s_skills),
        1,
    )
    best_match_score = round(0.55 * job_match_score + 0.45 * resume_match_score, 1)

    if resume is None:
        ats_score = 0.0
    else:
        raw_ats = (
            0.35 * ctx.base_ats
            + 0.40 * s_skills
            + 0.15 * cos_sim_pct
            + 0.05 * s_yoe
            + 0.05 * s_edu
        )
        ats_score = round(min(99.0, max(0.0, raw_ats)), 1)

    return {
        "best_match_score": best_match_score,
        "job_match_score": job_match_score,
        "resume_match_score": resume_match_score,
        "ats_score": ats_score,
        "matched_skills": matched,
        "missing_skills": missing,
        "breakdown": {
            "skills_score": round(s_skills, 1),
            "role_score": round(s_role, 1),
            "experience_score": round(s_yoe, 1),
            "education_score": round(s_edu, 1),
            "location_score": round(s_loc, 1),
        },
    }


def _is_job_match_fresh(
    match_row: Optional[JobMatch],
    profile: Optional[Profile],
    resume: Optional[Resume],
    job: Job,
) -> bool:
    """Return True only if a saved JobMatch row is newer than profile, resume, and job updates."""
    if not match_row or not match_row.calculated_at:
        return False
    calc_at = match_row.calculated_at
    if profile and profile.updated_at and profile.updated_at > calc_at:
        return False
    if resume and resume.created_at and resume.created_at > calc_at:
        return False
    job_ts = job.synced_at or job.posted_at
    if job_ts and job_ts > calc_at:
        return False
    if resume is None and float(match_row.ats_score or 0.0) > 0.0:
        return False
    return True


def _scores_from_saved_match(
    match_row: JobMatch,
    job: Job,
    profile: Optional[Profile],
    resume: Optional[Resume],
    candidate_ctx: Optional[CandidateMatchContext] = None,
) -> Dict[str, Any]:
    """Build response score dict from a cached JobMatch row without re-running neural inference."""
    j_score = round(float(match_row.job_match_score), 1)
    r_score = round(float(match_row.resume_match_score), 1)
    a_score = round(float(match_row.ats_score), 1)
    best = round(0.55 * j_score + 0.45 * r_score, 1)
    fast = compute_job_scores(
        job_title=job.title,
        job_description=job.description,
        job_location=job.location,
        job_is_remote=bool(job.is_remote),
        job_min_yoe=job.min_yoe or 0,
        profile=profile,
        resume=resume,
        use_neural=False,
        candidate_context=candidate_ctx,
    )
    return {
        "best_match_score": best,
        "job_match_score": j_score,
        "resume_match_score": r_score,
        "ats_score": a_score,
        "matched_skills": fast["matched_skills"],
        "missing_skills": list(match_row.missing_skills or []),
        "breakdown": fast["breakdown"],
    }


class MatchingService:
    """Service layer for Tri-Score & ATS Match calculation."""

    @staticmethod
    async def get_candidate_context(db: AsyncSession, user: User):
        prof_res = await db.execute(select(Profile).where(Profile.user_id == user.user_id))
        profile = prof_res.scalar_one_or_none()
        resume = None
        if profile:
            res_q = await db.execute(
                select(Resume)
                .where(Resume.profile_id == profile.profile_id)
                .order_by(Resume.is_primary.desc(), Resume.created_at.desc())
            )
            resume = res_q.scalars().first()
            edu_q = await db.execute(
                select(Education).where(Education.profile_id == profile.profile_id)
            )
            setattr(profile, "_education_rows", list(edu_q.scalars().all()))
        return profile, resume

    @staticmethod
    async def calculate_for_job(
        db: AsyncSession,
        user: User,
        job_id: str,
        force_recalculate: bool = True,
    ) -> dict:
        try:
            job_uuid = uuid.UUID(str(job_id))
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid job ID.") from exc

        job_res = await db.execute(
            select(Job).where(
                Job.job_id == job_uuid,
                or_(Job.created_by_user_id.is_(None), Job.created_by_user_id == user.user_id),
            )
        )
        job = job_res.scalar_one_or_none()
        if not job:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

        profile, resume = await MatchingService.get_candidate_context(db, user)
        existing_res = await db.execute(
            select(JobMatch).where(JobMatch.user_id == user.user_id, JobMatch.job_id == job.job_id)
        )
        match_row = existing_res.scalars().first()

        if not force_recalculate and _is_job_match_fresh(match_row, profile, resume, job):
            saved_scores = _scores_from_saved_match(match_row, job, profile, resume)
            return {
                "job_id": str(job.job_id),
                "has_resume": resume is not None,
                "from_cache": True,
                **saved_scores,
            }

        scores = await asyncio.to_thread(
            compute_job_scores,
            job_title=job.title,
            job_description=job.description,
            job_location=job.location,
            job_is_remote=bool(job.is_remote),
            job_min_yoe=job.min_yoe or 0,
            profile=profile,
            resume=resume,
            use_neural=True,
        )

        # Persist/update JobMatch record
        now = datetime.utcnow()
        if not match_row:
            try:
                async with db.begin_nested():
                    match_row = JobMatch(
                        user_id=user.user_id,
                        job_id=job.job_id,
                        job_match_score=scores["job_match_score"],
                        resume_match_score=scores["resume_match_score"],
                        ats_score=scores["ats_score"],
                        missing_skills=scores["missing_skills"],
                        calculated_at=now,
                    )
                    db.add(match_row)
            except IntegrityError:
                match_row = (
                    await db.execute(
                        select(JobMatch).where(JobMatch.user_id == user.user_id, JobMatch.job_id == job.job_id)
                    )
                ).scalars().first()
                if match_row:
                    match_row.job_match_score = scores["job_match_score"]
                    match_row.resume_match_score = scores["resume_match_score"]
                    match_row.ats_score = scores["ats_score"]
                    match_row.missing_skills = scores["missing_skills"]
                    match_row.calculated_at = now
        else:
            match_row.job_match_score = scores["job_match_score"]
            match_row.resume_match_score = scores["resume_match_score"]
            match_row.ats_score = scores["ats_score"]
            match_row.missing_skills = scores["missing_skills"]
            match_row.calculated_at = now
        await db.commit()

        return {
            "job_id": str(job.job_id),
            "has_resume": resume is not None,
            "from_cache": False,
            **scores,
        }

    @staticmethod
    async def get_recommended_jobs(db: AsyncSession, user: User, limit: int = 10) -> List[dict]:
        safe_limit = max(1, min(50, limit))
        profile, resume = await MatchingService.get_candidate_context(db, user)
        res = await db.execute(
            select(Job, Company)
            .outerjoin(Company, Job.company_id == Company.company_id)
            .where(
                Job.status == "ACTIVE",
                or_(Job.created_by_user_id.is_(None), Job.created_by_user_id == user.user_id),
            )
            .order_by(Job.posted_at.desc())
            .limit(500)
        )
        rows = res.all()
        job_ids = [job.job_id for job, _ in rows]
        saved_by_job: Dict[Any, JobMatch] = {}
        if job_ids:
            saved_matches_res = await db.execute(
                select(JobMatch).where(
                    JobMatch.user_id == user.user_id,
                    JobMatch.job_id.in_(job_ids),
                )
            )
            saved_by_job = {m.job_id: m for m in saved_matches_res.scalars().all()}

        def _score_rows() -> List[dict]:
            candidate_ctx = build_candidate_match_context(profile, resume, precompute_lexical=True)
            scored_list = []
            for job, company in rows:
                if not is_india_job(job.location or "", job.title, job.description):
                    continue
                saved_match = saved_by_job.get(job.job_id)
                if _is_job_match_fresh(saved_match, profile, resume, job):
                    s = _scores_from_saved_match(
                        saved_match, job, profile, resume, candidate_ctx=candidate_ctx
                    )
                else:
                    s = compute_job_scores(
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
                scored_list.append(
                    {
                        "job_id": str(job.job_id),
                        "title": job.title,
                        "company_name": (company.name if company else None) or job.company_name or "Company",
                        "location": job.location,
                        "is_remote": bool(job.is_remote),
                        "source_url": job.source_url,
                        "posted_at": job.posted_at.isoformat() if job.posted_at else None,
                        **s,
                    }
                )
            scored_list.sort(
                key=lambda x: (x["best_match_score"], x["resume_match_score"], x["posted_at"] or ""),
                reverse=True,
            )
            return scored_list[:safe_limit]

        return await asyncio.to_thread(_score_rows)
