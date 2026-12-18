"""Resume Health Score engine evaluating uploaded resume quality across 6 weighted criteria."""
import re
from typing import Any, Dict, List, Optional, Sequence
from urllib.parse import urlparse

from app.modules.resumes.service import extract_experience_from_text, extract_skills_from_text

SOFT_SKILL_MARKERS = {
    "communication",
    "leadership",
    "agile",
    "scrum",
    "teamwork",
    "collaboration",
    "problem solving",
    "problem-solving",
    "project management",
    "product management",
    "mentoring",
    "negotiation",
    "stakeholder management",
    "presentation",
    "documentation",
    "critical thinking",
    "adaptability",
    "time management",
    "technical recruiting",
}

_SECTION_STOP_RE = re.compile(
    r"^(summary|professional\s+summary|profile|objective|about|career\s+objective|executive\s+summary|"
    r"summary\s+of\s+qualifications|skills|technical\s+skills|core\s+skills|key\s+skills|skills\s*&\s*tools|"
    r"competencies|core\s+competencies|technical\s+expertise|tools|tools\s*&\s*technologies|"
    r"experience|work\s+experience|professional\s+experience|employment|employment\s+history|"
    r"work\s+history|career\s+history|relevant\s+experience|industry\s+experience|"
    r"internship|internships|internship\s+experience|industrial\s+training|training|"
    r"projects|key\s+projects|academic\s+projects|personal\s+projects|relevant\s+projects|"
    r"selected\s+projects|notable\s+projects|mini\s+projects|capstone\s+projects|"
    r"academic\s*(?:&|and)\s*personal\s+projects|personal\s*(?:&|and)\s*academic\s+projects|"
    r"projects\s*(?:&|and)\s*research|engineering\s+projects|"
    r"education|academic|academics|academic\s+background|educational\s+qualifications|qualifications|"
    r"education\s*(?:&|and)\s*training|"
    r"certifications?|certificates?|licenses?(?:\s*(?:&|and)\s*certifications?)?|"
    r"courses\s*(?:&|and)\s*certifications?|certifications?\s*(?:&|and)\s*courses?|"
    r"certifications?\s*(?:&|and)\s*training|training\s*(?:&|and)\s*certifications?|"
    r"professional\s+certifications?|technical\s+certifications?|credentials|"
    r"achievements|awards|honors|leadership|leadership\s*(?:&|and)\s*activities|"
    r"positions?\s+of\s+responsibility|publications|languages|interests|areas\s+of\s+interest|"
    r"hobbies|references|strengths|core\s+strengths|coursework|relevant\s+coursework|workshops|"
    r"volunteer(?:ing)?|volunteer\s+experience|co-?curricular(?:\s+activities)?|"
    r"extra-?curricular(?:\s+activities)?|extracurricular(?:\s+activities)?|"
    r"personal\s+details|open\s+source(?:\s+contributions)?|hackathons?(?:\s*(?:&|and)\s*competitions?)?|"
    r"activities(?:\s*(?:&|and)\s*societies)?|organizations?|technical\s+proficiencies|"
    r"summary\s+of\s+skills|declaration)$",
    re.IGNORECASE,
)

_PROJECT_HEAD_RE = re.compile(
    r"^(?:key\s+|academic\s+|personal\s+|technical\s+|relevant\s+|selected\s+|notable\s+|"
    r"mini\s+|capstone\s+|engineering\s+|"
    r"academic\s*(?:&|and)\s*personal\s+|personal\s*(?:&|and)\s*academic\s+)?projects?"
    r"(?:\s*(?:&|and)\s*research|\s+undertaken)?$",
    re.IGNORECASE,
)
_CERT_HEAD_RE = re.compile(
    r"^(?:(?:professional\s+|technical\s+)?certifications?|certificates?|credentials|"
    r"licenses?(?:\s*(?:&|and)\s*certifications?)?|"
    r"courses\s*(?:&|and)\s*certifications?|certifications?\s*(?:&|and)\s*courses?|"
    r"(?:honors|awards)\s*(?:&|and)\s*certifications?|"
    r"certifications?\s*(?:&|and)\s*training|training\s*(?:&|and)\s*certifications?)$",
    re.IGNORECASE,
)
_EDU_HEAD_RE = re.compile(
    r"^(?:education(?:al)?(?:\s+(?:background|qualifications))?|academics?|qualifications?|"
    r"education\s*(?:&|and)\s*training)$",
    re.IGNORECASE,
)
_EXP_HEAD_RE = re.compile(
    r"^(?:(?:work\s+|professional\s+|relevant\s+|industry\s+|practical\s+)?experience|"
    r"(?:work\s+|professional\s+)?experience\s*(?:&|and|/)\s*internships?|"
    r"employment(?:\s+history)?|work\s+history|career\s+history|"
    r"internships?(?:\s*(?:&|and|/)\s*(?:work\s*experience|training)|\s+experience)?|"
    r"industrial\s+training|apprenticeships?)$",
    re.IGNORECASE,
)

_DEGREE_CASE_INSENSITIVE_RE = re.compile(
    r"\b(B\.?\s?Tech|M\.?\s?Tech|B\.?\s?Sc|M\.?\s?Sc|"
    r"B\.?\s?C\.?\s?A|M\.?\s?C\.?\s?A|B\.?\s?B\.?\s?A|M\.?\s?B\.?\s?A|"
    r"B\.?\s?Com|M\.?\s?Com|B\.?\s?Des|M\.?\s?Des|B\.?\s?Pharm|M\.?\s?Pharm|"
    r"Ph\.?\s?D\.?|PGDM|PGP|LL\.?\s?B|LL\.?\s?M|"
    r"Bachelor(?:'s)?|Master(?:'s)?|Doctorate|Diploma|Associate\s+Degree|"
    r"Higher\s+Secondary|Class\s+(?:XII|12|X|10)|HSC|SSC)\b",
    re.IGNORECASE,
)
# Short uppercase degrees must NOT match lowercase words like "be", "me", "ba", "ma"
_DEGREE_EXACT_RE = re.compile(
    r"\b(?:B\.E\.?|M\.E\.?|B\.A\.?|M\.A\.?|B\.S\.?|M\.S\.?|B\.Ed|M\.Ed)\b"
)

_INSTITUTION_RE = re.compile(
    r"\b(University|Institute|College|School|Academy|Polytechnic|Vidyalaya|Mahavidyalaya|"
    r"IIT|NIT|IIIT|IIM|IISc|BITS|VIT|SRM|MIT|DTU|NSUT|VTU|COEP|RVCE|Stanford|Berkeley)\b",
    re.IGNORECASE,
)
_YEAR_OR_STATUS_RE = re.compile(
    r"\b(?:19\d{2}|20\d{2}|present|current|pursuing|ongoing|expected)\b",
    re.IGNORECASE,
)

_CERT_CREDENTIAL_RE = re.compile(
    r"\b(AWS\s+Certified|SAA-C\d{2}|CLF-C\d{2}|Microsoft\s+Certified|AZ-\d{3}|DP-\d{3}|AI-\d{3}|"
    r"(?:Google\s+Cloud|GCP)\s+(?:Certified|Certificate|Digital\s+Leader|Associate|Professional)|"
    r"Google\s+(?:Data\s+Analytics|UX\s+Design|IT\s+Support|Project\s+Management|Cybersecurity|Analytics)\s+"
    r"(?:Certificate|Certified|Specialization)|"
    r"Azure\s+(?:Fundamentals|Developer\s+Associate|Administrator\s+Associate|Solutions\s+Architect|AI\s+Fundamentals)|"
    r"Certified\s+Kubernetes\s+(?:Administrator|Application\s+Developer|Security)|CKA|CKAD|CKS|"
    r"PMP\s+Certified|Project\s+Management\s+Professional|Certified\s+Scrum\s*Master|"
    r"CISSP|CompTIA\s+(?:Security\+|Network\+|A\+)|Cisco\s+(?:CCNA|CCNP)|"
    r"Oracle\s+Certified|Salesforce\s+Certified|Databricks\s+Certified|SnowPro\s+(?:Core|Certified)|"
    r"Meta\s+(?:Front-End|Back-End)\s+(?:Developer\s+)?Certificate|IBM\s+Data\s+Science\s+Professional\s+Certificate|"
    r"(?:Coursera|Udemy|NPTEL|edX|DeepLearning\.AI|Simplilearn)\s+(?:Certificate|Certification|Certified|Specialization))\b",
    re.IGNORECASE,
)

_SKILL_LINE_PREFIX_RE = re.compile(
    r"^(?:programming|languages|frameworks|libraries|developer\s+tools|tools(?:\s*&\s*technologies)?|"
    r"technologies|tech\s+stack|databases|database\s+systems|cloud(?:\s*&\s*devops)?|"
    r"operating\s+systems|skills|technical\s+skills|soft\s+skills|core\s+skills|platforms)\s*:",
    re.IGNORECASE,
)

_INTERN_RE = re.compile(
    r"\b(intern|internship|trainee|apprentice|co[\s-]*op|student\s+assistant|industrial\s+training)\b",
    re.IGNORECASE,
)

_EXPERIENCE_TERM_RE = re.compile(
    r"\b(?:19\d{2}|20\d{2}|present|current|ongoing|summer|winter|spring|fall|"
    r"months?|mos?|yrs?|years?|jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)\b",
    re.IGNORECASE,
)

_ACTION_VERB_START_RE = re.compile(
    r"^(built|designed|developed|implemented|created|engineered|trained|deployed|integrated|"
    r"architected|automated|managed|analyzed|analysed|led|collaborated|reduced|improved|"
    r"optimized|optimised|launched|delivered|maintained|migrated|refactored|configured|"
    r"utilized|worked|spearheaded|streamlined)\b",
    re.IGNORECASE,
)

_URL_RE = re.compile(
    r"(?:https?://)?(?:www\.)?(?:[a-z0-9-]+\.)+[a-z]{2,}(?:/[^\s,;|)>]*)?",
    re.IGNORECASE,
)

_CODE_OR_FILE_TLDS = {
    "js", "ts", "jsx", "tsx", "py", "html", "css", "scss", "sass", "less",
    "json", "yaml", "yml", "xml", "sql", "pdf", "docx", "doc", "png", "jpg",
    "jpeg", "svg", "gif", "csv", "txt", "md", "java", "cpp", "c", "h",
    "sh", "rb", "php", "exe", "zip", "tar", "gz", "rs",
}

_DEGREE_ABBREV_DOMAIN_RE = re.compile(
    r"^(?:b|m)\.(?:tech|com|sc|ed|des|pharm|phil|eng|arch)$",
    re.IGNORECASE,
)

_NON_PORTFOLIO_DOMAINS = {
    "gmail.com",
    "yahoo.com",
    "outlook.com",
    "hotmail.com",
    "icloud.com",
    "proton.me",
    "protonmail.com",
    "example.com",
    "example.in",
    "coursera.org",
    "udemy.com",
    "credly.com",
    "nptel.ac.in",
    "edx.org",
}


def has_degree_mention(text: str) -> bool:
    """Detect degree names without false-matching common English words like 'be' or 'me'."""
    if not text:
        return False
    return bool(_DEGREE_CASE_INSENSITIVE_RE.search(text) or _DEGREE_EXACT_RE.search(text))


def is_valid_http_url(raw: Optional[str]) -> bool:
    """Validate that a link looks like a genuine domain URL or profile path."""
    val = (raw or "").strip()
    if not val or val.lower() in {"na", "n/a", "none", "null", "-", "http://", "https://"}:
        return False
    explicit_scheme = val.lower().startswith(("http://", "https://", "www."))
    candidate = val if val.lower().startswith(("http://", "https://")) else f"https://{val}"
    try:
        parsed = urlparse(candidate)
    except ValueError:
        return False
    host = (parsed.netloc or "").lower()
    if not host or "." not in host or " " in host:
        return False
    if host.startswith(".") or host.endswith(".") or ".." in host:
        return False
    tld = host.rsplit(".", 1)[-1]
    if len(tld) < 2 or not tld.isalpha():
        return False
    if not explicit_scheme:
        if tld in _CODE_OR_FILE_TLDS or _DEGREE_ABBREV_DOMAIN_RE.match(host):
            return False
        if not parsed.path and len(host.split(".", 1)[0]) <= 1:
            return False
    return True


def _classify_url(url: str) -> str:
    low = url.lower()
    if "linkedin.com" in low:
        return "linkedin"
    if "github.com" in low or "gitlab.com" in low or "bitbucket.org" in low:
        if ".github.io" in low:
            return "website"
        return "github"
    return "website"


_PLACEHOLDER_SLUGS = {
    "your-name",
    "yourname",
    "username",
    "user",
    "example",
    "placeholder",
    "profile",
    "handle",
}


def _has_profile_path(kind: str, candidate: str) -> bool:
    """Ensure LinkedIn/GitHub links point to an actual non-placeholder user profile."""
    parsed = urlparse(candidate)
    path = (parsed.path or "").strip("/")
    if kind == "linkedin":
        low_path = path.lower()
        if not low_path.startswith(("in/", "pub/")):
            return False
        slug = low_path.split("/", 1)[-1].strip().strip("/")
        return (
            len(slug) >= 2
            and any(ch.isalnum() for ch in slug)
            and slug not in _PLACEHOLDER_SLUGS
        )
    if kind == "github":
        slug = path.lower().split("/", 1)[0].strip()
        return (
            len(slug) >= 2
            and any(ch.isalnum() for ch in slug)
            and slug not in _PLACEHOLDER_SLUGS
        )
    return True


def _extract_resume_links(raw_text: str, parsed_links: Sequence[str] = ()) -> Dict[str, Any]:
    """Extract LinkedIn, GitHub, and website URLs strictly from the uploaded resume."""
    found: Dict[str, List[str]] = {"linkedin": [], "github": [], "website": []}
    seen = set()
    incomplete_root_link = False

    def _add_candidate(raw_url: str) -> None:
        nonlocal incomplete_root_link
        cleaned = (raw_url or "").strip().rstrip(".,;:)")
        if not is_valid_http_url(cleaned):
            return
        candidate = cleaned if cleaned.lower().startswith(("http://", "https://")) else f"https://{cleaned}"
        host = urlparse(candidate).netloc.lower()
        if host.startswith("www."):
            host = host[4:]
        if host in _NON_PORTFOLIO_DOMAINS or any(host.endswith(f".{d}") for d in _NON_PORTFOLIO_DOMAINS):
            return
        norm_key = candidate.lower().rstrip("/")
        if norm_key in seen:
            return
        seen.add(norm_key)
        kind = _classify_url(candidate)
        if kind == "linkedin" and "/company/" in candidate.lower() and "/in/" not in candidate.lower():
            return
        if not _has_profile_path(kind, candidate):
            incomplete_root_link = True
            return
        found[kind].append(candidate)

    for lnk in parsed_links or ():
        _add_candidate(str(lnk))

    if raw_text:
        def _heal_wrapped_url(m: re.Match[str]) -> str:
            prefix, nxt = m.group(1), m.group(2)
            if nxt.endswith(":") or _SECTION_STOP_RE.match(nxt.rstrip(":")):
                return m.group(0)
            return f"{prefix}{nxt}"

        unwrapped = re.sub(
            r"((?:https?://[^\s]+/|(?:linkedin\.com/in|github\.com)/))[ \t]*\n[ \t]*([A-Za-z0-9_.-]+:?)",
            _heal_wrapped_url,
            raw_text,
            flags=re.IGNORECASE,
        )

        scrubbed = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", " ", unwrapped)
        for match in _URL_RE.finditer(scrubbed):
            _add_candidate(match.group(0))

        for m in re.finditer(r"\blinkedin\s*[:\-]\s*(/in/[A-Za-z0-9_.-]+|[A-Za-z0-9_.-]{3,})", unwrapped, re.I):
            handle = m.group(1).strip()
            if handle.lower() not in {"na", "n/a", "none", "null", "profile", "link", "url", "com"} and "." not in handle:
                path = handle if handle.startswith("/in/") else f"/in/{handle.lstrip('@/')}"
                _add_candidate(f"https://www.linkedin.com{path}")

        for m in re.finditer(
            r"\bgithub\s*[:\-]\s*@?([A-Za-z0-9][A-Za-z0-9_-]{1,38}(?:/[A-Za-z0-9_.-]+)?)",
            unwrapped,
            re.I,
        ):
            handle = m.group(1).strip()
            if (
                handle.lower() not in {"na", "n/a", "none", "null", "profile", "link", "url", "com", "actions", "pages"}
                and "." not in handle
            ):
                _add_candidate(f"https://github.com/{handle}")

    return {**found, "incomplete_root": incomplete_root_link}


def _strip_invisible_chars(text: str) -> str:
    """Remove zero-width / BOM characters (commonly exported by Google Docs & Canva PDFs)."""
    return re.sub(r"[\u200b-\u200f\u2060\ufeff]", "", text or "").replace("\u00a0", " ")


def _extract_resume_sections(raw_text: str) -> Dict[str, List[str]]:
    """Split resume text cleanly into Projects, Certifications, Education, and Experience blocks."""
    sections: Dict[str, List[str]] = {
        "projects": [],
        "certifications": [],
        "education": [],
        "experience": [],
    }
    cleaned_raw = _strip_invisible_chars(raw_text)
    if not cleaned_raw:
        return sections

    current: Optional[str] = None
    for raw_ln in cleaned_raw.splitlines():
        ln = re.sub(r"\s+", " ", raw_ln).strip()
        if not ln:
            continue

        if ":" in ln:
            prefix, rest = ln.split(":", 1)
            clean_prefix = prefix.strip(":-•▪● ").strip()
            rest = rest.strip()
            if rest and len(clean_prefix) <= 35:
                if _PROJECT_HEAD_RE.match(clean_prefix):
                    current = "projects"
                    sections["projects"].append(rest)
                    continue
                if _CERT_HEAD_RE.match(clean_prefix):
                    current = "certifications"
                    sections["certifications"].append(rest)
                    continue
                if _EDU_HEAD_RE.match(clean_prefix):
                    current = "education"
                    sections["education"].append(rest)
                    continue
                if _EXP_HEAD_RE.match(clean_prefix):
                    current = "experience"
                    sections["experience"].append(rest)
                    continue
                if _SECTION_STOP_RE.match(clean_prefix):
                    current = None
                    continue

        hdr = ln.strip(":-•▪● ").strip()
        if len(hdr) <= 50:
            if _PROJECT_HEAD_RE.match(hdr):
                current = "projects"
                continue
            if _CERT_HEAD_RE.match(hdr):
                current = "certifications"
                continue
            if _EDU_HEAD_RE.match(hdr):
                current = "education"
                continue
            if _EXP_HEAD_RE.match(hdr):
                current = "experience"
                continue
            if _SECTION_STOP_RE.match(hdr):
                current = None
                continue
        if current:
            sections[current].append(ln)
    return sections


def _parse_resume_projects(project_lines: List[str]) -> List[Dict[str, Any]]:
    """Parse resume project lines into structured items to assess detail quality."""
    if not project_lines:
        return []
    items: List[Dict[str, Any]] = []
    cur: Optional[Dict[str, Any]] = None
    for ln in project_lines:
        is_bullet = ln.startswith(("•", "-", "*", "▪", "●", "–", "◦", "‣"))
        clean = ln.lstrip("•-*▪●–◦‣ ").strip()
        clean = re.sub(r"^(?:\d+[.)]|\[\d+\])\s+", "", clean).strip()
        if not clean or clean.lower() in {"none", "n/a", "nil", "not applicable"}:
            continue
        has_link = bool(_URL_RE.search(clean))
        if is_bullet and cur is not None:
            cur["details"].append(clean)
            if has_link:
                cur["has_link"] = True
            continue
        is_label = clean.lower().startswith(
            ("tech stack:", "technologies:", "tools:", "stack:", "github:", "live:", "demo:", "repo:")
        )
        split_sep_check = next((sep for sep in (" | ", " - ", " – ", " — ", ": ") if sep in clean), None)
        has_project_title = bool(
            split_sep_check
            and not is_label
            and len(clean.split(split_sep_check, 1)[0].strip()) <= 60
            and not _ACTION_VERB_START_RE.match(clean)
        )
        if cur is not None and not has_project_title and (
            is_label
            or _ACTION_VERB_START_RE.match(clean)
            or len(clean) > 90
            or clean.endswith(".")
        ):
            cur["details"].append(clean)
            if has_link:
                cur["has_link"] = True
            continue

        if cur is not None:
            items.append(cur)

        split_sep = next((sep for sep in (" | ", " - ", " – ", " — ", ": ") if sep in clean), None)
        if split_sep:
            title_part, rest_part = clean.split(split_sep, 1)
            title = title_part.strip()
            details = [rest_part.strip()] if rest_part.strip() else []
        else:
            title = clean
            details = []

        cur = {
            "title": title[:120],
            "details": details,
            "tech_stack": extract_skills_from_text(clean),
            "has_link": has_link,
        }
    if cur is not None:
        items.append(cur)

    for it in items:
        joined = " ".join(it["details"])
        it["description"] = joined
        it["tech_stack"] = list(dict.fromkeys([*it["tech_stack"], *extract_skills_from_text(joined)]))
    return items


def _parse_resume_certifications(
    cert_lines: List[str], raw_text: str, explicit_empty: bool = False
) -> List[Dict[str, Any]]:
    """Extract certification records strictly from resume Certifications section or credentials."""
    certs: List[Dict[str, Any]] = []
    seen = set()

    for ln in cert_lines:
        clean = ln.lstrip("•-*▪●–◦‣ ").strip()
        clean = re.sub(r"^(?:\d+[.)]|\[\d+\])\s+", "", clean).strip()
        if len(clean) < 3 or clean.lower() in {"none", "n/a", "nil", "not applicable", "none yet"}:
            continue
        key = clean.lower()
        if key not in seen:
            seen.add(key)
            has_year = bool(re.search(r"\b(?:19|20)\d{2}\b", clean))
            has_sep = any(sep in clean for sep in (" - ", "|", "—", "–", "by ", "from ", ",", "("))
            certs.append(
                {
                    "name": clean[:160],
                    "has_details": bool(has_year or (has_sep and len(clean) >= 14)),
                }
            )

    if not certs and not explicit_empty and raw_text:
        for m in _CERT_CREDENTIAL_RE.finditer(raw_text):
            phrase = m.group(0).strip()
            line_start = raw_text.rfind("\n", 0, m.start()) + 1
            line_end = raw_text.find("\n", m.end())
            stop_idx = len(raw_text) if line_end == -1 else line_end
            line_txt = raw_text[line_start:stop_idx].strip()
            if _SKILL_LINE_PREFIX_RE.match(line_txt):
                continue
            key = line_txt[:100].lower() if len(line_txt) <= 120 else phrase.lower()
            if key not in seen:
                seen.add(key)
                has_year = bool(re.search(r"\b(?:19|20)\d{2}\b", line_txt))
                has_sep = any(sep in line_txt for sep in (" - ", "|", "—", "–", "by ", "from ", ",", "("))
                certs.append(
                    {
                        "name": line_txt[:160] if len(line_txt) <= 120 else phrase,
                        "has_details": bool(has_year or (has_sep and len(line_txt) >= 14)),
                    }
                )
    return certs


def _has_quality_project(
    title: Optional[str], description: Optional[str], tech_stack: Sequence[str], has_link: bool
) -> bool:
    t = (title or "").strip()
    if len(t) < 3:
        return False
    desc = (description or "").strip()
    stack = [s for s in (tech_stack or []) if (s or "").strip()]
    return len(desc) >= 25 or (len(stack) >= 1 and (len(desc) >= 10 or has_link))


def _evaluate_resume_experience_block(exp_lines: List[str]) -> Dict[str, bool]:
    """Inspect Experience/Internship lines directly for roles, terms, and descriptions."""
    meaningful = [
        ln.lstrip("•-*▪●–◦‣ ").strip()
        for ln in exp_lines
        if ln.strip() and ln.strip().lower() not in {"none", "n/a", "nil", "fresher", "not applicable"}
    ]
    if not meaningful:
        return {"has_entry": False, "has_detail": False, "has_intern": False}

    blob = " ".join(meaningful)
    has_intern = bool(_INTERN_RE.search(blob))
    has_term = bool(_EXPERIENCE_TERM_RE.search(blob))
    has_bullet_or_desc = any(
        ln.startswith(("•", "-", "*", "▪", "●", "–", "◦", "‣"))
        or len(ln.split()) >= 7
        or bool(_ACTION_VERB_START_RE.match(ln.lstrip("•-*▪●–◦‣ ").strip()))
        for ln in exp_lines
    )
    return {
        "has_entry": True,
        "has_detail": has_bullet_or_desc and (has_term or len(meaningful) >= 2),
        "has_intern": has_intern,
    }


def _build_criteria_payload(
    *,
    skills_score: int,
    skills_status: str,
    skills_summary: str,
    skills_msg: str,
    skills_tip: str,
    exp_score: int,
    exp_status: str,
    exp_summary: str,
    exp_msg: str,
    exp_tip: str,
    cert_score: int,
    cert_status: str,
    cert_summary: str,
    cert_msg: str,
    cert_tip: str,
    links_score: int,
    links_status: str,
    links_summary: str,
    links_msg: str,
    links_tip: str,
    proj_score: int,
    proj_status: str,
    proj_summary: str,
    proj_msg: str,
    proj_tip: str,
    edu_score: int,
    edu_status: str,
    edu_summary: str,
    edu_msg: str,
    edu_tip: str,
) -> List[Dict[str, Any]]:
    return [
        {
            "key": "skills",
            "label": "Skills & Tools",
            "weight": 20,
            "score": skills_score,
            "status": skills_status,
            "summary": skills_summary,
            "recommendation": skills_msg,
            "improvement_tip": skills_tip,
        },
        {
            "key": "experience",
            "label": "Experience / Internships",
            "weight": 20,
            "score": exp_score,
            "status": exp_status,
            "summary": exp_summary,
            "recommendation": exp_msg,
            "improvement_tip": exp_tip,
        },
        {
            "key": "certifications",
            "label": "Certifications",
            "weight": 15,
            "score": cert_score,
            "status": cert_status,
            "summary": cert_summary,
            "recommendation": cert_msg,
            "improvement_tip": cert_tip,
        },
        {
            "key": "links",
            "label": "Professional Links",
            "weight": 15,
            "score": links_score,
            "status": links_status,
            "summary": links_summary,
            "recommendation": links_msg,
            "improvement_tip": links_tip,
        },
        {
            "key": "projects",
            "label": "Projects",
            "weight": 15,
            "score": proj_score,
            "status": proj_status,
            "summary": proj_summary,
            "recommendation": proj_msg,
            "improvement_tip": proj_tip,
        },
        {
            "key": "education",
            "label": "Education",
            "weight": 15,
            "score": edu_score,
            "status": edu_status,
            "summary": edu_summary,
            "recommendation": edu_msg,
            "improvement_tip": edu_tip,
        },
    ]


def compute_resume_health_score(*, resume: Optional[Any] = None) -> Dict[str, Any]:
    """Compute transparent 0-100 Resume Health Score strictly from the uploaded resume."""
    raw_text = _strip_invisible_chars(getattr(resume, "raw_text", None) or "").strip() if resume is not None else ""
    parsed_json = dict(getattr(resume, "parsed_json", None) or {}) if resume is not None else {}

    if resume is None or not raw_text:
        criteria = _build_criteria_payload(
            skills_score=0,
            skills_status="missing",
            skills_summary="No resume uploaded yet",
            skills_msg="Include at least 6 relevant technical skills, soft skills, and tools in your resume.",
            skills_tip="",
            exp_score=0,
            exp_status="missing",
            exp_summary="No resume uploaded yet",
            exp_msg="Include work experience, internships, or 2 detailed academic/practical projects in your resume.",
            exp_tip="",
            cert_score=0,
            cert_status="missing",
            cert_summary="No resume uploaded yet",
            cert_msg="Add relevant technical or professional certifications (with issuer and year) to your resume.",
            cert_tip="",
            links_score=0,
            links_status="missing",
            links_summary="No resume uploaded yet",
            links_msg="Include at least one clickable or full URL to LinkedIn, GitHub, or your personal website.",
            links_tip="",
            proj_score=0,
            proj_status="missing",
            proj_summary="No resume uploaded yet",
            proj_msg="Include academic, personal, or professional projects with descriptions and tools used.",
            proj_tip="",
            edu_score=0,
            edu_status="missing",
            edu_summary="No resume uploaded yet",
            edu_msg="Include your institution, degree, field of study, and graduation dates in your resume.",
            edu_tip="",
        )
        recommendations = [
            {
                "key": c["key"],
                "label": c["label"],
                "severity": "missing",
                "weight": c["weight"],
                "score": 0,
                "message": c["recommendation"],
            }
            for c in criteria
        ]
        return {
            "overall_score": 0,
            "is_complete": False,
            "status_message": "Upload a resume (PDF or DOCX) to evaluate your Resume Health Score.",
            "has_active_resume": False,
            "criteria": criteria,
            "recommendations": recommendations,
        }

    sections = _extract_resume_sections(raw_text)

    # 1. Skills & Tools (20%) — strictly from resume skills + soft skills found in resume
    resume_skills: List[str] = []
    seen_skills = set()
    for sk in [*(parsed_json.get("skills") or []), *extract_skills_from_text(raw_text)]:
        val = str(sk or "").strip()
        if val and val.lower() not in seen_skills:
            seen_skills.add(val.lower())
            resume_skills.append(val)

    raw_soft_hits: List[str] = []
    low_raw = raw_text.lower()
    for marker in SOFT_SKILL_MARKERS:
        if marker not in seen_skills and re.search(rf"\b{re.escape(marker)}\b", low_raw):
            raw_soft_hits.append(marker.title())
            seen_skills.add(marker)
    resume_skills.extend(raw_soft_hits)

    skill_count = len(resume_skills)
    has_soft_skill = any(s.lower() in SOFT_SKILL_MARKERS for s in resume_skills) or bool(raw_soft_hits)
    if skill_count >= 6:
        skills_score = 20
        skills_status = "complete"
        skills_summary = f"{skill_count} skills & tools found in resume"
        skills_msg = ""
        skills_tip = (
            "Consider adding 1–2 soft or collaboration skills (e.g., Communication, Agile, Leadership) to your resume."
            if not has_soft_skill
            else ""
        )
    elif skill_count >= 3:
        skills_score = 14
        skills_status = "incomplete"
        skills_summary = f"{skill_count}/6 recommended skills & tools in resume"
        skills_msg = (
            f"Your resume lists {skill_count} skills. Add at least {6 - skill_count} more technical tools or soft skills."
        )
        skills_tip = skills_msg
    elif skill_count >= 1:
        skills_score = 7
        skills_status = "incomplete"
        skills_summary = f"Only {skill_count} skill(s) detected in resume"
        skills_msg = "Expand your resume's Skills section to include at least 6 relevant technical tools and soft skills."
        skills_tip = skills_msg
    else:
        skills_score = 0
        skills_status = "missing"
        skills_summary = "No Skills section or skills found in resume"
        skills_msg = "Add a Skills section listing relevant technical skills, soft skills, and tools (at least 6 recommended)."
        skills_tip = skills_msg

    # 2. Projects (15%) — strictly from resume Projects block
    parsed_projects = _parse_resume_projects(sections["projects"])
    all_projects = [
        {
            "title": rp["title"],
            "quality": _has_quality_project(rp["title"], rp["description"], rp["tech_stack"], rp["has_link"]),
            "has_link": rp["has_link"],
        }
        for rp in parsed_projects
    ]
    total_projects = len(all_projects)
    quality_projects = sum(1 for p in all_projects if p["quality"])

    if quality_projects >= 1:
        proj_score = 15
        proj_status = "complete"
        proj_summary = f"{total_projects} project(s) with details in resume"
        proj_msg = ""
        if total_projects == 1:
            proj_tip = "Consider adding a second project or including GitHub/live demo links under your projects."
        elif not any(p["has_link"] for p in all_projects):
            proj_tip = "Consider including GitHub repository or live demo links directly under your projects."
        else:
            proj_tip = ""
    elif total_projects >= 1:
        proj_score = 8
        proj_status = "incomplete"
        proj_summary = f"{total_projects} project title(s) listed without sufficient detail"
        proj_msg = "Expand your project entries with what you built, technologies used, and outcomes or links."
        proj_tip = proj_msg
    else:
        proj_score = 0
        proj_status = "missing"
        proj_summary = "No Projects section found in resume"
        proj_msg = "Add a Projects section highlighting academic, personal, or professional builds and the tools used."
        proj_tip = proj_msg

    # 3. Experience / Internships (20%) — strictly from resume with Fresher & Student project credit
    resume_exp_info = extract_experience_from_text(raw_text)
    resume_exp_block = _evaluate_resume_experience_block(sections["experience"])
    has_dated_intern = resume_exp_info.get("level") == "intern" and (
        "mos)" in str(resume_exp_info.get("label") or "") or resume_exp_block["has_entry"]
    )
    resume_has_formal_exp = bool(
        float(resume_exp_info.get("yoe") or 0) > 0
        or resume_exp_info.get("level") in {"experienced", "early_career"}
        or has_dated_intern
        or resume_exp_block["has_entry"]
    )
    raw_bullet_lines = sum(
        1 for ln in raw_text.splitlines()
        if ln.strip().startswith(("•", "-", "*", "▪", "●", "–", "◦", "‣"))
    )
    resume_bullets_count = max(len(parsed_json.get("bullets") or []), raw_bullet_lines)

    if resume_has_formal_exp:
        has_real_detail = resume_exp_block["has_detail"] or (resume_bullets_count >= 1 or len(raw_text.split()) >= 80)
        if has_real_detail:
            exp_score = 20
            exp_status = "complete"
            exp_summary = (
                "Internship / practical experience found in resume"
                if (resume_exp_info.get("level") == "intern" or resume_exp_block["has_intern"])
                else "Work experience found in resume"
            )
            exp_msg = ""
            exp_tip = (
                "Add 2–3 quantified achievement bullets under your experience section to boost recruiter impact."
                if resume_bullets_count < 2
                else ""
            )
        else:
            exp_score = 12
            exp_status = "incomplete"
            exp_summary = "Experience entry needs dates & impact bullets"
            exp_msg = "Include role duration dates and bullet points describing responsibilities and results."
            exp_tip = exp_msg
    elif quality_projects >= 2 or (quality_projects >= 1 and total_projects >= 2):
        exp_score = 20
        exp_status = "complete"
        exp_summary = "Credited via practical & academic projects (Fresher-friendly)"
        exp_msg = ""
        exp_tip = (
            "Accepted via practical projects in your resume—adding an internship or work role later will strengthen it further."
        )
    elif total_projects >= 1:
        exp_score = 12
        exp_status = "incomplete"
        exp_summary = "1 project found; add an internship or 2nd project"
        exp_msg = (
            "No work experience or internship found yet—add an internship or a 2nd detailed project for full fresher credit."
        )
        exp_tip = exp_msg
    else:
        exp_score = 0
        exp_status = "missing"
        exp_summary = "No work experience, internship, or practical projects found"
        exp_msg = "Add work experience, an internship, or 2 detailed academic/practical projects to your resume."
        exp_tip = exp_msg

    # 4. Certifications (15%) — strictly from resume
    explicit_empty_cert = any(
        ln.lstrip("•-*▪●–◦‣ ").strip().lower() in {"none", "n/a", "nil", "not applicable", "none yet"}
        for ln in sections["certifications"]
    )
    resume_certs = _parse_resume_certifications(
        sections["certifications"], raw_text, explicit_empty=explicit_empty_cert
    )
    if any(c["has_details"] for c in resume_certs):
        cert_score = 15
        cert_status = "complete"
        cert_summary = f"{len(resume_certs)} certification(s) found in resume"
        cert_msg = ""
        cert_tip = (
            "Consider including the issuing organization and completion year beside each certification."
            if not any(re.search(r"\b(?:19|20)\d{2}\b", c["name"]) for c in resume_certs)
            else ""
        )
    elif len(resume_certs) >= 1:
        cert_score = 10
        cert_status = "incomplete"
        cert_summary = f"{len(resume_certs)} certification listed without issuer/year details"
        cert_msg = "Include full certification title, issuing organization, and completion year in your resume."
        cert_tip = cert_msg
    else:
        cert_score = 0
        cert_status = "missing"
        cert_summary = "No Certifications found in resume"
        cert_msg = "Add relevant professional or technical certifications (e.g., AWS, Coursera, NPTEL, Google) to your resume."
        cert_tip = cert_msg

    # 5. Professional Links (15%) — strictly from resume text + embedded PDF/DOCX hyperlinks
    resume_links = _extract_resume_links(raw_text, parsed_links=parsed_json.get("links") or ())
    valid_link_kinds = {kind for kind in ("linkedin", "github", "website") if resume_links[kind]}
    if len(valid_link_kinds) >= 1:
        links_score = 15
        links_status = "complete"
        pretty_kinds = ", ".join(k.capitalize() for k in ("linkedin", "github", "website") if k in valid_link_kinds)
        links_summary = f"Found in resume: {pretty_kinds}"
        links_msg = ""
        if len(valid_link_kinds) == 1:
            if "github" in valid_link_kinds:
                links_tip = "Consider also adding your LinkedIn profile or personal portfolio URL alongside GitHub."
            elif "linkedin" in valid_link_kinds:
                links_tip = "Consider also adding your GitHub profile or personal portfolio URL alongside LinkedIn."
            else:
                links_tip = "Consider also adding your LinkedIn or GitHub profile URL alongside your personal website."
        else:
            links_tip = ""
    elif resume_links.get("incomplete_root"):
        links_score = 5
        links_status = "incomplete"
        links_summary = "Incomplete LinkedIn/GitHub link in resume"
        links_msg = "Include your full profile path (e.g., linkedin.com/in/your-name or github.com/username) in your resume."
        links_tip = links_msg
    else:
        links_score = 0
        links_status = "missing"
        links_summary = "No LinkedIn, GitHub, or personal website found"
        links_msg = "Include at least one full link (LinkedIn, GitHub, or personal website) in your resume header."
        links_tip = links_msg

    # 6. Education (15%) — strictly from resume Education section or co-located degree lines
    if sections["education"]:
        edu_blob = " ".join(sections["education"])
        resume_has_degree = has_degree_mention(edu_blob)
        resume_has_inst = bool(_INSTITUTION_RE.search(edu_blob))
        resume_has_dates = bool(_YEAR_OR_STATUS_RE.search(edu_blob))
        edu_complete = resume_has_degree and resume_has_dates
        edu_partial = resume_has_degree or resume_has_inst
    else:
        raw_lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
        edu_blob = ""
        edu_complete = False
        edu_partial = False
        for i in range(len(raw_lines)):
            window = " ".join(raw_lines[i:i + 2])
            if has_degree_mention(window):
                has_i = bool(_INSTITUTION_RE.search(window))
                has_d = bool(_YEAR_OR_STATUS_RE.search(window))
                if has_i and has_d:
                    edu_blob = window
                    edu_complete = True
                    break
                if has_i or has_d:
                    edu_blob = window
                    edu_partial = True

    if edu_complete:
        edu_score = 15
        edu_status = "complete"
        edu_summary = "Degree, institution & dates verified in resume"
        edu_msg = ""
        edu_tip = (
            "Consider mentioning your field of study / specialization clearly under Education."
            if not re.search(r"\b(in|major|engineering|science|arts|commerce|management|computer|it|data)\b", edu_blob, re.I)
            else ""
        )
    elif edu_partial:
        edu_score = 9
        edu_status = "incomplete"
        edu_summary = "Education entry missing degree, institution, or dates"
        edu_msg = "Include your institution name, degree/major, and graduation year/status in your resume's Education section."
        edu_tip = edu_msg
    else:
        edu_score = 0
        edu_status = "missing"
        edu_summary = "No Education details found in resume"
        edu_msg = "Add an Education section with your university/college, degree, field of study, and dates to your resume."
        edu_tip = edu_msg

    criteria = _build_criteria_payload(
        skills_score=skills_score,
        skills_status=skills_status,
        skills_summary=skills_summary,
        skills_msg=skills_msg,
        skills_tip=skills_tip,
        exp_score=exp_score,
        exp_status=exp_status,
        exp_summary=exp_summary,
        exp_msg=exp_msg,
        exp_tip=exp_tip,
        cert_score=cert_score,
        cert_status=cert_status,
        cert_summary=cert_summary,
        cert_msg=cert_msg,
        cert_tip=cert_tip,
        links_score=links_score,
        links_status=links_status,
        links_summary=links_summary,
        links_msg=links_msg,
        links_tip=links_tip,
        proj_score=proj_score,
        proj_status=proj_status,
        proj_summary=proj_summary,
        proj_msg=proj_msg,
        proj_tip=proj_tip,
        edu_score=edu_score,
        edu_status=edu_status,
        edu_summary=edu_summary,
        edu_msg=edu_msg,
        edu_tip=edu_tip,
    )

    overall_score = int(round(sum(c["score"] for c in criteria)))
    is_complete = overall_score >= 100

    recommendations: List[Dict[str, Any]] = []
    for c in criteria:
        if c["status"] != "complete":
            recommendations.append(
                {
                    "key": c["key"],
                    "label": c["label"],
                    "severity": c["status"],
                    "weight": c["weight"],
                    "score": c["score"],
                    "message": c["recommendation"],
                }
            )
        elif c["improvement_tip"]:
            recommendations.append(
                {
                    "key": c["key"],
                    "label": c["label"],
                    "severity": "tip",
                    "weight": c["weight"],
                    "score": c["score"],
                    "message": c["improvement_tip"],
                }
            )

    if is_complete:
        status_message = "Your resume meets all the essential profile criteria!"
    elif overall_score >= 80:
        status_message = "Strong resume! Update your uploaded resume with the items below to reach 100%."
    elif overall_score >= 50:
        status_message = "Good start—add the missing details below into your resume and upload the updated file."
    else:
        status_message = "Your uploaded resume is missing key sections—review the recommendations below to improve it."

    return {
        "overall_score": overall_score,
        "is_complete": is_complete,
        "status_message": status_message,
        "has_active_resume": True,
        "criteria": criteria,
        "recommendations": recommendations,
    }
