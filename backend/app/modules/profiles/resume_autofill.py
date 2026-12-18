"""Resume-to-Profile Structured Extraction Helper (LLM + Deterministic Fallback)"""
import json
import os
import re
from typing import Any, Dict, List, Optional

import httpx

from app.common.validators import validate_http_url
from app.core.config import settings
from app.core.logging import logger
from app.modules.resumes.service import extract_skills_from_text

AUTOFILL_SYSTEM_PROMPT = """You are a precise resume parser. First determine if the document is actually a candidate resume/CV. Return ONLY valid JSON with this exact schema:
{
  "is_resume": true,
  "full_name": "string or empty",
  "phone": "string or empty",
  "linkedin_url": "string or empty",
  "headline": "short professional title e.g. AI Engineer, or empty",
  "bio": "1-3 sentence professional summary if present, or empty",
  "location": "city/country e.g. Bengaluru, India, or empty",
  "target_role": "primary role title, or empty",
  "yoe": 0.0,
  "skills": ["Skill1", "Skill2"],
  "education": [
    {
      "institution": "University or College Name",
      "degree": "e.g. B.Tech, B.E, M.Sc",
      "field_of_study": "e.g. Computer Science",
      "start_date": "YYYY-MM or YYYY or null",
      "end_date": "YYYY-MM or YYYY or null",
      "gpa": null
    }
  ],
  "experience": [
    {
      "company": "Company Name",
      "title": "Job Title",
      "location": "City or Remote or empty",
      "start_date": "YYYY-MM or YYYY or null",
      "end_date": "YYYY-MM or YYYY or null",
      "is_current": false,
      "bullets": ["Achievement 1", "Achievement 2"]
    }
  ]
}
Rules:
- If the document is NOT a resume or CV (for example: an invoice, receipt, bank statement, textbook, research paper, article, form, or unrelated document), set "is_resume": false and leave other fields empty.
- Never fabricate companies, degrees, dates, or skills not present in the resume text.
- Format dates as YYYY-MM when month is known, or YYYY when only year is known.
- If a role says Present/Current, set is_current=true and end_date=null.
"""

MONTH_MAP = {
    "jan": "01", "january": "01",
    "feb": "02", "february": "02",
    "mar": "03", "march": "03",
    "apr": "04", "april": "04",
    "may": "05",
    "jun": "06", "june": "06",
    "jul": "07", "july": "07",
    "aug": "08", "august": "08",
    "sep": "09", "sept": "09", "september": "09",
    "oct": "10", "october": "10",
    "nov": "11", "november": "11",
    "dec": "12", "december": "12",
}


def _normalize_date_str(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    val = str(raw).strip()
    if not val or val.lower() in ("present", "current", "now", "ongoing", "null", "none"):
        return None
    if re.match(r"^\d{4}-\d{2}(-\d{2})?$", val):
        return val[:7]
    if re.match(r"^\d{4}$", val):
        return f"{val}-01"
    m = re.search(r"\b([A-Za-z]{3,9})\s+(\d{4})\b", val)
    if m:
        mon = MONTH_MAP.get(m.group(1).lower())
        if mon:
            return f"{m.group(2)}-{mon}"
    y = re.search(r"\b(19\d{2}|20\d{2})\b", val)
    if y:
        return f"{y.group(1)}-01"
    return None


async def _extract_with_llm(raw_text: str) -> Optional[Dict[str, Any]]:
    groq_key = (settings.GROQ_API_KEY or os.getenv("GROQ_API_KEY", "")).strip()
    openai_key = (settings.OPENAI_API_KEY or os.getenv("OPENAI_API_KEY", "")).strip()

    if groq_key:
        url = "https://api.groq.com/openai/v1/chat/completions"
        headers = {"Authorization": f"Bearer {groq_key}"}
        model = "llama-3.1-8b-instant"
    elif openai_key:
        url = "https://api.openai.com/v1/chat/completions"
        headers = {"Authorization": f"Bearer {openai_key}"}
        model = "gpt-4o-mini"
    else:
        return None

    payload = {
        "model": model,
        "temperature": 0.1,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": AUTOFILL_SYSTEM_PROMPT},
            {"role": "user", "content": f"<RESUME_TEXT>\n{raw_text[:12000]}\n</RESUME_TEXT>"},
        ],
    }

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(url, headers=headers, json=payload)
            if resp.status_code != 200:
                logger.warning(f"Resume autofill LLM returned HTTP {resp.status_code}")
                return None
            content = resp.json()["choices"][0]["message"]["content"]
            parsed = json.loads(content)
            return parsed if isinstance(parsed, dict) else None
    except Exception as exc:
        logger.warning(f"Resume autofill LLM request failed: {type(exc).__name__}")
        return None


def _extract_deterministic(raw_text: str, baseline_skills: List[str]) -> Dict[str, Any]:
    lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]

    # Full name: first clean line without email/url/digits
    full_name = ""
    for ln in lines[:5]:
        if "@" in ln or "http" in ln.lower() or re.search(r"\d{4,}", ln):
            continue
        words = ln.split()
        if 1 <= len(words) <= 5 and len(ln) <= 60:
            full_name = ln.title() if ln.isupper() else ln
            break

    # Phone
    phone = ""
    phone_match = re.search(
        r"(?:\+?\d{1,3}[\s-]?)?(?:\(?\d{3,5}\)?[\s.-]?)?\d{5}[\s.-]?\d{5}|\+?\d{1,3}[\s-]?\d{3}[\s.-]?\d{3}[\s.-]?\d{4}",
        raw_text,
    )
    if phone_match:
        phone = phone_match.group(0).strip()

    # LinkedIn URL
    linkedin_url = ""
    li_match = re.search(r"(?:https?://)?(?:www\.)?linkedin\.com/in/[A-Za-z0-9_.-]+/?", raw_text, re.I)
    if li_match:
        url = li_match.group(0)
        linkedin_url = url if url.startswith("http") else f"https://{url}"

    # Headline / target role
    headline = ""
    role_kw = re.compile(
        r"\b(Engineer|Developer|Analyst|Scientist|Architect|Manager|Designer|Consultant|Intern|Lead)\b",
        re.I,
    )
    for ln in lines[1:8]:
        if "@" in ln or "http" in ln.lower() or len(ln) > 80:
            continue
        if role_kw.search(ln):
            headline = ln
            break

    # Location
    location = ""
    for city in (
        "Bengaluru", "Bangalore", "Hyderabad", "Pune", "Mumbai", "Delhi", "NCR",
        "Chennai", "Kolkata", "Gurugram", "Gurgaon", "Noida", "Ahmedabad", "India",
    ):
        if re.search(rf"\b{re.escape(city)}\b", raw_text, re.I):
            location = city
            break

    # Section splitting for Education & Experience
    section_headers = {
        "education": re.compile(r"^(education|academic|academics|qualifications)\b", re.I),
        "experience": re.compile(r"^(experience|work experience|employment|work history|internships?)\b", re.I),
        "other": re.compile(r"^(skills|technical skills|projects|certifications|summary|objective|achievements|awards)\b", re.I),
    }

    sections: Dict[str, List[str]] = {"education": [], "experience": []}
    current_sec: Optional[str] = None
    for ln in lines:
        clean_hdr = ln.strip(":-• ").strip()
        if len(clean_hdr) <= 35:
            if section_headers["education"].match(clean_hdr):
                current_sec = "education"
                continue
            if section_headers["experience"].match(clean_hdr):
                current_sec = "experience"
                continue
            if section_headers["other"].match(clean_hdr):
                current_sec = None
                continue
        if current_sec:
            sections[current_sec].append(ln)

    # Parse education entries
    education: List[Dict[str, Any]] = []
    edu_lines = sections["education"]
    if edu_lines:
        inst_kw = re.compile(r"\b(University|Institute|College|School|IIT|NIT|IIIT|BITS)\b", re.I)
        deg_kw = re.compile(r"\b(B\.?Tech|B\.?E|M\.?Tech|M\.?E|B\.?Sc|M\.?Sc|BCA|MCA|MBA|Ph\.?D|Bachelor|Master|Diploma)\b", re.I)
        cur_edu: Optional[Dict[str, Any]] = None
        for ln in edu_lines:
            years = re.findall(r"\b(19\d{2}|20\d{2})\b", ln)
            gpa_m = re.search(r"(?:CGPA|GPA)[:\s]*(\d+(?:\.\d+)?)", ln, re.I)
            if inst_kw.search(ln):
                if cur_edu:
                    education.append(cur_edu)
                cur_edu = {
                    "institution": re.sub(r"\b(19\d{2}|20\d{2})\b.*", "", ln).strip(" ,-|"),
                    "degree": "",
                    "field_of_study": "",
                    "start_date": f"{years[0]}-01" if len(years) >= 1 else None,
                    "end_date": f"{years[-1]}-01" if len(years) >= 2 else None,
                    "gpa": float(gpa_m.group(1)) if gpa_m else None,
                }
            elif cur_edu:
                if deg_kw.search(ln) and not cur_edu["degree"]:
                    cur_edu["degree"] = ln[:120]
                if gpa_m and cur_edu["gpa"] is None:
                    cur_edu["gpa"] = float(gpa_m.group(1))
                if years and not cur_edu["start_date"]:
                    cur_edu["start_date"] = f"{years[0]}-01"
                    if len(years) >= 2:
                        cur_edu["end_date"] = f"{years[-1]}-01"
        if cur_edu:
            education.append(cur_edu)

    # Parse experience entries
    experience: List[Dict[str, Any]] = []
    exp_lines = sections["experience"]
    if exp_lines:
        cur_exp: Optional[Dict[str, Any]] = None
        for ln in exp_lines:
            is_bullet = ln.startswith(("•", "-", "*"))
            if is_bullet and cur_exp:
                cur_exp["bullets"].append(ln.lstrip("•-* ").strip())
                continue
            years = re.findall(r"\b(19\d{2}|20\d{2})\b", ln)
            has_present = bool(re.search(r"\b(present|current|ongoing)\b", ln, re.I))
            if years or " | " in ln or " - " in ln or " at " in ln.lower():
                if cur_exp and (cur_exp["company"] or cur_exp["title"]):
                    experience.append(cur_exp)
                parts = re.split(r"\s+[|\-–—@]\s+|\s+at\s+", ln, maxsplit=2, flags=re.I)
                title = parts[0].strip() if parts else ln[:80]
                company = parts[1].strip() if len(parts) > 1 else "Company"
                company = re.sub(r"\b(19\d{2}|20\d{2}|present|current)\b.*", "", company, flags=re.I).strip(" ,-|") or "Company"
                cur_exp = {
                    "company": company[:120],
                    "title": title[:120],
                    "location": "",
                    "start_date": f"{years[0]}-01" if len(years) >= 1 else None,
                    "end_date": None if has_present else (f"{years[-1]}-01" if len(years) >= 2 else None),
                    "is_current": has_present,
                    "bullets": [],
                }
        if cur_exp and (cur_exp["company"] or cur_exp["title"]):
            experience.append(cur_exp)

    skills = list(dict.fromkeys(baseline_skills or extract_skills_from_text(raw_text)))

    return {
        "full_name": full_name,
        "phone": phone,
        "linkedin_url": linkedin_url,
        "headline": headline,
        "bio": "",
        "location": location,
        "target_role": headline,
        "yoe": None,
        "skills": skills,
        "education": education[:5],
        "experience": experience[:6],
    }


def is_likely_resume(raw_text: str, baseline_skills: List[str]) -> bool:
    """Heuristic check to reject non-resume PDFs/DOCXs (invoices, articles, random docs)."""
    words = raw_text.split()
    if len(words) < 35:
        return False

    lower = raw_text.lower()
    has_email = bool(re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", raw_text))
    has_phone = bool(re.search(r"(?:\+?\d{1,3}[\s-]?)?(?:\(?\d{3,5}\)?[\s.-]?)?\d{5}[\s.-]?\d{5}|\+?\d{1,3}[\s-]?\d{3}[\s.-]?\d{3}[\s.-]?\d{4}", raw_text))
    has_social = bool(re.search(r"(linkedin\.com/in/|github\.com/)", lower))
    has_contact = has_email or has_phone or has_social

    has_education = bool(re.search(r"\b(education|university|college|institute|b\.?tech|b\.?e|m\.?tech|bachelor|master|cgpa|gpa|degree)\b", lower))
    has_experience = bool(re.search(r"\b(experience|work history|employment|internship|projects|career summary|professional summary)\b", lower))
    has_skills = ("skills" in lower) or (len(baseline_skills or []) >= 2)
    has_dates = bool(re.search(r"\b(19\d{2}|20\d{2})\b", raw_text))

    score = sum([has_contact, has_education, has_experience, has_skills, has_dates])

    anti_resume_hits = sum(
        1
        for kw in ("invoice", "bill to", "subtotal", "amount due", "tax invoice", "receipt", "table of contents", "chapter 1", "isbn")
        if kw in lower
    )
    if anti_resume_hits >= 2 and score < 4:
        return False

    return score >= 3


async def extract_profile_from_resume_text(
    raw_text: str, baseline_skills: List[str]
) -> Dict[str, Any]:
    """Extract structured profile data using LLM if available, else deterministic fallback."""
    if not is_likely_resume(raw_text, baseline_skills):
        return {"is_resume": False}

    llm_data = await _extract_with_llm(raw_text)
    if llm_data:
        if llm_data.get("is_resume") is False:
            return {"is_resume": False}

        raw_skills = llm_data.get("skills")
        skills = raw_skills if isinstance(raw_skills, list) else []
        merged_skills: List[str] = []
        seen = set()
        for s in [*skills, *(baseline_skills or [])]:
            if isinstance(s, (dict, list)):
                continue
            val = str(s).strip()
            if val and val.lower() not in seen:
                seen.add(val.lower())
                merged_skills.append(val)
        llm_data["skills"] = merged_skills

        raw_linkedin = llm_data.get("linkedin_url")
        if isinstance(raw_linkedin, str) and raw_linkedin.strip():
            try:
                llm_data["linkedin_url"] = validate_http_url(raw_linkedin.strip()) or ""
            except ValueError:
                llm_data["linkedin_url"] = ""
        else:
            llm_data["linkedin_url"] = ""

        clean_edu = []
        raw_edu = llm_data.get("education")
        for edu in (raw_edu if isinstance(raw_edu, list) else []):
            if not isinstance(edu, dict):
                continue
            edu["start_date"] = _normalize_date_str(str(edu["start_date"]) if edu.get("start_date") is not None else None)
            edu["end_date"] = _normalize_date_str(str(edu["end_date"]) if edu.get("end_date") is not None else None)
            clean_edu.append(edu)
        llm_data["education"] = clean_edu

        clean_exp = []
        raw_exp = llm_data.get("experience")
        for exp in (raw_exp if isinstance(raw_exp, list) else []):
            if not isinstance(exp, dict):
                continue
            exp["start_date"] = _normalize_date_str(str(exp["start_date"]) if exp.get("start_date") is not None else None)
            exp["end_date"] = None if exp.get("is_current") else _normalize_date_str(str(exp["end_date"]) if exp.get("end_date") is not None else None)
            clean_exp.append(exp)
        llm_data["experience"] = clean_exp
        llm_data["is_resume"] = True
        return llm_data

    det = _extract_deterministic(raw_text, baseline_skills)
    det["is_resume"] = True
    return det
