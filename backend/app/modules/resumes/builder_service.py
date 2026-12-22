"""AI-Powered Resume Builder Service & 5-Template Vector PDF Generator."""
from datetime import datetime
import asyncio
import html
import io
import json
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Tuple
import uuid

from fastapi import HTTPException, status
import pymupdf
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.groq_client import generate_groq_completion
from app.core.logging import logger
from app.modules.auth.models import User
from app.modules.profiles.models import Profile
from app.modules.resumes.models import Resume, ResumeBuild
from app.modules.resumes.schemas import (
    AchievementEntry,
    CertificationEntry,
    EducationEntry,
    ExperienceEntry,
    GeneratedResumeContent,
    InternshipEntry,
    ProjectEntry,
    ResumeBuilderGenerateRequest,
    ResumeBuilderUpdateRequest,
    SkillGroup,
)
from app.modules.resumes.service import (
    compute_ats_structure_score,
    extract_experience_from_text,
    extract_job_title_from_text,
    extract_skills_from_text,
)

RESUME_TEMPLATES: List[Dict[str, str]] = [
    {
        "id": "executive-classic",
        "name": "Executive Classic",
        "tagline": "Harvard-style serif headings, timeless rules & clean single-column hierarchy",
        "best_for": "Software Engineering, Product, Finance & Campus Placements",
        "accent": "#1e293b",
    },
    {
        "id": "modern-slate",
        "name": "Modern Tech Slate",
        "tagline": "Indigo accent rail, structured skill matrix & balanced whitespace",
        "best_for": "Full-Stack, Frontend, AI/ML & Startup Engineering Roles",
        "accent": "#4f46e5",
    },
    {
        "id": "faang-engineering",
        "name": "FAANG Engineering",
        "tagline": "High-density 1-page engineering layout engineered for maximum ATS score",
        "best_for": "SDE, Backend, Cloud, Data & Competitive Tech Roles",
        "accent": "#0f172a",
    },
    {
        "id": "sidebar-pro",
        "name": "Two-Column Pro",
        "tagline": "Dedicated left credentials rail paired with impactful experience column",
        "best_for": "Data Science, UI/UX Engineering & Multi-Disciplinary Profiles",
        "accent": "#312e81",
    },
    {
        "id": "consulting-clean",
        "name": "Consulting Impact",
        "tagline": "Executive callout summary box with formal achievement-first layout",
        "best_for": "Business Analyst, Consulting, Management & Leadership Tracks",
        "accent": "#1d4ed8",
    },
]
VALID_TEMPLATE_IDS = {t["id"] for t in RESUME_TEMPLATES}

_STRONG_OPENERS = (
    "Architected", "Engineered", "Developed", "Implemented", "Built",
    "Designed", "Optimized", "Automated", "Led", "Delivered", "Streamlined",
    "Deployed", "Created", "Spearheaded", "Integrated", "Analyzed",
)

_LANG_WORDS = {
    "python", "java", "javascript", "typescript", "c", "c++", "c#", "go", "rust",
    "sql", "html", "css", "php", "ruby", "kotlin", "swift", "r", "bash", "scala",
}
_FRAMEWORK_WORDS = {
    "react", "next.js", "nextjs", "angular", "vue", "node.js", "nodejs", "express",
    "fastapi", "django", "flask", "spring", "spring boot", "pytorch", "tensorflow",
    "scikit-learn", "pandas", "numpy", "langchain", "tailwind", "tailwindcss",
}
_CLOUD_DB_WORDS = {
    "aws", "azure", "gcp", "docker", "kubernetes", "postgresql", "postgres", "mysql",
    "mongodb", "redis", "sqlite", "firebase", "supabase", "terraform", "linux", "ci/cd",
}


def _categorize_skills(skills: List[str]) -> List[SkillGroup]:
    cleaned: List[str] = []
    seen = set()
    for sk in skills:
        s = sk.strip()
        if s and s.lower() not in seen:
            seen.add(s.lower())
            cleaned.append(s)

    if not cleaned:
        return []

    langs, frameworks, cloud_db, tools = [], [], [], []
    for s in cleaned:
        low = s.lower()
        if low in _LANG_WORDS:
            langs.append(s)
        elif low in _FRAMEWORK_WORDS:
            frameworks.append(s)
        elif low in _CLOUD_DB_WORDS:
            cloud_db.append(s)
        else:
            tools.append(s)

    groups: List[SkillGroup] = []
    if langs:
        groups.append(SkillGroup(category="Languages", items=langs))
    if frameworks:
        groups.append(SkillGroup(category="Frameworks & Libraries", items=frameworks))
    if cloud_db:
        groups.append(SkillGroup(category="Cloud & Databases", items=cloud_db))
    if tools:
        groups.append(SkillGroup(category="Tools & Core Skills", items=tools))
    return groups


def _split_into_bullets(details: str, existing_bullets: List[str], fallback_role: str = "") -> List[str]:
    source_items = [b.strip(" •-*▪●–") for b in (existing_bullets or []) if b.strip()]
    if not source_items and details:
        raw_lines = re.split(r"[\n;]+|(?<=[.!?])\s+", details.strip())
        source_items = [ln.strip(" •-*▪●–") for ln in raw_lines if ln.strip(" •-*▪●–")]

    polished: List[str] = []
    for idx, line in enumerate(source_items[:5]):
        txt = re.sub(r"\s+", " ", line).strip()
        if not txt:
            continue
        first_word = txt.split(" ", 1)[0].rstrip(",:.")
        if first_word.capitalize() not in _STRONG_OPENERS:
            verb = _STRONG_OPENERS[idx % 4]
            lowered = txt[0].lower() + txt[1:] if len(txt) > 1 else txt.lower()
            if not re.match(r"^(?:working|worked|building|built|helping|helped|responsible)\b", lowered):
                txt = f"{verb} {lowered}"
            else:
                txt = re.sub(r"^(?:responsible\s+for|worked\s+on|helped\s+with)\s+", f"{verb} ", lowered, flags=re.I)
        txt = txt[0].upper() + txt[1:]
        if not txt.endswith((".", "!", "?")):
            txt += "."
        polished.append(txt)

    if not polished and fallback_role:
        polished.append(
            f"Contributed to end-to-end delivery and engineering quality across {fallback_role} initiatives."
        )
    return polished


def _build_deterministic_resume(payload: ResumeBuilderGenerateRequest) -> GeneratedResumeContent:
    """High-clarity structured resume writer used as fallback when Groq is unavailable."""
    target_role = payload.personal.target_role.strip() or "Software Engineer"
    skills = [s.strip() for s in payload.skills if s.strip()]
    skill_groups = _categorize_skills(skills)

    if payload.personal.summary_notes.strip():
        summary = re.sub(r"\s+", " ", payload.personal.summary_notes.strip())
        if not summary.endswith("."):
            summary += "."
    else:
        top_skills = ", ".join(skills[:5])
        role_phrase = f"Results-driven {target_role}"
        if payload.experience:
            role_phrase = f"Experienced {target_role}"
        elif payload.internships or payload.projects:
            role_phrase = f"Motivated {target_role}"
        if top_skills:
            summary = (
                f"{role_phrase} with hands-on proficiency in {top_skills}. "
                f"Proven ability to design reliable software solutions, collaborate in structured engineering workflows, "
                f"and deliver measurable technical outcomes."
            )
        else:
            summary = (
                f"{role_phrase} focused on writing maintainable code, solving complex problems, "
                f"and delivering dependable, user-centered engineering work."
            )

    experience = [
        ExperienceEntry(
            company=e.company.strip(),
            role=e.role.strip(),
            location=e.location.strip(),
            start_date=e.start_date.strip(),
            end_date=e.end_date.strip() or "Present",
            details=e.details.strip(),
            bullets=_split_into_bullets(e.details, e.bullets, e.role or target_role),
        )
        for e in payload.experience
        if e.company.strip() or e.role.strip() or e.details.strip()
    ]

    internships = [
        InternshipEntry(
            company=i.company.strip(),
            role=i.role.strip(),
            location=i.location.strip(),
            duration=i.duration.strip(),
            details=i.details.strip(),
            bullets=_split_into_bullets(i.details, i.bullets, i.role or "internship"),
        )
        for i in payload.internships
        if i.company.strip() or i.role.strip() or i.details.strip()
    ]

    projects = [
        ProjectEntry(
            name=p.name.strip(),
            tech_stack=p.tech_stack.strip(),
            link=p.link.strip(),
            duration=p.duration.strip(),
            details=p.details.strip(),
            bullets=_split_into_bullets(p.details, p.bullets, p.name or "project"),
        )
        for p in payload.projects
        if p.name.strip() or p.details.strip()
    ]

    education = [
        EducationEntry(
            institution=ed.institution.strip(),
            degree=ed.degree.strip(),
            field_of_study=ed.field_of_study.strip(),
            location=ed.location.strip(),
            start_date=ed.start_date.strip(),
            end_date=ed.end_date.strip(),
            score=ed.score.strip(),
            highlights=ed.highlights.strip(),
        )
        for ed in payload.education
        if ed.institution.strip() or ed.degree.strip()
    ]

    certifications = [
        CertificationEntry(name=c.name.strip(), issuer=c.issuer.strip(), year=c.year.strip())
        for c in payload.certifications
        if c.name.strip()
    ]

    achievements = [
        AchievementEntry(
            title=a.title.strip(),
            description=a.description.strip(),
        )
        for a in payload.achievements
        if a.title.strip() or a.description.strip()
    ]

    return GeneratedResumeContent(
        personal=payload.personal,
        summary=summary,
        skill_groups=skill_groups,
        education=education,
        experience=experience,
        internships=internships,
        projects=projects,
        certifications=certifications,
        achievements=achievements,
    )


def _extract_json_object(raw_text: str) -> Optional[Dict[str, Any]]:
    if not raw_text:
        return None
    text = raw_text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL | re.IGNORECASE)
    if fence:
        text = fence.group(1)
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        parsed = json.loads(text[start : end + 1])
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


async def generate_polished_resume_content(
    payload: ResumeBuilderGenerateRequest,
) -> Tuple[GeneratedResumeContent, str]:
    """Generate polished Claude-caliber resume JSON using Groq with deterministic fallback."""
    baseline = _build_deterministic_resume(payload)
    prompt_payload = payload.model_dump()

    system_prompt = (
        "You are an elite executive resume writer (Claude-caliber technical and career editor).\n"
        "Transform the student's form input into an ATS-friendly, crisp, polished resume JSON object.\n"
        "STRICT RULES:\n"
        "1. NEVER invent fake employers, degrees, dates, certifications, URLs, or fabricated percentages/numbers.\n"
        "2. Preserve exact names, emails, phones, companies, dates, institutions, GPA/scores, links, and certifications.\n"
        "3. Rewrite rough descriptions into strong, concise CAR/STAR bullets starting with impactful past-tense action verbs "
        "(e.g., Engineered, Architected, Implemented, Optimized, Designed, Automated). Keep 2-4 crisp bullets per role/project.\n"
        "4. Write a 2-3 sentence executive `summary` grounded ONLY in the candidate's target role, skills, and actual work.\n"
        "5. Group skills cleanly into logical `skill_groups` (`category`, `items`).\n"
        "6. Return ONLY valid JSON matching this exact schema (no markdown commentary):\n"
        "{\n"
        '  "summary": "...",\n'
        '  "skill_groups": [{"category": "Languages", "items": ["Python"]}],\n'
        '  "experience": [{"company":"","role":"","location":"","start_date":"","end_date":"","bullets":["..."]}],\n'
        '  "internships": [{"company":"","role":"","location":"","duration":"","bullets":["..."]}],\n'
        '  "projects": [{"name":"","tech_stack":"","link":"","duration":"","bullets":["..."]}],\n'
        '  "education": [{"institution":"","degree":"","field_of_study":"","location":"","start_date":"","end_date":"","score":"","highlights":""}],\n'
        '  "certifications": [{"name":"","issuer":"","year":""}],\n'
        '  "achievements": [{"title":"","description":""}]\n'
        "}"
    )

    ai_raw = await generate_groq_completion(
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": json.dumps(prompt_payload, ensure_ascii=False)},
        ],
        max_tokens=2200,
        temperature=0.35,
        timeout=22.0,
    )
    parsed = _extract_json_object(ai_raw or "")
    if not parsed:
        return baseline, "local-structured"

    try:
        merged = GeneratedResumeContent(
            personal=payload.personal,
            summary=str(parsed.get("summary") or baseline.summary).strip(),
            skill_groups=[
                SkillGroup(**g) for g in (parsed.get("skill_groups") or []) if isinstance(g, dict) and g.get("items")
            ]
            or baseline.skill_groups,
            education=[
                EducationEntry(**ed) for ed in (parsed.get("education") or []) if isinstance(ed, dict)
            ]
            or baseline.education,
            experience=[
                ExperienceEntry(**ex) for ex in (parsed.get("experience") or []) if isinstance(ex, dict)
            ]
            or baseline.experience,
            internships=[
                InternshipEntry(**it) for it in (parsed.get("internships") or []) if isinstance(it, dict)
            ]
            or baseline.internships,
            projects=[
                ProjectEntry(**pr) for pr in (parsed.get("projects") or []) if isinstance(pr, dict)
            ]
            or baseline.projects,
            certifications=[
                CertificationEntry(**ct) for ct in (parsed.get("certifications") or []) if isinstance(ct, dict)
            ]
            or baseline.certifications,
            achievements=[
                AchievementEntry(**ac) for ac in (parsed.get("achievements") or []) if isinstance(ac, dict)
            ]
            or baseline.achievements,
        )
        return merged, "groq-free"
    except Exception as exc:
        logger.warning("Failed to validate Groq resume JSON, using structured polish: %s", exc)
        return baseline, "local-structured"


def render_resume_plain_text(content: GeneratedResumeContent) -> str:
    """Serialize structured resume into clean ATS-indexable plain text for Job360 matching."""
    lines: List[str] = [content.personal.full_name.strip()]
    if content.personal.target_role.strip():
        lines.append(content.personal.target_role.strip())

    contacts = [
        c.strip()
        for c in (
            content.personal.email,
            content.personal.phone,
            content.personal.location,
            content.personal.linkedin_url,
            content.personal.github_url,
            content.personal.portfolio_url,
        )
        if c and c.strip()
    ]
    if contacts:
        lines.append(" | ".join(contacts))

    if content.summary.strip():
        lines.extend(["", "SUMMARY", content.summary.strip()])

    if content.skill_groups:
        lines.append("")
        lines.append("SKILLS")
        for g in content.skill_groups:
            if g.items:
                lines.append(f"{g.category}: {', '.join(g.items)}")

    if content.experience:
        lines.append("")
        lines.append("EXPERIENCE")
        for ex in content.experience:
            date_str = " - ".join(d for d in (ex.start_date, ex.end_date) if d.strip())
            lines.append(f"{ex.role} | {ex.company} | {date_str}".strip(" |"))
            for b in ex.bullets:
                lines.append(f"• {b}")

    if content.internships:
        lines.append("")
        lines.append("INTERNSHIPS")
        for it in content.internships:
            lines.append(f"{it.role} | {it.company} | {it.duration}".strip(" |"))
            for b in it.bullets:
                lines.append(f"• {b}")

    if content.projects:
        lines.append("")
        lines.append("PROJECTS")
        for pr in content.projects:
            header = pr.name
            if pr.tech_stack:
                header += f" ({pr.tech_stack})"
            lines.append(header)
            for b in pr.bullets:
                lines.append(f"• {b}")

    if content.education:
        lines.append("")
        lines.append("EDUCATION")
        for ed in content.education:
            deg = " - ".join(x for x in (ed.degree, ed.field_of_study) if x.strip())
            date_str = " - ".join(d for d in (ed.start_date, ed.end_date) if d.strip())
            score_str = f" | {ed.score}" if ed.score.strip() else ""
            lines.append(f"{ed.institution} | {deg} | {date_str}{score_str}".strip(" |"))
            if ed.highlights.strip():
                lines.append(ed.highlights.strip())

    if content.certifications:
        lines.append("")
        lines.append("CERTIFICATIONS")
        for ct in content.certifications:
            parts = [p for p in (ct.name, ct.issuer, ct.year) if p.strip()]
            lines.append(f"• {' — '.join(parts)}")

    if content.achievements:
        lines.append("")
        lines.append("ACHIEVEMENTS")
        for ac in content.achievements:
            text = f"{ac.title}: {ac.description}".strip(": ") if ac.title and ac.description else (ac.title or ac.description)
            lines.append(f"• {text}")

    return "\n".join(lines).strip()


def _esc(val: str) -> str:
    return html.escape((val or "").strip())


def _render_bullets_html(bullets: List[str], bullet_color: str = "#334155") -> str:
    if not bullets:
        return ""
    rows = "".join(
        f'<li style="margin:0 0 2.5pt 0;color:{bullet_color};line-height:1.36;">{_esc(b)}</li>'
        for b in bullets
        if b.strip()
    )
    return f'<ul style="margin:2pt 0 5pt 14pt;padding:0;">{rows}</ul>' if rows else ""


def _render_split_row(left_html: str, right_html: str, margin_bottom: str = "1.5pt") -> str:
    return (
        f'<table style="width:100%;border-collapse:collapse;margin-bottom:{margin_bottom};">'
        f'<tr><td style="padding:0;vertical-align:top;text-align:left;">{left_html}</td>'
        f'<td style="padding:0;vertical-align:top;text-align:right;white-space:nowrap;">{right_html}</td></tr></table>'
    )


def _build_template_html(content: GeneratedResumeContent, template_id: str) -> str:
    """Render structured resume content into high-craft A4 HTML tailored to the selected template."""
    tid = template_id if template_id in VALID_TEMPLATE_IDS else "executive-classic"
    p = content.personal
    contact_parts = [
        _esc(c)
        for c in (p.email, p.phone, p.location, p.linkedin_url, p.github_url, p.portfolio_url)
        if c and c.strip()
    ]
    contact_line = " &nbsp;&bull;&nbsp; ".join(contact_parts)

    is_classic = tid == "executive-classic"
    is_modern = tid == "modern-slate"
    is_faang = tid == "faang-engineering"
    is_sidebar = tid == "sidebar-pro"
    is_consulting = tid == "consulting-clean"

    font_family = (
        "'Georgia', 'Times New Roman', serif"
        if is_classic
        else "'Helvetica', 'Arial', sans-serif"
    )
    accent = (
        "#4f46e5" if is_modern
        else "#312e81" if is_sidebar
        else "#1d4ed8" if is_consulting
        else "#0f172a"
    )
    base_size = "9pt" if is_faang else "9.4pt"

    def section_heading(title: str) -> str:
        if is_classic:
            return (
                f'<div style="margin:9pt 0 4pt 0;padding-bottom:2pt;'
                f'border-bottom:1.4pt double #1e293b;font-size:10pt;font-weight:bold;'
                f'letter-spacing:0.8pt;text-transform:uppercase;color:#0f172a;">{_esc(title)}</div>'
            )
        if is_modern:
            return (
                f'<div style="margin:9pt 0 4pt 0;padding-bottom:2pt;'
                f'border-bottom:1pt solid #c7d2fe;font-size:9.5pt;font-weight:bold;'
                f'letter-spacing:0.9pt;text-transform:uppercase;color:{accent};">{_esc(title)}</div>'
            )
        if is_faang:
            return (
                f'<div style="margin:7pt 0 3pt 0;padding-bottom:1.5pt;'
                f'border-bottom:1pt solid #0f172a;font-size:9.5pt;font-weight:bold;'
                f'letter-spacing:0.7pt;text-transform:uppercase;color:#0f172a;">{_esc(title)}</div>'
            )
        if is_consulting:
            return (
                f'<div style="margin:9pt 0 4pt 0;padding-left:6pt;'
                f'border-left:2.5pt solid {accent};border-bottom:0.6pt solid #e2e8f0;'
                f'padding-bottom:2pt;font-size:9.5pt;font-weight:bold;'
                f'letter-spacing:0.6pt;text-transform:uppercase;color:#0f172a;">{_esc(title)}</div>'
            )
        return (
            f'<div style="margin:8pt 0 3.5pt 0;padding-bottom:2pt;'
            f'border-bottom:1pt solid #cbd5e1;font-size:9.3pt;font-weight:bold;'
            f'letter-spacing:0.7pt;text-transform:uppercase;color:{accent};">{_esc(title)}</div>'
        )

    def render_exp_block() -> str:
        if not content.experience:
            return ""
        chunks = [section_heading("Work Experience")]
        for ex in content.experience:
            dates = _esc(" - ".join(d for d in (ex.start_date, ex.end_date) if d.strip()))
            loc = f' &bull; <span style="color:#64748b;font-weight:normal;">{_esc(ex.location)}</span>' if ex.location.strip() else ""
            left = (
                f'<span style="font-weight:bold;color:#0f172a;">{_esc(ex.role)}</span>'
                f' &mdash; <span style="color:#334155;font-weight:bold;">{_esc(ex.company)}</span>{loc}'
            )
            right = f'<span style="font-size:8.6pt;color:#475569;font-weight:bold;">{dates}</span>'
            chunks.append(_render_split_row(left, right))
            chunks.append(_render_bullets_html(ex.bullets))
        return "".join(chunks)

    def render_internships_block() -> str:
        if not content.internships:
            return ""
        chunks = [section_heading("Internships")]
        for it in content.internships:
            loc = f' &bull; <span style="color:#64748b;font-weight:normal;">{_esc(it.location)}</span>' if it.location.strip() else ""
            left = (
                f'<span style="font-weight:bold;color:#0f172a;">{_esc(it.role)}</span>'
                f' &mdash; <span style="color:#334155;font-weight:bold;">{_esc(it.company)}</span>{loc}'
            )
            right = f'<span style="font-size:8.6pt;color:#475569;font-weight:bold;">{_esc(it.duration)}</span>'
            chunks.append(_render_split_row(left, right))
            chunks.append(_render_bullets_html(it.bullets))
        return "".join(chunks)

    def render_projects_block() -> str:
        if not content.projects:
            return ""
        chunks = [section_heading("Technical Projects")]
        for pr in content.projects:
            stack = f' <span style="color:#475569;font-weight:normal;font-size:8.6pt;">| {_esc(pr.tech_stack)}</span>' if pr.tech_stack.strip() else ""
            link = f'<span style="font-size:8.3pt;color:{accent};">{_esc(pr.link)}</span>' if pr.link.strip() else f'<span style="font-size:8.5pt;color:#475569;">{_esc(pr.duration)}</span>'
            left = f'<span style="font-weight:bold;color:#0f172a;">{_esc(pr.name)}</span>{stack}'
            chunks.append(_render_split_row(left, link))
            chunks.append(_render_bullets_html(pr.bullets))
        return "".join(chunks)

    def render_education_block(compact: bool = False) -> str:
        if not content.education:
            return ""
        chunks = [section_heading("Education")]
        for ed in content.education:
            deg_line = " in ".join(x for x in (ed.degree, ed.field_of_study) if x.strip())
            dates = " - ".join(d for d in (ed.start_date, ed.end_date) if d.strip())
            score = f' &bull; <strong>{_esc(ed.score)}</strong>' if ed.score.strip() else ""
            if compact:
                chunks.append(
                    f'<div style="margin-bottom:5pt;">'
                    f'<div style="font-weight:bold;color:#0f172a;">{_esc(ed.institution)}</div>'
                    f'<div style="color:#334155;font-size:8.5pt;">{_esc(deg_line)}{score}</div>'
                    f'<div style="color:#64748b;font-size:8.2pt;">{_esc(dates)}</div>'
                    f'</div>'
                )
            else:
                left = (
                    f'<div style="font-weight:bold;color:#0f172a;">{_esc(ed.institution)}</div>'
                    f'<div style="color:#334155;font-size:8.8pt;">{_esc(deg_line)}{score}</div>'
                )
                right = f'<span style="font-size:8.6pt;color:#475569;font-weight:bold;">{_esc(dates)}</span>'
                chunks.append(_render_split_row(left, right, margin_bottom="3pt"))
            if ed.highlights.strip():
                chunks.append(
                    f'<div style="font-size:8.6pt;color:#475569;margin-bottom:4pt;">{_esc(ed.highlights)}</div>'
                )
        return "".join(chunks)

    def render_skills_block(stacked: bool = False) -> str:
        if not content.skill_groups:
            return ""
        chunks = [section_heading("Technical Skills")]
        for g in content.skill_groups:
            if not g.items:
                continue
            items_txt = _esc(", ".join(g.items))
            if stacked:
                chunks.append(
                    f'<div style="margin-bottom:4.5pt;">'
                    f'<div style="font-weight:bold;color:#0f172a;font-size:8.6pt;">{_esc(g.category)}</div>'
                    f'<div style="color:#334155;font-size:8.4pt;line-height:1.35;">{items_txt}</div>'
                    f'</div>'
                )
            else:
                chunks.append(
                    f'<div style="margin-bottom:2.2pt;line-height:1.35;">'
                    f'<strong style="color:#0f172a;">{_esc(g.category)}:</strong> '
                    f'<span style="color:#334155;">{items_txt}</span></div>'
                )
        return "".join(chunks)

    def render_certs_and_achievements(compact: bool = False) -> str:
        out = []
        if content.certifications:
            out.append(section_heading("Certifications"))
            items = "".join(
                f'<li style="margin-bottom:2pt;color:#334155;">'
                f'<strong>{_esc(c.name)}</strong>'
                f'{f" &mdash; {_esc(c.issuer)}" if c.issuer.strip() else ""}'
                f'{f" ({_esc(c.year)})" if c.year.strip() else ""}'
                f'</li>'
                for c in content.certifications
            )
            out.append(f'<ul style="margin:2pt 0 5pt 13pt;padding:0;">{items}</ul>')

        if content.achievements:
            out.append(section_heading("Achievements & Honors"))
            items = "".join(
                f'<li style="margin-bottom:2pt;color:#334155;">'
                f'{f"<strong>{_esc(a.title)}:</strong> " if a.title.strip() and a.description.strip() else f"<strong>{_esc(a.title)}</strong>"}'
                f'{_esc(a.description)}'
                f'</li>'
                for a in content.achievements
            )
            out.append(f'<ul style="margin:2pt 0 4pt 13pt;padding:0;">{items}</ul>')
        return "".join(out)

    # Sidebar Two-Column Layout
    if is_sidebar:
        contact_stack = "".join(
            f'<div style="font-size:8.2pt;color:#334155;margin-bottom:2.5pt;word-break:break-word;">{_esc(c)}</div>'
            for c in (p.email, p.phone, p.location, p.linkedin_url, p.github_url, p.portfolio_url)
            if c and c.strip()
        )
        summary_html = (
            f'{section_heading("Profile Summary")}'
            f'<p style="margin:0 0 6pt 0;color:#334155;line-height:1.38;">{_esc(content.summary)}</p>'
            if content.summary.strip()
            else ""
        )
        body = f"""
        <div style="border-bottom:2pt solid {accent};padding-bottom:8pt;margin-bottom:10pt;">
          <div style="font-size:19pt;font-weight:bold;color:#0f172a;letter-spacing:-0.3pt;">{_esc(p.full_name)}</div>
          {f'<div style="font-size:10.5pt;font-weight:bold;color:{accent};margin-top:2pt;">{_esc(p.target_role)}</div>' if p.target_role.strip() else ''}
        </div>
        <table style="width:100%;border-collapse:collapse;">
          <tr>
            <td style="width:31%;vertical-align:top;padding:8pt 10pt 8pt 8pt;background-color:#f8fafc;border-right:1pt solid #e2e8f0;">
              {section_heading("Contact")}
              {contact_stack}
              {render_skills_block(stacked=True)}
              {render_education_block(compact=True)}
              {render_certs_and_achievements(compact=True)}
            </td>
            <td style="width:69%;vertical-align:top;padding:2pt 0 0 12pt;">
              {summary_html}
              {render_exp_block()}
              {render_internships_block()}
              {render_projects_block()}
            </td>
          </tr>
        </table>
        """
    else:
        # Single-column elite headers
        if is_classic:
            header_html = f"""
            <div style="text-align:center;padding-bottom:7pt;border-bottom:1.5pt solid #0f172a;margin-bottom:6pt;">
              <div style="font-size:19pt;font-weight:bold;color:#0f172a;letter-spacing:0.6pt;">{_esc(p.full_name.upper())}</div>
              {f'<div style="font-size:10pt;color:#334155;margin-top:2pt;font-weight:bold;">{_esc(p.target_role)}</div>' if p.target_role.strip() else ''}
              <div style="font-size:8.4pt;color:#475569;margin-top:3pt;">{contact_line}</div>
            </div>
            """
        elif is_modern:
            header_html = f"""
            <div style="border-left:3.5pt solid {accent};padding-left:10pt;margin-bottom:8pt;">
              <div style="font-size:18.5pt;font-weight:bold;color:#0f172a;">{_esc(p.full_name)}</div>
              {f'<div style="font-size:10.2pt;font-weight:bold;color:{accent};margin-top:1.5pt;">{_esc(p.target_role)}</div>' if p.target_role.strip() else ''}
              <div style="font-size:8.4pt;color:#475569;margin-top:3pt;">{contact_line}</div>
            </div>
            """
        elif is_consulting:
            header_html = f"""
            <div style="border-top:3pt solid {accent};padding-top:7pt;margin-bottom:7pt;">
              <div style="font-size:18.5pt;font-weight:bold;color:#0f172a;">{_esc(p.full_name)}</div>
              {f'<div style="font-size:10pt;font-weight:bold;color:{accent};margin-top:1.5pt;">{_esc(p.target_role)}</div>' if p.target_role.strip() else ''}
              <div style="font-size:8.4pt;color:#475569;margin-top:3pt;">{contact_line}</div>
            </div>
            """
        else:  # faang-engineering
            header_html = f"""
            <div style="text-align:center;margin-bottom:5pt;">
              <div style="font-size:18pt;font-weight:bold;color:#0f172a;">{_esc(p.full_name)}</div>
              {f'<div style="font-size:9.5pt;color:#334155;font-weight:bold;margin-top:1pt;">{_esc(p.target_role)}</div>' if p.target_role.strip() else ''}
              <div style="font-size:8.2pt;color:#334155;margin-top:2pt;">{contact_line}</div>
            </div>
            """

        summary_block = ""
        if content.summary.strip():
            if is_consulting:
                summary_block = (
                    f'{section_heading("Executive Summary")}'
                    f'<div style="background-color:#f8fafc;border:0.8pt solid #dbeafe;padding:6pt 8pt;'
                    f'margin-bottom:5pt;color:#1e293b;line-height:1.4;">{_esc(content.summary)}</div>'
                )
            else:
                summary_block = (
                    f'{section_heading("Summary")}'
                    f'<p style="margin:0 0 5pt 0;color:#334155;line-height:1.38;">{_esc(content.summary)}</p>'
                )

        body = (
            header_html
            + summary_block
            + render_education_block(compact=False)
            + render_skills_block(stacked=False)
            + render_exp_block()
            + render_internships_block()
            + render_projects_block()
            + render_certs_and_achievements(compact=False)
        )

    return f"""
    <html>
      <body style="font-family:{font_family};font-size:{base_size};color:#1e293b;margin:0;padding:0;line-height:1.35;">
        {body}
      </body>
    </html>
    """


def render_template_pdf(content: GeneratedResumeContent, template_id: str) -> bytes:
    """Render a print-ready A4 PDF document via PyMuPDF Story (page-capped)."""
    full_html = _build_template_html(content, template_id)
    story = pymupdf.Story(html=full_html)
    mediabox = pymupdf.paper_rect("a4")
    margin = 30 if template_id == "faang-engineering" else 36
    where = mediabox + (margin, margin, -margin, -margin)

    buf = io.BytesIO()
    doc_writer = pymupdf.DocumentWriter(buf)
    try:
        more = True
        page_count = 0
        while more and page_count < 20:
            dev = doc_writer.begin_page(mediabox)
            more, _ = story.place(where)
            story.draw(dev, None)
            doc_writer.end_page()
            page_count += 1
    finally:
        doc_writer.close()
    return buf.getvalue()


class ResumeBuilderService:
    """Service layer handling AI resume generation, editing, DB persistence, and PDF export."""

    @staticmethod
    def list_templates() -> List[Dict[str, str]]:
        return RESUME_TEMPLATES

    @staticmethod
    async def _sync_to_primary_resume(
        db: AsyncSession,
        user: User,
        title: str,
        template_id: str,
        generated: GeneratedResumeContent,
        existing_resume_id: Optional[uuid.UUID] = None,
    ) -> Resume:
        prof_res = await db.execute(select(Profile).where(Profile.user_id == user.user_id))
        profile = prof_res.scalar_one_or_none()
        target_role = generated.personal.target_role.strip()
        if not profile:
            profile = Profile(
                user_id=user.user_id,
                full_name=generated.personal.full_name.strip(),
                phone=generated.personal.phone.strip() or None,
                linkedin_url=generated.personal.linkedin_url.strip() or None,
                headline=target_role or "Candidate",
                location=generated.personal.location.strip() or None,
            )
            db.add(profile)
            await db.flush()

        else:
            profile.updated_at = datetime.utcnow()

        raw_text = render_resume_plain_text(generated)
        all_skills: List[str] = []
        seen_sk = set()
        for g in generated.skill_groups:
            for item in g.items:
                if item.strip() and item.strip().lower() not in seen_sk:
                    seen_sk.add(item.strip().lower())
                    all_skills.append(item.strip())
        for sk in extract_skills_from_text(raw_text):
            if sk.lower() not in seen_sk:
                seen_sk.add(sk.lower())
                all_skills.append(sk)

        all_bullets: List[str] = []
        for ex in generated.experience:
            all_bullets.extend(ex.bullets)
        for it in generated.internships:
            all_bullets.extend(it.bullets)
        for pr in generated.projects:
            all_bullets.extend(pr.bullets)

        ats = compute_ats_structure_score(raw_text, skills=all_skills, bullets=all_bullets[:20])
        exp_info = extract_experience_from_text(raw_text)
        job_title = target_role or extract_job_title_from_text(raw_text, title)

        pdf_bytes = await asyncio.to_thread(render_template_pdf, generated, template_id)
        upload_dir = Path("uploads") / str(user.user_id)
        upload_dir.mkdir(parents=True, exist_ok=True)
        safe_title = re.sub(r"[^A-Za-z0-9._-]+", "_", title).strip("_") or "AI_Resume"
        file_path = upload_dir / f"{uuid.uuid4().hex}_{safe_title}.pdf"
        await asyncio.to_thread(file_path.write_bytes, pdf_bytes)

        parsed_json = {
            "skills": all_skills,
            "bullets": all_bullets[:20],
            "ats": ats,
            "job_title": job_title,
            "experience_years": exp_info["yoe"],
            "experience_level": exp_info["level"],
            "experience_label": exp_info["label"],
            "preview_lines": [ln for ln in raw_text.splitlines() if ln.strip()][:25],
            "template_id": template_id,
        }

        await db.execute(
            update(Resume).where(Resume.profile_id == profile.profile_id).values(is_primary=False)
        )

        resume: Optional[Resume] = None
        if existing_resume_id:
            r_res = await db.execute(
                select(Resume).where(
                    Resume.resume_id == existing_resume_id,
                    Resume.profile_id == profile.profile_id,
                )
            )
            resume = r_res.scalar_one_or_none()

        if resume:
            resume.title = title
            resume.file_url = str(file_path)
            resume.raw_text = raw_text
            resume.parsed_json = parsed_json
            resume.is_primary = True
        else:
            resume = Resume(
                profile_id=profile.profile_id,
                title=title,
                file_url=str(file_path),
                raw_text=raw_text,
                parsed_json=parsed_json,
                is_primary=True,
            )
            db.add(resume)
            await db.flush()

        return resume

    @staticmethod
    def _serialize_build(build: ResumeBuild, ats_score: Optional[float] = None) -> Dict[str, Any]:
        return {
            "build_id": str(build.build_id),
            "resume_id": str(build.resume_id) if build.resume_id else None,
            "template_id": build.template_id,
            "title": build.title,
            "provider": build.provider,
            "input_data": build.input_data,
            "generated_data": build.generated_data,
            "ats_score": ats_score,
            "created_at": build.created_at.isoformat() if build.created_at else None,
            "updated_at": build.updated_at.isoformat() if build.updated_at else None,
        }

    @staticmethod
    async def generate_and_save(
        db: AsyncSession,
        user: User,
        payload: ResumeBuilderGenerateRequest,
    ) -> Dict[str, Any]:
        template_id = payload.template_id if payload.template_id in VALID_TEMPLATE_IDS else "executive-classic"
        generated, provider = await generate_polished_resume_content(payload)
        role_label = payload.personal.target_role.strip() or "Resume"
        title = f"{payload.personal.full_name.strip()} - {role_label}"[:240]

        synced_resume = await ResumeBuilderService._sync_to_primary_resume(
            db, user, title, template_id, generated
        )
        build = ResumeBuild(
            user_id=user.user_id,
            resume_id=synced_resume.resume_id,
            template_id=template_id,
            title=title,
            input_data=payload.model_dump(),
            generated_data=generated.model_dump(),
            provider=provider,
        )
        db.add(build)
        await db.commit()
        await db.refresh(build)

        ats_score = (synced_resume.parsed_json or {}).get("ats", {}).get("ats_score")
        return ResumeBuilderService._serialize_build(build, ats_score=ats_score)

    @staticmethod
    async def get_build(db: AsyncSession, user: User, build_id: str) -> Dict[str, Any]:
        try:
            bid = uuid.UUID(str(build_id))
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid build_id.") from exc

        res = await db.execute(
            select(ResumeBuild).where(ResumeBuild.build_id == bid, ResumeBuild.user_id == user.user_id)
        )
        build = res.scalar_one_or_none()
        if not build:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume build not found.")

        ats_score = None
        if build.resume_id:
            r_res = await db.execute(select(Resume).where(Resume.resume_id == build.resume_id))
            r_row = r_res.scalar_one_or_none()
            if r_row and r_row.parsed_json:
                ats_score = r_row.parsed_json.get("ats", {}).get("ats_score")
        return ResumeBuilderService._serialize_build(build, ats_score=ats_score)

    @staticmethod
    async def update_build(
        db: AsyncSession,
        user: User,
        build_id: str,
        payload: ResumeBuilderUpdateRequest,
    ) -> Dict[str, Any]:
        try:
            bid = uuid.UUID(str(build_id))
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid build_id.") from exc

        res = await db.execute(
            select(ResumeBuild).where(ResumeBuild.build_id == bid, ResumeBuild.user_id == user.user_id)
        )
        build = res.scalar_one_or_none()
        if not build:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume build not found.")

        template_id = (
            payload.template_id
            if payload.template_id and payload.template_id in VALID_TEMPLATE_IDS
            else build.template_id
        )
        title = (payload.title or build.title).strip()[:240] or build.title

        synced_resume = await ResumeBuilderService._sync_to_primary_resume(
            db,
            user,
            title,
            template_id,
            payload.generated_data,
            existing_resume_id=build.resume_id,
        )

        build.template_id = template_id
        build.title = title
        build.resume_id = synced_resume.resume_id
        build.generated_data = payload.generated_data.model_dump()
        build.updated_at = datetime.utcnow()
        await db.commit()
        await db.refresh(build)

        ats_score = (synced_resume.parsed_json or {}).get("ats", {}).get("ats_score")
        return ResumeBuilderService._serialize_build(build, ats_score=ats_score)

    @staticmethod
    async def export_pdf(
        db: AsyncSession,
        user: User,
        build_id: str,
        template_override: Optional[str] = None,
    ) -> Tuple[bytes, str]:
        try:
            bid = uuid.UUID(str(build_id))
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid build_id.") from exc

        res = await db.execute(
            select(ResumeBuild).where(ResumeBuild.build_id == bid, ResumeBuild.user_id == user.user_id)
        )
        build = res.scalar_one_or_none()
        if not build:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume build not found.")

        active_template = (
            template_override
            if template_override and template_override in VALID_TEMPLATE_IDS
            else build.template_id
        )
        content = GeneratedResumeContent(**(build.generated_data or {}))
        pdf_bytes = render_template_pdf(content, active_template)
        safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", build.title).strip("_") or "Job360_Resume"
        return pdf_bytes, f"{safe_name}.pdf"
