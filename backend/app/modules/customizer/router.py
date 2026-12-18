"""Two-Panel Resume Customizer Router (Developer Squad 2)"""
import hashlib
import html
import io
import json
import math
import os
import re
import textwrap
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import httpx
import pymupdf
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, field_validator
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.groq_client import _is_usable_api_key
from app.common.responses import standard_success_response
from app.common.validators import validate_http_url
from app.core.config import settings
from app.core.database import get_db_session
from app.core.security import get_current_user
from app.modules.auth.models import User
from app.modules.coaching.fallback_qa import (
    GREETING_OR_COURTESY_RE,
    is_unclear_short_input,
)
from app.modules.customizer.models import CustomizedResume
from app.modules.jobs.aggregators import extract_required_yoe, strip_html
from app.modules.jobs.models import Company, Job
from app.modules.matching.service import (
    MatchingService,
    build_candidate_match_context,
    compute_job_scores,
)
from app.modules.profiles.models import Education, Experience, Profile, Project
from app.modules.resumes.models import Resume
from app.modules.resumes.service import (
    SKILL_ALIASES,
    compute_ats_structure_score,
    extract_job_title_from_text,
    extract_skills_from_text,
    skill_in_text,
)

router = APIRouter()

ACTION_VERBS = [
    "Engineered",
    "Architected",
    "Spearheaded",
    "Optimized",
    "Implemented",
    "Designed",
    "Automated",
    "Accelerated",
]

WEAK_OPENERS = (
    "worked on ",
    "helped with ",
    "assisted in ",
    "responsible for ",
    "did ",
    "made ",
    "built ",
    "created ",
    "developed ",
)


class CustomizeRequest(BaseModel):
    job_id: Optional[str] = None
    resume_id: Optional[str] = None
    confirmed_skills: List[str] = []
    sections: List[str] = ["summary", "skills", "experience", "projects"]
    experience_mode: str = "quick"
    skill_placement: str = "inline"


class TweakRequest(BaseModel):
    prompt: str
    summary: str = ""
    original_summary: str = ""
    skills: List[str] = []
    bullets: List[str] = []
    job_title: Optional[str] = None
    job_skills: List[str] = []
    raw_text: str = ""
    original_raw_text: str = ""
    layout_rows: List[Dict[str, Any]] = []
    headline: Optional[str] = None
    added_skills: List[str] = []


class RescoreRequest(BaseModel):
    skills: List[str] = []
    bullets: List[str] = []
    raw_text: str = ""
    summary: str = ""
    job_title: Optional[str] = None


class DownloadCustomizedRequest(BaseModel):
    candidate_name: Optional[str] = None
    candidate_email: Optional[str] = None
    headline: Optional[str] = None
    location: Optional[str] = None
    summary: Optional[str] = None
    skills: List[str] = []
    bullets: List[str] = []
    projects: List[Dict[str, Any]] = []
    education: List[str] = []
    raw_text: Optional[str] = None
    layout_rows: List[Dict[str, Any]] = []
    added_skills: List[str] = []
    filename: Optional[str] = None


class CustomJobCreateRequest(BaseModel):
    title: str
    company_name: str
    location: str = "Remote / Flexible"
    is_remote: bool = False
    min_yoe: int = 0
    description: str = ""
    required_skills: List[str] = []
    source_url: Optional[str] = None
    resume_id: Optional[str] = None

    @field_validator("source_url")
    @classmethod
    def check_source_url(cls, v: Optional[str]) -> Optional[str]:
        return validate_http_url(v)


SECTION_HEADINGS = {
    "summary", "professional summary", "profile", "objective", "about",
    "summary of qualifications", "career objective", "executive summary",
    "skills", "core skills", "technical skills", "competencies", "core competencies",
    "key skills", "tools", "tools & technologies", "skills & tools",
    "technical skills & tools", "technologies", "tech stack", "additional relevant skills",
    "experience", "work experience", "employment", "work history", "employment history",
    "career history", "internships", "internship experience", "relevant training", "training",
    "projects", "key projects", "academic projects", "personal projects",
    "relevant projects", "relevant information technology projects",
    "education", "academic background", "qualifications",
    "certifications", "certificates", "achievements", "awards", "publications",
}

SKILLS_HEADINGS = {
    "skills", "core skills", "technical skills", "competencies", "core competencies",
    "key skills", "tools", "tools & technologies", "skills & tools",
    "technical skills & tools", "technologies", "tech stack", "additional relevant skills",
}


def _normalize_glyphs(text: str) -> str:
    """Replace Private Use Area Wingdings/Symbol bullet characters with crisp clean bullets."""
    if not text:
        return text
    out = re.sub(r"[\uf020-\uf0ff]", "▪", text)
    return out


def _detect_dominant_font_family(layout_rows: List[Dict[str, Any]]) -> str:
    """Detect whether the source PDF uses serif, mono, or sans typography."""
    counts = {"serif": 0, "mono": 0, "sans": 0}
    for row in layout_rows:
        for sp in row.get("spans", []):
            fam = sp.get("font_family")
            if fam in counts:
                counts[fam] += len(sp.get("text", ""))
    if counts["serif"] > counts["sans"] and counts["serif"] >= counts["mono"]:
        return "serif"
    if counts["mono"] > counts["sans"] and counts["mono"] > counts["serif"]:
        return "mono"
    return "sans"


def _classify_skill_bucket(skill: str) -> str:
    sk = skill.strip().lower()
    if sk in {
        "python", "java", "javascript", "typescript", "c++", "c#", "go", "rust",
        "kotlin", "swift", "r", "sql", "html", "css", "oop", "data structures", "algorithms",
    }:
        return "programming"
    if sk in {
        "pytorch", "tensorflow", "keras", "scikit-learn", "numpy", "pandas",
        "matplotlib", "seaborn", "opencv", "computer vision", "deep learning",
        "machine learning", "feature engineering", "nlp", "llm", "rag",
        "langchain", "openai", "transformers", "hugging face", "prompt engineering",
    }:
        return "ai_ml"
    if sk in {
        "react", "next.js", "redux", "node.js", "express", "fastapi", "django",
        "flask", "spring boot", "graphql", "rest api", "grpc", "websockets",
        "microservices", "system design", "tailwind css", "streamlit",
    }:
        return "frameworks"
    return "cloud_tools"


def _label_matches_bucket(label_text: str, bucket: str) -> bool:
    low = label_text.lower()
    if bucket == "programming":
        return any(k in low for k in ("program", "language", "coding", "core"))
    if bucket == "ai_ml":
        return any(k in low for k in ("ai", "ml", "machine learning", "deep learning", "data"))
    if bucket == "frameworks":
        return any(k in low for k in ("framework", "backend", "frontend", "web", "librar", "api", "architecture"))
    return any(k in low for k in ("tool", "cloud", "devops", "testing", "platform", "version", "database", "infra"))


def _resolve_resume_path(file_url: Optional[str]) -> Optional[Path]:
    if not file_url:
        return None
    raw_p = Path(file_url)
    candidates = [
        raw_p,
        Path(__file__).resolve().parents[3] / raw_p,
        Path(__file__).resolve().parents[4] / raw_p,
    ]
    for cand in candidates:
        if cand.exists() and cand.is_file():
            return cand
    return None


def _extract_pdf_visual_layout(pdf_path: Path) -> Tuple[str, List[Dict[str, Any]]]:
    """Extract PDF text in exact visual reading order along with alignment and span formatting."""
    doc = pymupdf.open(str(pdf_path))
    sorted_pages: List[str] = []
    layout_rows: List[Dict[str, Any]] = []
    try:
        for page_idx, page in enumerate(doc):
            sorted_pages.append(_normalize_glyphs(page.get_text("text", sort=True)))
            page_w = float(page.rect.width or 595.0)
            d = page.get_text("dict")

            # Collect horizontal rule y-positions (lines or thin filled rectangles)
            rule_ys: List[float] = []
            for drw in page.get_drawings():
                rect = drw.get("rect")
                if rect and rect.width > 120 and rect.height <= 4.0:
                    rule_ys.append(float(rect.y0))

            raw_lines: List[Dict[str, Any]] = []
            for block in d.get("blocks", []):
                if block.get("type") != 0:
                    continue
                for line in block.get("lines", []):
                    spans = [s for s in line.get("spans", []) if s.get("text", "").strip()]
                    if not spans:
                        continue
                    bbox = line["bbox"]
                    raw_lines.append(
                        {
                            "x0": float(bbox[0]),
                            "y0": float(bbox[1]),
                            "x1": float(bbox[2]),
                            "y1": float(bbox[3]),
                            "spans": [
                                {
                                    "text": _normalize_glyphs(s["text"]),
                                    "bold": bool(s.get("flags", 0) & 16) or ("bold" in (s.get("font") or "").lower()),
                                    "italic": bool(s.get("flags", 0) & 2)
                                    or ("italic" in (s.get("font") or "").lower())
                                    or ("oblique" in (s.get("font") or "").lower()),
                                    "size": round(float(s.get("size", 9.5)), 1),
                                    "color": f"#{int(s.get('color', 0)):06x}",
                                    "font_family": (
                                        "serif"
                                        if any(k in (s.get("font") or "").lower() for k in ("times", "georgia", "garamond", "cambria", "palatino", "serif"))
                                        else "mono"
                                        if any(k in (s.get("font") or "").lower() for k in ("courier", "consolas", "mono"))
                                        else "sans"
                                    ),
                                }
                                for s in spans
                            ],
                        }
                    )

            raw_lines.sort(key=lambda r: (round(r["y0"], 1), r["x0"]))
            if not raw_lines:
                continue

            # Group lines at nearly identical Y coordinates into visual rows
            grouped: List[List[Dict[str, Any]]] = []
            for item in raw_lines:
                if grouped and abs(item["y0"] - grouped[-1][0]["y0"]) <= 3.5:
                    grouped[-1].append(item)
                else:
                    grouped.append([item])

            # Determine base left margin from non-centered body lines
            body_x0s = [
                g[0]["x0"]
                for g in grouped
                if not (abs(((g[0]["x0"] + g[-1]["x1"]) / 2.0) - page_w / 2.0) <= 24 and g[0]["x0"] > 65)
            ]
            base_left = min(body_x0s) if body_x0s else 40.0

            prev_y1: Optional[float] = None
            for row_items in grouped:
                row_items.sort(key=lambda r: r["x0"])
                x0 = row_items[0]["x0"]
                x1 = row_items[-1]["x1"]
                y0 = min(r["y0"] for r in row_items)
                y1 = max(r["y1"] for r in row_items)

                # Detect split row (left content + right-aligned date/location)
                is_split = len(row_items) >= 2 and (row_items[-1]["x0"] - row_items[0]["x1"]) > 50
                if is_split:
                    left_spans = [sp for item in row_items[:-1] for sp in item["spans"]]
                    right_spans = row_items[-1]["spans"]
                    align = "split"
                else:
                    left_spans = [sp for item in row_items for sp in item["spans"]]
                    right_spans = []
                    is_centered = abs(((x0 + x1) / 2.0) - page_w / 2.0) <= 24 and x0 > 65
                    align = "center" if is_centered else "left"

                full_row_text = "".join(sp["text"] for sp in left_spans).strip()
                norm_heading = full_row_text.rstrip(":").lower()
                has_rule = any(0 <= (ry - y1) <= 10.0 for ry in rule_ys)
                is_heading = (
                    align != "center"
                    and (
                        norm_heading in SECTION_HEADINGS
                        or has_rule
                        or (full_row_text.isupper() and len(full_row_text) <= 45 and any(c.isalpha() for c in full_row_text))
                    )
                )
                gap_top = round(max(0.0, y0 - prev_y1), 1) if prev_y1 is not None else 0.0
                prev_y1 = y1

                layout_rows.append(
                    {
                        "page": page_idx,
                        "align": align,
                        "is_heading": is_heading,
                        "has_rule": has_rule or is_heading,
                        "indent": round(max(0.0, x0 - base_left), 1) if align != "center" else 0.0,
                        "gap_top": min(14.0, gap_top),
                        "spans": left_spans,
                        "right_spans": right_spans,
                    }
                )
    finally:
        doc.close()

    return "\n".join(sorted_pages).strip(), layout_rows


def _insert_skills_into_layout(
    layout_rows: List[Dict[str, Any]],
    added_skills: List[str],
    placement: str = "inline",
) -> List[Dict[str, Any]]:
    """Insert missing confirmed skills accurately by token-boundary check and category matching."""
    if not layout_rows or not added_skills:
        return layout_rows

    full_text = " ".join(
        sp["text"] for row in layout_rows for sp in row.get("spans", [])
    )
    to_add: List[str] = []
    seen_low: set[str] = set()
    for s in added_skills:
        clean = s.strip()
        if clean and clean.lower() not in seen_low and not skill_in_text(clean, full_text):
            to_add.append(clean)
            seen_low.add(clean.lower())
    if not to_add:
        return layout_rows

    rows = [dict(r) for r in layout_rows]
    skills_idx: Optional[int] = None
    for idx, row in enumerate(rows):
        row_text = "".join(sp["text"] for sp in row.get("spans", [])).strip().rstrip(":").lower()
        if row_text in SKILLS_HEADINGS:
            skills_idx = idx
            break

    if skills_idx is not None:
        insert_idx = len(rows)
        for j in range(skills_idx + 1, len(rows)):
            if rows[j].get("is_heading"):
                insert_idx = j
                break
        ref_indent = rows[min(skills_idx + 1, len(rows) - 1)].get("indent", 0.0)
        ref_size = 9.5
        if skills_idx + 1 < insert_idx and rows[skills_idx + 1].get("spans"):
            ref_size = rows[skills_idx + 1]["spans"][0].get("size", 9.5)

        if placement == "inline" and insert_idx - 1 > skills_idx:
            # Group categorized lines (e.g., "Programming: ...", "Tools: ...")
            unmatched: List[str] = []
            categorized_rows = []
            for r_idx in range(skills_idx + 1, insert_idx):
                r_txt = "".join(sp.get("text", "") for sp in rows[r_idx].get("spans", []))
                if ":" in r_txt:
                    label_prefix = r_txt.split(":", 1)[0].strip()
                    categorized_rows.append((r_idx, label_prefix))

            if len(categorized_rows) >= 2:
                per_row_add: Dict[int, List[str]] = {}
                for sk in to_add:
                    bucket = _classify_skill_bucket(sk)
                    matched_row = next(
                        (r_i for r_i, lbl in categorized_rows if _label_matches_bucket(lbl, bucket)),
                        None,
                    )
                    if matched_row is not None:
                        per_row_add.setdefault(matched_row, []).append(sk)
                    else:
                        unmatched.append(sk)

                for r_idx, sk_list in per_row_add.items():
                    # If the line wraps onto a continuation row before the next labeled row, append at end of block
                    end_cat_row = r_idx
                    for k_idx in range(r_idx + 1, insert_idx):
                        k_txt = "".join(sp.get("text", "") for sp in rows[k_idx].get("spans", []))
                        if ":" in k_txt:
                            break
                        end_cat_row = k_idx
                    row_full_cat = "".join(sp.get("text", "") for sp in rows[r_idx].get("spans", []))
                    sep = " | " if " | " in row_full_cat or "|" in row_full_cat else ", "
                    target_row = dict(rows[end_cat_row])
                    target_spans = list(target_row.get("spans", []))
                    if target_spans:
                        target_spans[-1] = {
                            **target_spans[-1],
                            "text": target_spans[-1].get("text", "").rstrip(" ,|;"),
                        }
                        r_sz = target_spans[-1].get("size", ref_size)
                        target_spans.append(
                            {
                                "text": f"{sep}{sep.join(sk_list)}",
                                "bold": False,
                                "italic": False,
                                "size": r_sz,
                                "color": "#000000",
                                "is_added": True,
                            }
                        )
                        target_row["spans"] = target_spans
                        rows[end_cat_row] = target_row

                if not unmatched:
                    return rows
                to_add = unmatched
            else:
                last_row = dict(rows[insert_idx - 1])
                last_spans = list(last_row.get("spans", []))
                if last_spans:
                    last_txt = "".join(sp.get("text", "") for sp in last_spans)
                    sep = " | " if " | " in last_txt or "|" in last_txt else ", "
                    last_spans[-1] = {
                        **last_spans[-1],
                        "text": last_spans[-1].get("text", "").rstrip(" ,|;"),
                    }
                    last_spans.append(
                        {
                            "text": f"{sep}{sep.join(to_add)}",
                            "bold": False,
                            "italic": False,
                            "size": ref_size,
                            "color": "#000000",
                            "is_added": True,
                        }
                    )
                    last_row["spans"] = last_spans
                    rows[insert_idx - 1] = last_row
                    return rows

        # Reuse existing "Target Role Skills:" row inside Skills section instead of duplicating it
        existing_target_row = next(
            (
                r_i
                for r_i in range(skills_idx + 1, insert_idx)
                if "target role skills:" in "".join(sp.get("text", "") for sp in rows[r_i].get("spans", [])).lower()
            ),
            None,
        )
        added_str = ", ".join(to_add)
        if existing_target_row is not None:
            t_row = dict(rows[existing_target_row])
            t_spans = list(t_row.get("spans", []))
            if t_spans:
                t_spans[-1] = {
                    **t_spans[-1],
                    "text": f"{t_spans[-1].get('text', '').rstrip(', ')}, {added_str}",
                }
                t_row["spans"] = t_spans
                rows[existing_target_row] = t_row
                return rows
        new_row = {
            "page": rows[skills_idx].get("page", 0),
            "align": "left",
            "is_heading": False,
            "has_rule": False,
            "indent": ref_indent,
            "gap_top": 2.0,
            "spans": [
                {
                    "text": "Target Role Skills: ",
                    "bold": True,
                    "italic": False,
                    "size": ref_size,
                    "color": "#000000",
                    "is_added": True,
                },
                {
                    "text": added_str,
                    "bold": False,
                    "italic": False,
                    "size": ref_size,
                    "color": "#000000",
                    "is_added": True,
                },
            ],
            "right_spans": [],
        }
        rows.insert(insert_idx, new_row)
        return rows

    added_str = ", ".join(to_add)
    rows.append(
        {
            "page": rows[-1].get("page", 0),
            "align": "left",
            "is_heading": True,
            "has_rule": True,
            "indent": 0.0,
            "gap_top": 8.0,
            "spans": [
                {
                    "text": "ADDITIONAL RELEVANT SKILLS",
                    "bold": True,
                    "italic": False,
                    "size": 10.5,
                    "color": "#1f3a5f",
                }
            ],
            "right_spans": [],
        }
    )
    rows.append(
        {
            "page": rows[-1].get("page", 0),
            "align": "left",
            "is_heading": False,
            "has_rule": False,
            "indent": 0.0,
            "gap_top": 3.0,
            "spans": [
                {
                    "text": added_str,
                    "bold": False,
                    "italic": False,
                    "size": 9.5,
                    "color": "#000000",
                    "is_added": True,
                }
            ],
            "right_spans": [],
        }
    )
    return rows


def _insert_skills_into_raw_text(
    raw_text: str, added_skills: List[str], placement: str = "inline"
) -> str:
    """Keep the candidate's uploaded resume verbatim and insert only missing required skills cleanly."""
    if not raw_text:
        return ", ".join(added_skills) if added_skills else ""
    if not added_skills:
        return raw_text

    to_add: List[str] = []
    seen_low: set[str] = set()
    for s in added_skills:
        clean = s.strip()
        if clean and clean.lower() not in seen_low and not skill_in_text(clean, raw_text):
            to_add.append(clean)
            seen_low.add(clean.lower())
    if not to_add:
        return raw_text

    lines = raw_text.splitlines()
    skills_idx: Optional[int] = None
    for idx, line in enumerate(lines):
        normalized = line.strip().rstrip(":").lower()
        if normalized in SKILLS_HEADINGS:
            skills_idx = idx
            break

    if skills_idx is not None:
        insert_idx = len(lines)
        for j in range(skills_idx + 1, len(lines)):
            norm_j = lines[j].strip().rstrip(":").lower()
            if norm_j in SECTION_HEADINGS and norm_j not in SKILLS_HEADINGS:
                insert_idx = j
                break

        if placement == "inline":
            categorized = []
            for r_i in range(skills_idx + 1, insert_idx):
                if ":" in lines[r_i]:
                    categorized.append((r_i, lines[r_i].split(":", 1)[0].strip()))
            if len(categorized) >= 2:
                per_line: Dict[int, List[str]] = {}
                leftover: List[str] = []
                for sk in to_add:
                    bucket = _classify_skill_bucket(sk)
                    m_i = next((idx_r for idx_r, lbl in categorized if _label_matches_bucket(lbl, bucket)), None)
                    if m_i is not None:
                        per_line.setdefault(m_i, []).append(sk)
                    else:
                        leftover.append(sk)
                for l_i, sk_list in per_line.items():
                    sep = " | " if "|" in lines[l_i] else ", "
                    end_l = l_i
                    for k_i in range(l_i + 1, insert_idx):
                        if ":" in lines[k_i] or not lines[k_i].strip():
                            break
                        end_l = k_i
                    lines[end_l] = f"{lines[end_l].rstrip(' ,|;')}{sep}{sep.join(sk_list)}"
                if not leftover:
                    return "\n".join(lines)
                to_add = leftover

        added_str = ", ".join(to_add)
        existing_target_line = next(
            (
                k
                for k in range(skills_idx + 1, insert_idx)
                if "target role skills:" in lines[k].lower()
            ),
            None,
        )
        if existing_target_line is not None:
            lines[existing_target_line] = f"{lines[existing_target_line].rstrip(', ')}, {added_str}"
            return "\n".join(lines)

        last_non_empty = skills_idx
        for k in range(insert_idx - 1, skills_idx, -1):
            if lines[k].strip():
                last_non_empty = k
                break
        if last_non_empty > skills_idx and placement == "inline":
            lines[last_non_empty] = f"{lines[last_non_empty].rstrip(', ')}, {added_str}"
        else:
            lines.insert(last_non_empty + 1, f"Target Role Skills: {added_str}")
        return "\n".join(lines)

    # No explicit Skills heading found — append cleanly without changing existing text
    return f"{raw_text.rstrip()}\n\nADDITIONAL RELEVANT SKILLS\n{', '.join(to_add)}"


def _extract_resume_sections(raw_text: str, user: User, profile: Optional[Profile]) -> Dict[str, Any]:
    """Extract clean header metadata, summary, projects, and education from resume text."""
    lines = [line.strip() for line in (raw_text or "").splitlines() if line.strip()]
    candidate_name = ""
    for line in lines[:5]:
        if "@" in line or "http" in line.lower() or re.search(r"\d{5,}", line):
            continue
        if len(line.split()) <= 5 and len(line) <= 50:
            candidate_name = line
            break
    if not candidate_name:
        candidate_name = (profile.headline if profile and profile.headline else None) or user.email.split("@")[0]

    summary_lines: List[str] = []
    skill_lines: List[str] = []
    experience_bullets: List[str] = []
    project_lines: List[str] = []
    education_lines: List[str] = []
    section = "header"
    bullet_chars = "•-*▪●–◦‣ "
    for line in lines:
        low = line.lower().strip(":")
        if low in ("summary", "professional summary", "profile", "objective", "about"):
            section = "summary"
            continue
        if low in ("skills", "core skills", "technical skills", "competencies", "key skills"):
            section = "skills"
            continue
        if low in ("experience", "work experience", "employment", "work history", "internships"):
            section = "experience"
            continue
        if low in ("projects", "key projects", "academic projects", "personal projects"):
            section = "projects"
            continue
        if low in ("education", "academic background", "qualifications"):
            section = "education"
            continue

        cleaned = line.lstrip(bullet_chars).strip()
        if section == "summary" and len(summary_lines) < 25:
            summary_lines.append(cleaned)
        elif section == "skills" and len(skill_lines) < 12:
            raw_part = cleaned.split(":", 1)[1] if ":" in cleaned else cleaned
            for token in re.split(r"[,|;/]+", raw_part):
                tok = token.strip()
                if tok and len(tok) <= 40 and tok not in skill_lines:
                    skill_lines.append(tok)
        elif section == "experience" and len(experience_bullets) < 12:
            if line[0] in bullet_chars or len(cleaned) > 28:
                experience_bullets.append(cleaned)
        elif section == "projects" and len(project_lines) < 8:
            project_lines.append(cleaned)
        elif section == "education" and len(education_lines) < 4:
            education_lines.append(cleaned)

    return {
        "candidate_name": candidate_name,
        "summary": " ".join(summary_lines).strip() or (profile.bio.strip() if profile and profile.bio else ""),
        "skill_lines": skill_lines,
        "experience_bullets": experience_bullets,
        "project_lines": project_lines,
        "education_lines": education_lines,
    }


def _star_rewrite_bullets(
    raw_bullets: List[str],
    confirmed_skills: List[str],
    mode: str = "quick",
    enhance: bool = True,
) -> List[str]:
    """Preserve original bullets intact while weaving in only user-confirmed skills."""
    if not raw_bullets:
        return []
    if not enhance:
        return [b.strip() for b in raw_bullets]

    enhance_limit = min(len(raw_bullets), 3 if mode == "quick" else len(raw_bullets))
    rewritten: List[str] = []
    skill_idx = 0
    for idx, bullet in enumerate(raw_bullets):
        original = bullet.strip()
        if idx >= enhance_limit:
            rewritten.append(original)
            continue

        clean = original.rstrip(".")
        low = clean.lower()
        changed = False
        for weak in WEAK_OPENERS:
            if low.startswith(weak):
                verb = ACTION_VERBS[idx % len(ACTION_VERBS)]
                clean = f"{verb} {clean[len(weak):]}".strip()
                changed = True
                break

        if confirmed_skills and skill_idx < len(confirmed_skills):
            skill_tag = confirmed_skills[skill_idx]
            if skill_tag.lower() not in clean.lower():
                clean = f"{clean}, utilizing {skill_tag}"
                changed = True
            skill_idx += 1

        rewritten.append(f"{clean}." if changed else original)
    return rewritten


def _build_tailored_summary(
    existing_summary: str,
    job_title: Optional[str],
    company_name: Optional[str],
    verified_skills: List[str],
    confirmed_skills: List[str],
    enhance_summary: bool,
) -> str:
    """Keep the candidate's existing summary intact and append only missing confirmed keywords."""
    if not enhance_summary:
        return existing_summary

    missing_from_summary = [
        s for s in confirmed_skills if s and s.lower() not in (existing_summary or "").lower()
    ]

    if existing_summary:
        base = existing_summary.strip().rstrip(".")
        if missing_from_summary:
            added = ", ".join(missing_from_summary[:4])
            return f"{base}. Key strengths also include {added}."
        return existing_summary.strip()

    combined: List[str] = []
    for s in [*confirmed_skills, *verified_skills]:
        if s and s not in combined:
            combined.append(s)
    if not combined:
        return ""
    top_skills = ", ".join(combined[:6])
    role_label = job_title or "this role"
    company_clause = f" at {company_name}" if company_name else ""
    return f"Candidate aligned for {role_label}{company_clause} with verified skills in {top_skills}."


def _to_ten_scale(pct_score: float) -> float:
    return round(max(1.0, min(9.9, pct_score / 10.0)), 1)


def _compute_truthful_custom_scores(
    *,
    profile: Optional[Profile],
    resume: Resume,
    tailored_raw_text: str,
    tailored_skills: List[str],
    tailored_bullets: List[str],
    job_title: Optional[str],
    job_description: str,
    job_location: Optional[str],
    job_is_remote: bool,
    job_min_yoe: int,
    original_raw_text: Optional[str] = None,
) -> Tuple[float, float]:
    """Compute real (before_score, after_score) from compute_job_scores or ATS structure without synthetic boosts."""
    parsed = resume.parsed_json or {}
    base_raw = (original_raw_text if original_raw_text is not None else resume.raw_text) or ""
    base_skills = list(parsed.get("skills", []))
    base_bullets = list(parsed.get("bullets", []))

    if job_title:
        before_metrics = compute_job_scores(
            job_title,
            job_description,
            job_location,
            job_is_remote,
            job_min_yoe,
            profile,
            resume,
            use_neural=False,
        )
        before_pct = float(before_metrics["best_match_score"])

        if (tailored_raw_text or "").strip() == (resume.raw_text or "").strip() and {
            s.lower() for s in tailored_skills
        } == {s.lower() for s in base_skills}:
            after_pct = before_pct
        else:
            virtual_resume = Resume(
                profile_id=resume.profile_id,
                title=resume.title,
                file_url=resume.file_url,
                raw_text=tailored_raw_text,
                parsed_json={
                    **parsed,
                    "skills": tailored_skills,
                    "bullets": tailored_bullets,
                },
            )
            after_metrics = compute_job_scores(
                job_title,
                job_description,
                job_location,
                job_is_remote,
                job_min_yoe,
                profile,
                virtual_resume,
                use_neural=False,
            )
            after_pct = float(after_metrics["best_match_score"])
    else:
        before_computed = float(
            compute_ats_structure_score(base_raw, skills=base_skills, bullets=base_bullets)["ats_score"]
        )
        stored_ats = parsed.get("ats", {}).get("ats_score")
        before_pct = float(stored_ats) if stored_ats is not None else before_computed

        if (tailored_raw_text or "").strip() == base_raw.strip() and {
            s.lower() for s in tailored_skills
        } == {s.lower() for s in base_skills} and tailored_bullets == base_bullets:
            after_pct = before_pct
        else:
            after_computed = float(
                compute_ats_structure_score(
                    tailored_raw_text or base_raw,
                    skills=tailored_skills,
                    bullets=tailored_bullets,
                )["ats_score"]
            )
            after_pct = max(0.0, min(99.0, before_pct + (after_computed - before_computed)))

    return _to_ten_scale(before_pct), _to_ten_scale(after_pct)


async def _load_cust_scoring_context(
    db: AsyncSession,
    current_user: User,
    cust: CustomizedResume,
) -> Tuple[Optional[Profile], Optional[Resume], Optional[str], str, Optional[str], bool, int]:
    """Load candidate profile/resume and target job metadata for truthful customization re-scoring."""
    profile, active_resume = await MatchingService.get_candidate_context(db, current_user)
    resume = active_resume
    if profile and cust.resume_id:
        r_res = await db.execute(
            select(Resume).where(Resume.resume_id == cust.resume_id, Resume.profile_id == profile.profile_id)
        )
        found_resume = r_res.scalar_one_or_none()
        if found_resume:
            resume = found_resume
    if profile:
        edu_res = await db.execute(select(Education).where(Education.profile_id == profile.profile_id))
        setattr(profile, "_education_rows", list(edu_res.scalars().all()))

    job_title: Optional[str] = None
    job_description = ""
    job_location: Optional[str] = None
    job_is_remote = False
    job_min_yoe = 0
    if cust.job_id:
        j_res = await db.execute(
            select(Job).where(
                Job.job_id == cust.job_id,
                or_(Job.created_by_user_id.is_(None), Job.created_by_user_id == current_user.user_id),
            )
        )
        job_obj = j_res.scalar_one_or_none()
        if job_obj:
            job_title = job_obj.title
            job_description = strip_html(job_obj.description or "")
            job_location = job_obj.location
            job_is_remote = bool(job_obj.is_remote)
            job_min_yoe = job_obj.min_yoe or 0
    return profile, resume, job_title, job_description, job_location, job_is_remote, job_min_yoe


@router.post("/customize")
async def customize_resume(
    payload: CustomizeRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Trigger anti-fabrication skill & resume layout alignment freely without credit restrictions."""
    profile, resume = await MatchingService.get_candidate_context(db, current_user)
    if payload.resume_id and profile:
        try:
            res_uuid = uuid.UUID(payload.resume_id)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid resume ID.") from exc
        r_res = await db.execute(
            select(Resume).where(Resume.resume_id == res_uuid, Resume.profile_id == profile.profile_id)
        )
        chosen = r_res.scalar_one_or_none()
        if not chosen:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Selected resume not found.")
        resume = chosen

    if not resume:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please upload a resume in Resume Studio before customizing.",
        )

    job_title: Optional[str] = None
    company_name: Optional[str] = None
    job_description = ""
    job_location: Optional[str] = None
    job_is_remote = False
    job_min_yoe = 0
    job_uuid = uuid.uuid4()

    if payload.job_id:
        try:
            job_uuid = uuid.UUID(payload.job_id)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid job ID.") from exc
        j_res = await db.execute(
            select(Job, Company)
            .outerjoin(Company, Job.company_id == Company.company_id)
            .where(
                Job.job_id == job_uuid,
                or_(Job.created_by_user_id.is_(None), Job.created_by_user_id == current_user.user_id),
            )
        )
        row = j_res.first()
        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
        job_obj, company_obj = row
        job_title = job_obj.title
        company_name = (company_obj.name if company_obj else None) or job_obj.company_name
        job_description = strip_html(job_obj.description or "")
        job_location = job_obj.location
        job_is_remote = bool(job_obj.is_remote)
        job_min_yoe = job_obj.min_yoe or 0

    parsed = resume.parsed_json or {}
    verified_skills: List[str] = list(parsed.get("skills", []))
    raw_bullets: List[str] = list(parsed.get("bullets", []))

    exp_rows: List[Experience] = []
    proj_rows: List[Project] = []
    edu_rows: List[Education] = []
    if profile:
        exp_q = await db.execute(select(Experience).where(Experience.profile_id == profile.profile_id))
        exp_rows = list(exp_q.scalars().all())
        proj_q = await db.execute(select(Project).where(Project.profile_id == profile.profile_id))
        proj_rows = list(proj_q.scalars().all())
        edu_q = await db.execute(select(Education).where(Education.profile_id == profile.profile_id))
        edu_rows = list(edu_q.scalars().all())
        if not raw_bullets:
            for exp in exp_rows:
                for b in exp.bullets or []:
                    raw_bullets.append(str(b))

    resolved_path = _resolve_resume_path(resume.file_url)
    effective_raw_text = resume.raw_text or ""
    layout_rows: List[Dict[str, Any]] = []
    if resolved_path and resolved_path.suffix.lower() == ".pdf":
        try:
            sorted_pdf_text, layout_rows = _extract_pdf_visual_layout(resolved_pdf_path := resolved_path)
            if sorted_pdf_text.strip():
                effective_raw_text = sorted_pdf_text
        except Exception:
            layout_rows = []

    extracted = _extract_resume_sections(effective_raw_text, current_user, profile)
    for sk in extracted.get("skill_lines", []):
        if sk.lower() not in {v.lower() for v in verified_skills}:
            verified_skills.append(sk)
    if not raw_bullets and extracted.get("experience_bullets"):
        raw_bullets = list(extracted["experience_bullets"])
    sections_set = {s.lower() for s in (payload.sections or ["summary", "skills", "experience", "projects"])}

    # Preserve the candidate's original resume content intact; add ONLY confirmed missing skills
    rewritten = [b.strip() for b in raw_bullets]
    tailored_summary = extracted["summary"]

    tailored_skills = list(verified_skills)
    added_skills_clean: List[str] = []
    seen_added: set[str] = set()
    for s in payload.confirmed_skills:
        clean_s = s.strip()
        if not clean_s or clean_s.lower() in seen_added:
            continue
        seen_added.add(clean_s.lower())
        if not skill_in_text(clean_s, effective_raw_text):
            added_skills_clean.append(clean_s)
        if clean_s.lower() not in {x.lower() for x in tailored_skills}:
            tailored_skills.append(clean_s)

    original_raw_text = effective_raw_text
    tailored_raw_text = _insert_skills_into_raw_text(
        original_raw_text, added_skills_clean, placement=payload.skill_placement
    )
    tailored_layout_rows = (
        _insert_skills_into_layout(layout_rows, added_skills_clean, placement=payload.skill_placement)
        if layout_rows
        else []
    )

    # Compute truthful before/after scores without synthetic skill-count floors
    if not added_skills_clean:
        before_score, _ = _compute_truthful_custom_scores(
            profile=profile,
            resume=resume,
            tailored_raw_text=original_raw_text,
            tailored_skills=list(verified_skills),
            tailored_bullets=rewritten,
            job_title=job_title,
            job_description=job_description,
            job_location=job_location,
            job_is_remote=job_is_remote,
            job_min_yoe=job_min_yoe,
            original_raw_text=original_raw_text,
        )
        after_score = before_score
    else:
        before_score, after_score = _compute_truthful_custom_scores(
            profile=profile,
            resume=resume,
            tailored_raw_text=tailored_raw_text,
            tailored_skills=tailored_skills,
            tailored_bullets=rewritten,
            job_title=job_title,
            job_description=job_description,
            job_location=job_location,
            job_is_remote=job_is_remote,
            job_min_yoe=job_min_yoe,
            original_raw_text=original_raw_text,
        )

    changes_summary: List[str] = [
        "Preserved 100% of your original resume wording, experience, and sections intact",
    ]
    if added_skills_clean:
        changes_summary.append(
            f"Added {len(added_skills_clean)} required missing skill(s) into Skills: {', '.join(added_skills_clean)}"
        )
    else:
        changes_summary.append("No extra skills were added — your original resume was kept as-is")

    projects_payload = [
        {
            "title": p.title,
            "description": p.description or "",
            "tech_stack": p.tech_stack or [],
        }
        for p in proj_rows
    ]
    if not projects_payload and extracted["project_lines"]:
        projects_payload = [
            {"title": "Key Project Highlights", "description": " ".join(extracted["project_lines"][:3]), "tech_stack": []}
        ]

    education_payload = [
        f"{e.degree or 'Degree'} in {e.field_of_study or 'Engineering'} — {e.institution}" for e in edu_rows
    ] or extracted["education_lines"]

    cust = CustomizedResume(
        resume_id=resume.resume_id,
        job_id=job_uuid,
        customized_bullets=rewritten,
        added_skills=added_skills_clean,
    )
    db.add(cust)
    await db.commit()
    await db.refresh(cust)

    resume_detected_title = extract_job_title_from_text(effective_raw_text, resume.title)
    profile_headline = (profile.headline if profile and profile.headline else "").strip()
    email_local = current_user.email.split("@")[0].strip().lower()
    if profile_headline.lower() in {"", email_local, extracted["candidate_name"].strip().lower()}:
        resolved_headline = (
            resume_detected_title
            or (profile.target_role if profile and profile.target_role else None)
            or job_title
            or "Candidate"
        )
    else:
        resolved_headline = resume_detected_title or profile_headline

    return standard_success_response(
        {
            "cust_id": str(cust.cust_id),
            "resume_id": str(resume.resume_id),
            "resume_title": resume.title,
            "job_title": job_title,
            "company_name": company_name,
            "customized_bullets": rewritten,
            "original_bullets": raw_bullets[: len(rewritten)],
            "added_skills": added_skills_clean,
            "original_raw_text": original_raw_text,
            "tailored_raw_text": tailored_raw_text,
            "layout_rows": tailored_layout_rows,
            "font_family": _detect_dominant_font_family(tailored_layout_rows) if tailored_layout_rows else "sans",
            "original_summary": extracted["summary"],
            "tailored_summary": tailored_summary,
            "tailored_skills": tailored_skills,
            "changes_summary": changes_summary,
            "before_score": before_score,
            "after_score": after_score,
            "projects": projects_payload,
            "education": education_payload,
            "candidate": {
                "full_name": extracted["candidate_name"],
                "email": current_user.email,
                "headline": resolved_headline,
                "location": (profile.location if profile and profile.location else "") or "",
            },
        }
    )


@router.get("/customized")
async def list_customized_resumes(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """List recent tailored resume versions created by the authenticated candidate."""
    prof_res = await db.execute(select(Profile).where(Profile.user_id == current_user.user_id))
    profile = prof_res.scalar_one_or_none()
    if not profile:
        return standard_success_response([])

    q = await db.execute(
        select(CustomizedResume, Resume, Job, Company)
        .join(Resume, CustomizedResume.resume_id == Resume.resume_id)
        .outerjoin(
            Job,
            and_(
                CustomizedResume.job_id == Job.job_id,
                or_(Job.created_by_user_id.is_(None), Job.created_by_user_id == current_user.user_id),
            ),
        )
        .outerjoin(Company, Job.company_id == Company.company_id)
        .where(Resume.profile_id == profile.profile_id)
        .order_by(CustomizedResume.created_at.desc())
        .limit(10)
    )
    items = []
    for cust, res_obj, job_obj, comp_obj in q.all():
        items.append(
            {
                "cust_id": str(cust.cust_id),
                "resume_id": str(res_obj.resume_id),
                "resume_title": res_obj.title,
                "job_id": str(cust.job_id),
                "job_title": job_obj.title if job_obj else "Custom Target Role",
                "company_name": (comp_obj.name if comp_obj else None)
                or (job_obj.company_name if job_obj else None)
                or "Target Company",
                "added_skills": list(cust.added_skills or []),
                "created_at": cust.created_at.isoformat(),
            }
        )
    return standard_success_response(items)


def _merge_explicit_skills_into_scores(
    scores: Dict[str, Any],
    explicit_skills: List[str],
    candidate_skills: List[str],
    resume_raw_text: str = "",
) -> Tuple[List[str], List[str]]:
    """Ensure manually specified job skills are reflected in matched/missing skill lists cleanly."""
    matched = list(scores.get("matched_skills", []))
    missing = list(scores.get("missing_skills", []))
    matched_low = {s.lower() for s in matched}
    missing_low = {s.lower() for s in missing}
    cand_low = {s.lower() for s in candidate_skills}
    for cs in list(cand_low):
        mapped = SKILL_ALIASES.get(cs)
        if mapped:
            cand_low.add(mapped.lower())

    for raw_sk in explicit_skills:
        sk = raw_sk.strip()
        if not sk:
            continue
        sk_low = sk.lower()
        sk_canon = SKILL_ALIASES.get(sk_low, sk).lower()
        has_skill = sk_low in cand_low or sk_canon in cand_low or skill_in_text(sk, resume_raw_text)
        if has_skill:
            if sk_low not in matched_low:
                matched.append(sk)
                matched_low.add(sk_low)
        else:
            if sk_low not in missing_low and sk_low not in matched_low:
                missing.append(sk)
                missing_low.add(sk_low)
    return matched, missing


@router.post("/customizer/jobs", status_code=status.HTTP_201_CREATED)
async def create_custom_job_for_customizer(
    payload: CustomJobCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Save a custom target job role & company inside the 2-Panel Customizer and compute live ATS fit scores."""
    clean_title = payload.title.strip()
    clean_company = payload.company_name.strip()
    if not clean_title or not clean_company:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Both Job Title and Company Name are required.",
        )

    clean_location = (payload.location or "Remote / Flexible").strip()
    skills_clean = [s.strip() for s in payload.required_skills if s and s.strip()]
    base_desc = (payload.description or "").strip()
    if skills_clean and "required skills" not in base_desc.lower():
        desc_skills_line = f"Required Skills: {', '.join(skills_clean)}"
        full_description = f"{base_desc}\n\n{desc_skills_line}".strip()
    else:
        full_description = base_desc or f"Target role: {clean_title} at {clean_company}. Location: {clean_location}."

    comp_res = await db.execute(select(Company).where(Company.name == clean_company))
    company_obj = comp_res.scalar_one_or_none()
    if not company_obj:
        company_obj = Company(name=clean_company)
        db.add(company_obj)
        await db.flush()

    dedup_raw = f"{clean_company.lower()}|{clean_title.lower()}|{clean_location.lower()}|{str(current_user.user_id)}"
    dedup_hash = hashlib.md5(dedup_raw.encode("utf-8")).hexdigest()

    resolved_yoe = (
        max(0, min(20, int(payload.min_yoe)))
        if payload.min_yoe and int(payload.min_yoe) > 0
        else extract_required_yoe(clean_title, full_description)
    )
    existing_job_res = await db.execute(
        select(Job).where(
            Job.deduplication_hash == dedup_hash,
            Job.created_by_user_id == current_user.user_id,
        )
    )
    job_obj = existing_job_res.scalar_one_or_none()
    if job_obj:
        job_obj.description = full_description
        job_obj.is_remote = bool(payload.is_remote)
        job_obj.min_yoe = resolved_yoe
        if payload.source_url and payload.source_url.strip():
            job_obj.source_url = payload.source_url.strip()
    else:
        job_obj = Job(
            company_id=company_obj.company_id,
            title=clean_title,
            company_name=clean_company,
            description=full_description,
            location=clean_location,
            is_remote=bool(payload.is_remote),
            min_yoe=resolved_yoe,
            source_url=(payload.source_url or "").strip() or f"https://www.google.com/search?q={clean_company}+{clean_title}",
            source_platform="Custom Job",
            created_by_user_id=current_user.user_id,
            deduplication_hash=dedup_hash,
            status="ACTIVE",
        )
        db.add(job_obj)

    await db.commit()
    await db.refresh(job_obj)

    profile, resume = await MatchingService.get_candidate_context(db, current_user)
    if payload.resume_id and profile:
        try:
            r_uuid = uuid.UUID(payload.resume_id)
            r_q = await db.execute(select(Resume).where(Resume.resume_id == r_uuid, Resume.profile_id == profile.profile_id))
            chosen = r_q.scalar_one_or_none()
            if chosen:
                resume = chosen
        except ValueError:
            pass

    candidate_ctx = build_candidate_match_context(profile, resume, precompute_lexical=True)
    scores = compute_job_scores(
        job_title=job_obj.title,
        job_description=job_obj.description,
        job_location=job_obj.location,
        job_is_remote=bool(job_obj.is_remote),
        job_min_yoe=job_obj.min_yoe or 0,
        profile=profile,
        resume=resume,
        use_neural=False,
        candidate_context=candidate_ctx,
    )
    cand_raw = candidate_ctx.raw_text
    matched, missing = _merge_explicit_skills_into_scores(
        scores, skills_clean, candidate_ctx.candidate_skills, cand_raw
    )

    return standard_success_response(
        {
            "job_id": str(job_obj.job_id),
            "title": job_obj.title,
            "company_name": clean_company,
            "location": job_obj.location,
            "is_remote": bool(job_obj.is_remote),
            "min_yoe": job_obj.min_yoe or 0,
            "source_url": job_obj.source_url,
            "description": job_obj.description,
            "best_match_score": scores["best_match_score"],
            "resume_match_score": scores["resume_match_score"],
            "ats_score": scores["ats_score"],
            "matched_skills": matched,
            "missing_skills": missing,
        }
    )


@router.get("/customizer/jobs")
async def list_custom_jobs_for_customizer(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Return user-created custom target jobs so they remain selectable across refreshes."""
    profile, resume = await MatchingService.get_candidate_context(db, current_user)
    q = await db.execute(
        select(Job, Company)
        .outerjoin(Company, Job.company_id == Company.company_id)
        .where(
            Job.source_platform == "Custom Job",
            Job.status == "ACTIVE",
            Job.created_by_user_id == current_user.user_id,
        )
        .order_by(Job.posted_at.desc())
        .limit(20)
    )
    candidate_ctx = build_candidate_match_context(profile, resume, precompute_lexical=True)
    cand_skills = candidate_ctx.candidate_skills
    cand_raw = candidate_ctx.raw_text
    out = []
    for job_obj, comp_obj in q.all():
        scores = compute_job_scores(
            job_title=job_obj.title,
            job_description=job_obj.description,
            job_location=job_obj.location,
            job_is_remote=bool(job_obj.is_remote),
            job_min_yoe=job_obj.min_yoe or 0,
            profile=profile,
            resume=resume,
            use_neural=False,
            candidate_context=candidate_ctx,
        )
        matched = list(scores.get("matched_skills", []))
        missing = list(scores.get("missing_skills", []))
        # Extract any explicit skills appended to custom description ("Required Skills: ...")
        m = re.search(r"Required Skills:\s*([^\n]+)", job_obj.description or "", re.IGNORECASE)
        if m:
            explicit = [s.strip() for s in m.group(1).split(",") if s.strip()]
            matched, missing = _merge_explicit_skills_into_scores(scores, explicit, cand_skills, cand_raw)
        out.append(
            {
                "job_id": str(job_obj.job_id),
                "title": job_obj.title,
                "company_name": (comp_obj.name if comp_obj else None) or job_obj.company_name or "Custom Company",
                "location": job_obj.location,
                "is_remote": bool(job_obj.is_remote),
                "min_yoe": job_obj.min_yoe or 0,
                "source_url": job_obj.source_url,
                "description": job_obj.description,
                "best_match_score": scores["best_match_score"],
                "resume_match_score": scores["resume_match_score"],
                "ats_score": scores["ats_score"],
                "matched_skills": matched,
                "missing_skills": missing,
            }
        )
    return standard_success_response(out)


SUMMARY_HEADINGS = {
    "summary", "professional summary", "profile", "objective", "about",
    "career objective", "executive summary",
}


def _extract_summary_from_layout_or_raw(
    raw_text: str, layout_rows: List[Dict[str, Any]], fallback_summary: str
) -> str:
    """Extract the full uninterrupted summary paragraph from layout_rows or raw_text."""
    if layout_rows:
        summary_idx: Optional[int] = None
        for idx, row in enumerate(layout_rows):
            txt = "".join(sp.get("text", "") for sp in row.get("spans", [])).strip().rstrip(":").lower()
            if txt in SUMMARY_HEADINGS:
                summary_idx = idx
                break
        if summary_idx is not None:
            parts: List[str] = []
            for j in range(summary_idx + 1, len(layout_rows)):
                row_j = layout_rows[j]
                txt_j = "".join(sp.get("text", "") for sp in row_j.get("spans", [])).strip()
                norm_j = txt_j.rstrip(":").lower()
                if row_j.get("is_heading") or norm_j in SECTION_HEADINGS:
                    break
                if txt_j:
                    parts.append(txt_j)
            joined = re.sub(r"\s+", " ", " ".join(parts)).strip()
            if joined:
                return joined

    if raw_text:
        lines = raw_text.splitlines()
        in_sum = False
        sum_parts: List[str] = []
        for line in lines:
            clean = line.strip()
            norm = clean.rstrip(":").lower()
            if not in_sum:
                if norm in SUMMARY_HEADINGS:
                    in_sum = True
                continue
            if norm in SECTION_HEADINGS:
                break
            if clean:
                sum_parts.append(clean)
        joined = re.sub(r"\s+", " ", " ".join(sum_parts)).strip()
        if joined:
            return joined

    return fallback_summary.strip()


def _condense_summary_to_lines(summary: str, target_lines: int = 2) -> str:
    """Condense a summary cleanly into ~target_lines visual lines (~90 chars/line) without awkward truncation."""
    cleaned = re.sub(r"\s+", " ", summary).strip()
    if not cleaned:
        return ""
    for filler in (
        "results-driven ", "results-oriented ", "detail-oriented ",
        "effectively ", "hands-on ", "additionally ", "very ",
        "eager to work with ",
    ):
        cleaned = re.sub(re.escape(filler), "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+([,.])", r"\1", cleaned).strip()

    max_chars = max(85, min(6, target_lines) * 92)
    min_target_chars = max(70, int(max_chars * 0.72)) if target_lines >= 2 else 50
    if len(cleaned) <= max_chars:
        return cleaned if cleaned.endswith((".", "!", "?")) else f"{cleaned}."

    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", cleaned) if s.strip()]
    if not sentences:
        sentences = [cleaned]

    chosen: List[str] = []
    cur_len = 0
    for sent in sentences:
        needed = len(sent) + (1 if chosen else 0)
        if cur_len + needed <= max_chars:
            chosen.append(sent)
            cur_len += needed
        else:
            break

    # If the next sentence exceeded max_chars cleanly, fold its leading clause/phrase so N lines actually fill N lines
    next_idx = len(chosen)
    if next_idx < len(sentences) and cur_len < min_target_chars:
        remaining = max_chars - cur_len - (1 if chosen else 0)
        if remaining >= 40:
            nxt_sent = sentences[next_idx].strip()
            clauses = [c.strip(" ,;") for c in re.split(r"[;,]\s+|\s+using\s+|\s+with\s+", nxt_sent) if c.strip(" ,;")]
            candidate_fragment = ""
            if clauses and len(clauses[0]) + 1 <= remaining:
                candidate_fragment = clauses[0]
            else:
                words = nxt_sent[: remaining - 1].rsplit(" ", 1)[0].rstrip(" ,;:-&")
                # Trim trailing dangling prepositions/conjunctions
                while words and words.split()[-1].lower() in {"and", "or", "with", "for", "to", "in", "on", "of", "the", "a", "an", "using"}:
                    words = " ".join(words.split()[:-1]).rstrip(" ,;:-&")
                if len(words) >= 28:
                    candidate_fragment = words
            if candidate_fragment:
                chosen.append(candidate_fragment.rstrip(".!?,; ") + ".")

    if not chosen:
        clauses = [c.strip(" ,;") for c in re.split(r"[;,]\s+|\s+and\s+", sentences[0]) if c.strip(" ,;")]
        partial = ""
        for cl in clauses:
            cand = f"{partial}, {cl}".strip(", ") if partial else cl
            if len(cand) + 1 <= max_chars:
                partial = cand
            else:
                break
        if not partial:
            words = sentences[0][: max_chars - 1].rsplit(" ", 1)[0].rstrip(" ,;:-")
            partial = words or sentences[0][: max_chars - 1]
        return partial.rstrip(".!?,; ") + "."

    result = " ".join(chosen).strip()
    return result if result.endswith((".", "!", "?")) else f"{result}."


def _replace_summary_in_raw_and_layout(
    raw_text: str, layout_rows: List[Dict[str, Any]], new_summary: str
) -> Tuple[str, List[Dict[str, Any]]]:
    """Synchronize updated summary text inside both raw_text and layout_rows preserving original styling."""
    wrapped_lines = textwrap.wrap(new_summary.strip(), width=92) if new_summary.strip() else []
    next_raw = raw_text or ""
    if next_raw and wrapped_lines:
        lines = next_raw.splitlines()
        sum_idx: Optional[int] = None
        for idx, line in enumerate(lines):
            if line.strip().rstrip(":").lower() in SUMMARY_HEADINGS:
                sum_idx = idx
                break
        if sum_idx is not None:
            end_idx = len(lines)
            for j in range(sum_idx + 1, len(lines)):
                if lines[j].strip().rstrip(":").lower() in SECTION_HEADINGS:
                    end_idx = j
                    break
            trailing_blanks = [""] if end_idx < len(lines) else []
            new_lines = lines[: sum_idx + 1] + wrapped_lines + trailing_blanks + lines[end_idx:]
            next_raw = "\n".join(new_lines)
        else:
            first_sec = next(
                (i for i, l in enumerate(lines) if l.strip().rstrip(":").lower() in SECTION_HEADINGS),
                min(3, len(lines)),
            )
            new_lines = lines[:first_sec] + ["PROFESSIONAL SUMMARY", *wrapped_lines, ""] + lines[first_sec:]
            next_raw = "\n".join(new_lines)

    next_layout = [dict(r) for r in layout_rows] if layout_rows else []
    if next_layout and wrapped_lines:
        sum_row_idx: Optional[int] = None
        for idx, row in enumerate(next_layout):
            txt = "".join(sp.get("text", "") for sp in row.get("spans", [])).strip().rstrip(":").lower()
            if txt in SUMMARY_HEADINGS:
                sum_row_idx = idx
                break
        if sum_row_idx is not None:
            end_row_idx = len(next_layout)
            for j in range(sum_row_idx + 1, len(next_layout)):
                rj = next_layout[j]
                txt_j = "".join(sp.get("text", "") for sp in rj.get("spans", [])).strip().rstrip(":").lower()
                if rj.get("is_heading") or txt_j in SECTION_HEADINGS:
                    end_row_idx = j
                    break
            template_row = next_layout[sum_row_idx + 1] if sum_row_idx + 1 < end_row_idx else next_layout[sum_row_idx]
            tmpl_span = (template_row.get("spans") or [{}])[0]
            ref_size = tmpl_span.get("size", 9.5)
            ref_color = tmpl_span.get("color", "#000000")
            if template_row.get("is_heading"):
                ref_size = 9.5
                ref_color = "#000000"
            ref_page = next_layout[sum_row_idx].get("page", 0)
            ref_indent = 0.0 if template_row.get("is_heading") else template_row.get("indent", 0.0)
            replacement_rows = [
                {
                    "page": ref_page,
                    "align": "left",
                    "is_heading": False,
                    "has_rule": False,
                    "indent": ref_indent,
                    "gap_top": 3.5 if line_i == 0 else 2.0,
                    "spans": [
                        {
                            "text": wline,
                            "bold": False,
                            "italic": False,
                            "size": ref_size,
                            "color": ref_color,
                            "is_modified": True,
                        }
                    ],
                    "right_spans": [],
                }
                for line_i, wline in enumerate(wrapped_lines)
            ]
            next_layout = next_layout[: sum_row_idx + 1] + replacement_rows + next_layout[end_row_idx:]
        else:
            insert_pos = next(
                (i for i, r in enumerate(next_layout) if _is_major_section_heading_row(r)),
                min(3, len(next_layout)),
            )
            heading_row = {
                "page": 0,
                "align": "left",
                "is_heading": True,
                "has_rule": True,
                "indent": 0.0,
                "gap_top": 8.0,
                "spans": [{"text": "PROFESSIONAL SUMMARY", "bold": True, "italic": False, "size": 10.5, "color": "#1f3a5f"}],
                "right_spans": [],
            }
            content_rows = [
                {
                    "page": 0,
                    "align": "left",
                    "is_heading": False,
                    "has_rule": False,
                    "indent": 0.0,
                    "gap_top": 3.5 if line_i == 0 else 2.0,
                    "spans": [{"text": wline, "bold": False, "italic": False, "size": 9.5, "color": "#000000"}],
                    "right_spans": [],
                }
                for line_i, wline in enumerate(wrapped_lines)
            ]
            next_layout = next_layout[:insert_pos] + [heading_row, *content_rows] + next_layout[insert_pos:]

    return next_raw, next_layout


def _replace_bullets_in_raw_and_layout(
    raw_text: str,
    layout_rows: List[Dict[str, Any]],
    old_bullets: List[str],
    new_bullets: List[str],
) -> Tuple[str, List[Dict[str, Any]]]:
    """Synchronize modified experience bullets inside raw_text and layout_rows."""
    next_raw = raw_text or ""
    next_layout = [dict(r) for r in layout_rows] if layout_rows else []
    for old_b, new_b in zip(old_bullets, new_bullets):
        old_clean = old_b.strip()
        new_clean = new_b.strip()
        if not old_clean or not new_clean or old_clean == new_clean:
            continue
        if old_clean in next_raw:
            next_raw = next_raw.replace(old_clean, new_clean, 1)
        elif old_clean[:36] in next_raw:
            pattern = re.escape(old_clean[:36]) + r"[^\n]*"
            next_raw = re.sub(pattern, lambda _m: new_clean, next_raw, count=1)

        if next_layout:
            prefix = re.sub(r"\s+", " ", old_clean[:36]).strip().lower()
            i = 0
            while i < len(next_layout):
                row_txt = "".join(sp.get("text", "") for sp in next_layout[i].get("spans", [])).strip()
                norm_row = re.sub(r"^[•\-*▪●–◦‣]\s*", "", row_txt).lower()
                if prefix and norm_row.startswith(prefix[: min(26, len(prefix))]):
                    bullet_char = "• " if row_txt.startswith(("•", "-", "*", "▪", "●", "–", "◦", "‣")) else ""
                    end_i = i + 1
                    while end_i < len(next_layout):
                        nxt = next_layout[end_i]
                        nxt_txt = "".join(sp.get("text", "") for sp in nxt.get("spans", [])).strip()
                        if (
                            nxt.get("is_heading")
                            or nxt.get("align") != "left"
                            or nxt.get("gap_top", 0) > 4.5
                            or nxt_txt.startswith(("•", "-", "*", "▪", "●", "–", "◦", "‣"))
                        ):
                            break
                        end_i += 1
                    tmpl_sp = (next_layout[i].get("spans") or [{}])[0]
                    wrapped = textwrap.wrap(f"{bullet_char}{new_clean}", width=90)
                    new_rows = [
                        {
                            "page": next_layout[i].get("page", 0),
                            "align": "left",
                            "is_heading": False,
                            "has_rule": False,
                            "indent": next_layout[i].get("indent", 0.0) if wi == 0 else next_layout[i].get("indent", 0.0),
                            "gap_top": next_layout[i].get("gap_top", 3.0) if wi == 0 else 2.0,
                            "spans": [
                                {
                                    "text": wl,
                                    "bold": False,
                                    "italic": False,
                                    "size": tmpl_sp.get("size", 9.5),
                                    "color": tmpl_sp.get("color", "#000000"),
                                    "is_modified": True,
                                }
                            ],
                            "right_spans": [],
                        }
                        for wi, wl in enumerate(wrapped)
                    ]
                    next_layout = next_layout[:i] + new_rows + next_layout[end_i:]
                    break
                i += 1
    return next_raw, next_layout


def _replace_headline_in_raw_and_layout(
    raw_text: str, layout_rows: List[Dict[str, Any]], old_headline: str, new_headline: str
) -> Tuple[str, List[Dict[str, Any]]]:
    """Update top header subtitle/headline line when explicitly requested."""
    next_raw = raw_text or ""
    next_layout = [dict(r) for r in layout_rows] if layout_rows else []
    clean_new = new_headline.strip()
    if not clean_new:
        return next_raw, next_layout

    if next_raw:
        lines = next_raw.splitlines()
        for idx, line in enumerate(lines[:5]):
            st = line.strip()
            if not st or "@" in st or "http" in st.lower() or idx == 0:
                continue
            if (old_headline and old_headline.lower() in st.lower()) or "|" in st:
                lines[idx] = clean_new
                next_raw = "\n".join(lines)
                break

    if next_layout:
        for idx, row in enumerate(next_layout[:5]):
            if idx == 0:
                continue
            row_txt = "".join(sp.get("text", "") for sp in row.get("spans", [])).strip()
            if "@" in row_txt or "http" in row_txt.lower():
                continue
            if (old_headline and old_headline.lower() in row_txt.lower()) or "|" in row_txt:
                tmpl_sp = (row.get("spans") or [{}])[0]
                next_layout[idx] = {
                    **row,
                    "spans": [
                        {
                            "text": clean_new,
                            "bold": tmpl_sp.get("bold", True),
                            "italic": tmpl_sp.get("italic", False),
                            "size": tmpl_sp.get("size", 10.5),
                            "color": tmpl_sp.get("color", "#000000"),
                        }
                    ],
                }
                break
    return next_raw, next_layout


def _extract_target_line_count(prompt_low: str) -> Optional[int]:
    word_map = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
    m = re.search(r"\b(\d+)\s*(?:line|lines|sentence|sentences)\b", prompt_low)
    if m:
        return max(1, min(6, int(m.group(1))))
    for w, val in word_map.items():
        if re.search(rf"\b{w}\s*(?:line|lines|sentence|sentences)\b", prompt_low):
            return val
    return None


_CUSTOMIZER_EDIT_VERB_RE = re.compile(
    r"\b(add|include|mention|append|insert|remove|delete|drop|omit|strip|clear|hide|"
    r"replace|change|swap|convert|rename|update|rewrite|re-write|condense|shorten|trim|"
    r"reduce|compress|quantif\w*|prioritize|restore|reset|undo|tailor|focus|make|use\s+stronger)\b",
    re.IGNORECASE,
)
_CUSTOMIZER_QUESTION_RE = re.compile(
    r"^(?:what|which|who|where|when|why|how|is\s+(?:my|there|this)|are\s+(?:there|my)|"
    r"do\s+i|should\s+i|could\s+you\s+(?:explain|tell|suggest|list)|"
    r"can\s+you\s+(?:explain|tell|suggest|list))\b|\?\s*$",
    re.IGNORECASE,
)


def _classify_non_edit_tweak_prompt(
    prompt: str,
    job_title: Optional[str],
    skills: List[str],
    job_skills: List[str],
) -> Optional[str]:
    """Return an accurate conversational/clarification note if the prompt is not a resume edit."""
    clean = (prompt or "").strip()
    if not clean:
        return "Please enter a resume edit instruction (for example: 'Add Docker', 'Change summary to 2 lines', or 'Replace X with Y')."

    if GREETING_OR_COURTESY_RE.match(clean):
        return (
            "Hi! I'm your 2-Panel Resume Editor. Tell me what edit you'd like to make—for example: "
            "'Change summary to 2 lines', 'Add Docker and AWS', 'Replace X with Y', or 'Use stronger action verbs'."
        )

    if is_unclear_short_input(clean):
        return (
            f'I didn\'t quite understand "{clean}", so I kept your resume unchanged. '
            "Try an instruction like 'Add Docker', 'Change summary to 2 lines', 'Replace X with Y', or 'Use stronger action verbs'."
        )

    if _CUSTOMIZER_QUESTION_RE.search(clean) and not _CUSTOMIZER_EDIT_VERB_RE.search(clean):
        existing_low = {s.lower() for s in skills}
        missing = [s for s in job_skills if s.strip() and s.lower() not in existing_low]
        role_note = f" for **{job_title}**" if job_title else ""
        if re.search(r"\b(skill|gap|missing|suggest|recommend|keyword)\b", clean, re.IGNORECASE):
            if missing:
                return (
                    f"Missing job skills{role_note} not yet in your resume: {', '.join(missing[:8])}. "
                    "Click any skill chip above or say 'Add suggested missing job skills' to insert them."
                )
            return f"Your resume already covers the detected job skills{role_note}. You can still refine your summary or bullets using the quick actions."
        return (
            f"I kept your resume unchanged because that looks like a question rather than an edit command. "
            "To edit your resume here, try 'Change summary to 2 lines', 'Add <skill>', 'Replace X with Y', or 'Quantify impact in my experience bullets'."
        )
    return None


async def _try_llm_tweak(
    prompt: str,
    summary: str,
    skills: List[str],
    bullets: List[str],
    job_title: Optional[str],
    job_skills: List[str],
) -> Optional[Dict[str, Any]]:
    """Use free Groq or configured OpenAI endpoint when available; return None otherwise."""
    groq_key = (getattr(settings, "GROQ_API_KEY", "") or os.getenv("GROQ_API_KEY", "")).strip()
    openai_key = (getattr(settings, "OPENAI_API_KEY", "") or os.getenv("OPENAI_API_KEY", "")).strip()
    if groq_key and _is_usable_api_key(groq_key):
        url = "https://api.groq.com/openai/v1/chat/completions"
        key = groq_key
        model = (getattr(settings, "GROQ_MODEL", "") or os.getenv("GROQ_MODEL", "llama-3.1-8b-instant")).strip()
    elif openai_key and _is_usable_api_key(openai_key):
        url = "https://api.openai.com/v1/chat/completions"
        key = openai_key
        model = "gpt-4o-mini"
    else:
        return None

    system_msg = (
        "You are an expert ATS resume editor. Apply ONLY the user's instruction strictly using facts "
        "already present in their resume (never invent fake employers, degrees, or fake numbers). "
        "Return strict JSON with keys: tailored_summary (string), customized_bullets (array of strings), "
        "tailored_skills (array of strings), headline (string or null), assistant_note (string)."
    )
    user_payload = json.dumps(
        {
            "instruction": prompt,
            "target_job_title": job_title or "",
            "target_job_skills": job_skills[:20],
            "current_summary": summary,
            "current_skills": skills[:40],
            "current_bullets": bullets[:12],
        }
    )
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.post(
                url,
                headers={"Authorization": f"Bearer {key}"},
                json={
                    "model": model,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": system_msg},
                        {"role": "user", "content": user_payload},
                    ],
                    "temperature": 0.25,
                },
            )
            if resp.status_code != 200:
                return None
            raw_content = resp.json()["choices"][0]["message"]["content"]
            parsed = json.loads(raw_content)
            if isinstance(parsed, dict) and "tailored_summary" in parsed:
                return parsed
    except Exception:
        return None
    return None


def _sync_added_skills_in_layout(
    layout_rows: List[Dict[str, Any]], keep_added_set: set[str]
) -> List[Dict[str, Any]]:
    """Keep only allowed added skills inside is_added spans of layout_rows."""
    cleaned_rows: List[Dict[str, Any]] = []
    for row in layout_rows:
        spans = row.get("spans", [])
        if not any(sp.get("is_added") for sp in spans):
            cleaned_rows.append(row)
            continue
        new_spans = []
        for sp in spans:
            if not sp.get("is_added") or sp.get("text", "").endswith(": "):
                new_spans.append(sp)
                continue
            kept = [
                tok.strip()
                for tok in sp.get("text", "").split(",")
                if tok.strip() and tok.strip().lower() in keep_added_set
            ]
            if kept:
                prefix = ", " if sp.get("text", "").lstrip().startswith(",") or sp.get("text", "").startswith(", ") else ""
                new_spans.append({**sp, "text": f"{prefix}{', '.join(kept)}"})
        if all(sp.get("is_added") for sp in spans) and not any(
            sp.get("text", "").strip() and not sp.get("text", "").strip().endswith(":")
            for sp in new_spans
        ):
            continue
        cleaned_rows.append({**row, "spans": new_spans})
    return cleaned_rows


_SECTION_ALIAS_GROUPS: Dict[str, Tuple[set[str], str]] = {
    "summary": (
        {"summary", "professional summary", "profile", "objective", "about", "career objective", "executive summary"},
        r"\b(?:entire\s+|whole\s+|full\s+|my\s+)?(?:pro[f]{1,2}[aei][ct]{1,2}[aiou]{0,3}nal\s+|professional\s+)?(?:summ[aeu]r[yi]|profile|objective|bio|about)\b",
    ),
    "projects": (
        {"projects", "key projects", "academic projects", "personal projects", "project highlights", "relevant projects"},
        r"\b(?:entire\s+|all\s+|whole\s+|my\s+|the\s+)?(?:key\s+|academic\s+|personal\s+)?(?:projects?|projests?|prects?)\b",
    ),
    "experience": (
        {"experience", "work experience", "employment", "work history", "internships", "internship experience", "professional experience"},
        r"\b(?:entire\s+|all\s+|whole\s+|my\s+|the\s+)?(?:work\s+|internship\s+|professional\s+)?(?:experiences?|internships?|work\s+history|employment)\b",
    ),
    "education": (
        {"education", "academic background", "qualifications", "academic qualifications"},
        r"\b(?:entire\s+|whole\s+|my\s+|the\s+)?(?:education|academic\s+background|qualifications)\b",
    ),
    "certifications": (
        {"certifications", "certificates", "achievements", "awards", "publications", "certifications & achievements", "honors & awards"},
        r"\b(?:entire\s+|all\s+|my\s+|the\s+)?(?:certifications?|certificates?|achievements?|awards?|publications?)\b",
    ),
    "skills": (
        {"skills", "core skills", "technical skills", "competencies", "core competencies", "key skills", "tools", "tools & technologies", "skills & tools", "technical skills & tools", "additional relevant skills"},
        r"\b(?:entire\s+|all\s+|my\s+|the\s+)?(?:core\s+|technical\s+)?(?:skills\s+section|skills\s+block|all\s+skills|entire\s+skills)\b",
    ),
}

EXISTING_RESUME_VERBS = {v.lower() for v in ACTION_VERBS} | {
    "deployed", "built", "developed", "trained", "evaluated", "integrated",
    "constructed", "analyzed", "preprocessed", "validated", "managed", "led",
    "created", "delivered", "reduced", "improved", "achieved", "executed",
    "launched", "maintaining", "maintained", "configured", "collaborated",
}


def _replace_text_globally_in_layout(
    layout_rows: List[Dict[str, Any]], old_text: str, new_text: str
) -> Tuple[List[Dict[str, Any]], bool]:
    """Replace old_text with new_text cleanly across layout_rows (case-insensitive)."""
    if not layout_rows or not old_text.strip():
        return layout_rows, False
    pattern = re.compile(re.escape(old_text.strip()), re.IGNORECASE)
    changed_any = False
    out_rows: List[Dict[str, Any]] = []
    for row in layout_rows:
        row_full = "".join(sp.get("text", "") for sp in row.get("spans", []))
        if pattern.search(row_full):
            replaced_full = pattern.sub(new_text, row_full)
            replaced_full = re.sub(r"\s{2,}", " ", re.sub(r"\s+([,.])", r"\1", replaced_full)).strip(" ,")
            if not replaced_full:
                changed_any = True
                continue
            tmpl = (row.get("spans") or [{}])[0]
            out_rows.append(
                {
                    **row,
                    "spans": [
                        {
                            "text": replaced_full,
                            "bold": tmpl.get("bold", False),
                            "italic": tmpl.get("italic", False),
                            "size": tmpl.get("size", 9.5),
                            "color": tmpl.get("color", "#000000"),
                            "is_modified": True,
                        }
                    ],
                }
            )
            changed_any = True
        else:
            out_rows.append(row)
    return out_rows, changed_any


def _is_major_section_heading_row(row: Dict[str, Any]) -> bool:
    txt = "".join(sp.get("text", "") for sp in row.get("spans", [])).strip()
    if not txt:
        return False
    norm = txt.rstrip(":").lower()
    if norm in SECTION_HEADINGS:
        return True
    if row.get("has_rule") and row.get("is_heading") and len(txt) <= 50 and not txt.startswith(("•", "-", "*")):
        return True
    if row.get("is_heading") and txt.isupper() and len(txt) <= 45 and any(c.isalpha() for c in txt):
        return True
    return False


def _remove_section_from_raw_and_layout(
    raw_text: str, layout_rows: List[Dict[str, Any]], heading_aliases: set[str]
) -> Tuple[str, List[Dict[str, Any]], bool]:
    """Delete an entire section (heading + all child items/projects/bullets) up to the next major section."""
    removed_any = False
    next_raw = raw_text or ""
    if next_raw:
        lines = next_raw.splitlines()
        start_idx: Optional[int] = None
        for idx, line in enumerate(lines):
            norm = line.strip().rstrip(":").lower()
            if norm in heading_aliases:
                start_idx = idx
                break
        if start_idx is not None:
            end_idx = len(lines)
            for j in range(start_idx + 1, len(lines)):
                cand_norm = lines[j].strip().rstrip(":").lower()
                if cand_norm in SECTION_HEADINGS or (lines[j].strip().isupper() and len(lines[j].strip()) <= 42 and any(c.isalpha() for c in lines[j]) and cand_norm not in heading_aliases):
                    end_idx = j
                    break
            kept = lines[:start_idx] + lines[end_idx:]
            next_raw = re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip()
            removed_any = True

    next_layout = list(layout_rows) if layout_rows else []
    if next_layout:
        start_r: Optional[int] = None
        for idx, row in enumerate(next_layout):
            row_norm = "".join(sp.get("text", "") for sp in row.get("spans", [])).strip().rstrip(":").lower()
            if row_norm in heading_aliases:
                start_r = idx
                break
        if start_r is not None:
            end_r = len(next_layout)
            for j in range(start_r + 1, len(next_layout)):
                if _is_major_section_heading_row(next_layout[j]):
                    end_r = j
                    break
            next_layout = next_layout[:start_r] + next_layout[end_r:]
            removed_any = True

    return next_raw, next_layout, removed_any


def _remove_single_project_from_raw_and_layout(
    raw_text: str, layout_rows: List[Dict[str, Any]], prompt_low: str
) -> Tuple[str, List[Dict[str, Any]], bool]:
    """Remove a specific project by ordinal ('first', '2', 'last') or keyword inside the Projects section."""
    proj_headings = _SECTION_ALIAS_GROUPS["projects"][0]
    removed = False
    next_layout = list(layout_rows) if layout_rows else []

    ordinal_map = {"first": 0, "1": 0, "1st": 0, "second": 1, "2": 1, "2nd": 1, "third": 2, "3": 2, "3rd": 2, "last": -1}
    target_ord: Optional[int] = None
    for tok, idx_val in ordinal_map.items():
        if re.search(rf"\b{tok}\b", prompt_low):
            target_ord = idx_val
            break

    keyword_match = re.sub(
        r"^(?:please\s+)?(?:remove|delete|drop)\s+(?:the\s+|my\s+)?",
        "",
        prompt_low,
        flags=re.I,
    )
    keyword_match = re.sub(r"\b(?:project|projects|projests|section|first|second|third|last|1st|2nd|3rd|\d+)\b", "", keyword_match).strip(" .,'\"")

    if next_layout:
        p_start = next(
            (i for i, r in enumerate(next_layout) if "".join(sp.get("text", "") for sp in r.get("spans", [])).strip().rstrip(":").lower() in proj_headings),
            None,
        )
        if p_start is not None:
            p_end = len(next_layout)
            for j in range(p_start + 1, len(next_layout)):
                if _is_major_section_heading_row(next_layout[j]):
                    p_end = j
                    break
            # Partition project entries inside [p_start+1 : p_end] where non-bullet bold rows start a project item
            blocks: List[Tuple[int, int, str]] = []
            cur_s: Optional[int] = None
            for k in range(p_start + 1, p_end):
                r_txt = "".join(sp.get("text", "") for sp in next_layout[k].get("spans", [])).strip()
                is_bullet = r_txt.startswith(("•", "-", "*", "▪", "●", "–", "◦", "‣"))
                first_bold = bool((next_layout[k].get("spans") or [{}])[0].get("bold"))
                if not is_bullet and (first_bold or next_layout[k].get("align") == "split"):
                    if cur_s is not None:
                        blocks.append((cur_s, k, "".join("".join(sp.get("text", "") for sp in next_layout[x].get("spans", [])) for x in range(cur_s, k))))
                    cur_s = k
            if cur_s is not None:
                blocks.append((cur_s, p_end, "".join("".join(sp.get("text", "") for sp in next_layout[x].get("spans", [])) for x in range(cur_s, p_end))))

            if blocks:
                del_block: Optional[Tuple[int, int, str]] = None
                if keyword_match and len(keyword_match) >= 3:
                    del_block = next((b for b in blocks if keyword_match in b[2].lower()), None)
                if del_block is None and target_ord is not None:
                    actual_idx = len(blocks) - 1 if target_ord == -1 else target_ord
                    if 0 <= actual_idx < len(blocks):
                        del_block = blocks[actual_idx]
                if del_block is not None:
                    # If this was the only project in the section, remove the Projects heading too
                    if len(blocks) == 1:
                        next_layout = next_layout[:p_start] + next_layout[p_end:]
                    else:
                        next_layout = next_layout[: del_block[0]] + next_layout[del_block[1] :]
                    removed = True

    next_raw = raw_text or ""
    if removed and next_layout:
        # Rebuild clean raw text sync lines if keyword matched or keep layout primary
        lines = next_raw.splitlines()
        p_idx = next((i for i, l in enumerate(lines) if l.strip().rstrip(":").lower() in proj_headings), None)
        if p_idx is not None and keyword_match and len(keyword_match) >= 3:
            p_raw_end = len(lines)
            for j in range(p_idx + 1, len(lines)):
                if lines[j].strip().rstrip(":").lower() in SECTION_HEADINGS:
                    p_raw_end = j
                    break
            blk_lines = lines[p_idx + 1 : p_raw_end]
            # Simple filter if keyword appears in a block title
            out_blk: List[str] = []
            skipping = False
            for bl in blk_lines:
                st = bl.strip()
                is_b = st.startswith(("•", "-", "*", "▪", "●", "–", "◦", "‣"))
                if not is_b and st and not st.lower().startswith("tech"):
                    skipping = keyword_match in st.lower()
                if not skipping:
                    out_blk.append(bl)
            if out_blk:
                next_raw = "\n".join(lines[: p_idx + 1] + out_blk + lines[p_raw_end:])
            else:
                next_raw = "\n".join(lines[:p_idx] + lines[p_raw_end:])

    return next_raw, next_layout, removed


def _apply_custom_tweak_logic(
    prompt: str,
    summary: str,
    skills: List[str],
    bullets: List[str],
    added_skills: List[str],
    job_title: Optional[str],
    job_skills: List[str],
    raw_text: str,
    layout_rows: List[Dict[str, Any]],
    headline: Optional[str] = None,
    original_summary: str = "",
    original_raw_text: str = "",
) -> Dict[str, Any]:
    """Comprehensive NLP customizer engine handling whole-section removals, single-item edits, summary, headline, bullets & skills."""
    clean_prompt = prompt.strip()
    prompt_low = clean_prompt.lower()

    non_edit_note = _classify_non_edit_tweak_prompt(clean_prompt, job_title, skills, job_skills)
    if non_edit_note is not None:
        return {
            "tailored_summary": _extract_summary_from_layout_or_raw(raw_text, layout_rows, summary),
            "tailored_skills": list(skills),
            "added_skills": list(added_skills),
            "customized_bullets": list(bullets),
            "tailored_raw_text": raw_text or "",
            "layout_rows": [dict(r) for r in layout_rows] if layout_rows else [],
            "headline": headline,
            "assistant_note": non_edit_note,
            "changed": False,
        }

    full_summary = _extract_summary_from_layout_or_raw(raw_text, layout_rows, summary)
    orig_summary_full = (
        original_summary.strip()
        or _extract_summary_from_layout_or_raw(original_raw_text, [], "")
        or full_summary
    )
    next_summary = full_summary
    next_skills = list(skills)
    next_added = list(added_skills)
    next_bullets = list(bullets)
    next_raw = raw_text or ""
    next_layout = [dict(r) for r in layout_rows] if layout_rows else []
    next_headline = headline or ""
    notes: List[str] = []

    line_target = _extract_target_line_count(prompt_low)
    mentions_summary = bool(
        re.search(r"\b(pro[f]{1,2}[aei][ct]{1,2}[aiou]{0,3}nal\s+)?(summ[aeu]r[yi]|profile|objective|about|bio|intro)\b", prompt_low)
    )
    mentions_shorten = bool(
        re.search(r"\b(short|shorter|shorten|concise|brief|condense|trim|reduce|compress|filler|limit|compact|1\s*page|one\s*page)\b", prompt_low)
    )
    mentions_bullets = bool(
        re.search(r"\b(action verb|stronger|bullet|bullets|experience|project|projects|projests|prects|quantif|impact|metric)\b", prompt_low)
    )
    mentions_headline = bool(
        re.search(r"\b(headline|job title|subtitle|role title|header title|header)\b", prompt_low)
    )
    is_remove_intent = bool(re.search(r"\b(remove|delete|drop|omit|strip|clear|hide)\b", prompt_low))

    handled_direct = False

    # 0S. Whole-section or single-project removal (e.g., "remove the entire professional summary", "remove the projects", "remove first project")
    if is_remove_intent and not re.search(r"\bfrom\s+(?:the\s+|my\s+)?(?:summary|skills|resume)\b", prompt_low):
        # First check if user specifically asked to remove ONE project (by number/ordinal or keyword, e.g. "remove project 1" or "remove ANPR project")
        if re.search(r"\b(?:first|1st|second|2nd|third|3rd|last|\d+|anpr|forecasting|weather)\b", prompt_low) and re.search(r"\b(?:project|projest|prect)\b", prompt_low):
            next_raw, next_layout, did_proj = _remove_single_project_from_raw_and_layout(next_raw, next_layout, prompt_low)
            if did_proj:
                notes.append("Removed the specified project from your resume.")
                handled_direct = True

        # Check whole-section removal unless prompt explicitly asks to remove only a named sub-item inside the section (like a skill name)
        if not handled_direct:
            named_skills_in_prompt = [s for s in next_skills if skill_in_text(s, clean_prompt)]
            if not named_skills_in_prompt and "unrelated" not in prompt_low and "not related" not in prompt_low:
                for sec_key, (aliases, pat) in _SECTION_ALIAS_GROUPS.items():
                    if re.search(pat, prompt_low):
                        # Only treat "remove the summary" / "remove entire professional summary" / "remove projects" / etc. as whole-section removal
                        extra_tokens = re.sub(pat, "", prompt_low)
                        extra_tokens = re.sub(r"\b(please|remove|delete|drop|omit|strip|clear|hide|section|block|the|all|entire|whole|full|my|on|in|from|resume)\b", "", extra_tokens).strip(" .,!?")
                        if len(extra_tokens) <= 2:
                            next_raw, next_layout, did_sec = _remove_section_from_raw_and_layout(next_raw, next_layout, aliases)
                            if did_sec:
                                if sec_key == "summary":
                                    next_summary = ""
                                elif sec_key == "projects":
                                    # Filter bullets that came from removed project lines
                                    next_bullets = [b for b in next_bullets if b.strip() and b.strip() in next_raw]
                                elif sec_key == "skills":
                                    next_skills = []
                                    next_added = []
                                nice_name = {
                                    "summary": "Professional Summary",
                                    "projects": "Projects",
                                    "experience": "Experience",
                                    "education": "Education",
                                    "certifications": "Certifications",
                                    "skills": "Skills",
                                }[sec_key]
                                notes.append(f"Removed the entire {nice_name} section from your resume.")
                                handled_direct = True
                                break

    # 0A. Direct text replacement: "replace X with Y" or "change X to Y" (when NOT a line-count command)
    replace_match = re.match(
        r"^(?:please\s+)?(?:replace|change|swap|convert|rename|update|rewrite)\s+(?:the\s+)?[\"']?(.+?)[\"']?\s+(?:with|to|into|as|for)\s+[\"']?(.+?)[\"']?(?:\s+in\s+(?:the\s+)?(?:summary|resume|headline|experience|projects|skills))?\.?$",
        clean_prompt,
        re.IGNORECASE,
    )
    is_line_count_rewrite = line_target is not None
    is_summary_style_command = mentions_summary and (
        is_line_count_rewrite
        or mentions_shorten
        or "bullet" in prompt_low
        or "paragraph" in prompt_low
        or "focus" in prompt_low
        or "tailor" in prompt_low
    )

    if not handled_direct and replace_match and not is_summary_style_command and not mentions_headline:
        old_phrase = replace_match.group(1).strip()
        new_phrase = replace_match.group(2).strip()
        old_clean = re.sub(r"^(?:the|my|entire|whole|in\s+summary|in\s+resume)\s+", "", old_phrase, flags=re.I).strip()
        if old_clean and re.search(r"^(?:pro[f]{1,2}[aei][ct]{1,2}[aiou]{0,3}nal\s+)?summ[aeu]r[yi]$", old_clean, re.I):
            # Replacing entire summary content with exact new text user gave
            next_summary = new_phrase if new_phrase.endswith((".", "!", "?")) else f"{new_phrase}."
            next_raw, next_layout = _replace_summary_in_raw_and_layout(next_raw, next_layout, next_summary)
            notes.append("Updated your entire Professional Summary with your custom text.")
            handled_direct = True
        elif old_clean and old_clean.lower() not in {"professional summary", "summary", "profile"}:
            in_summary_scope = "summary" in prompt_low
            if in_summary_scope and re.search(re.escape(old_clean), full_summary, re.I):
                next_summary = re.sub(re.escape(old_clean), lambda _m: new_phrase, full_summary, flags=re.I)
                next_raw, next_layout = _replace_summary_in_raw_and_layout(next_raw, next_layout, next_summary)
                notes.append(f"Updated '{old_clean}' to '{new_phrase}' in your Professional Summary.")
                handled_direct = True
            elif old_clean and re.search(re.escape(old_clean), next_raw, re.I):
                next_raw = re.sub(re.escape(old_clean), lambda _m: new_phrase, next_raw, flags=re.I)
                if next_summary and re.search(re.escape(old_clean), next_summary, re.I):
                    next_summary = re.sub(re.escape(old_clean), lambda _m: new_phrase, next_summary, flags=re.I)
                next_bullets = [re.sub(re.escape(old_clean), lambda _m: new_phrase, b, flags=re.I) for b in next_bullets]
                if next_layout:
                    next_layout, _ = _replace_text_globally_in_layout(next_layout, old_clean, new_phrase)
                notes.append(f"Replaced '{old_clean}' with '{new_phrase}' in your resume.")
                handled_direct = True

    # 0B. Summary restore / reset
    if not handled_direct and mentions_summary and re.search(r"\b(restore|reset|original|undo|full|bring back)\b", prompt_low):
        next_summary = orig_summary_full
        next_raw, next_layout = _replace_summary_in_raw_and_layout(next_raw, next_layout, next_summary)
        notes.append("Restored your full original Professional Summary.")
        handled_direct = True

    # 0C. Direct removal from summary / bullets / skills / resume
    remove_phrase_match = re.match(
        r"^(?:please\s+)?(?:remove|delete|drop|omit|strip)\s+[\"']?(.+?)[\"']?(?:\s+from\s+(?:the\s+|my\s+)?(summary|professional summary|resume|experience|projects|skills|headline))?\.?$",
        clean_prompt,
        re.IGNORECASE,
    )
    if not handled_direct and remove_phrase_match:
        target_frag = remove_phrase_match.group(1).strip()
        target_scope = (remove_phrase_match.group(2) or "").lower()
        target_frag_clean = re.sub(r"^(?:the|my|this|that)\s+", "", target_frag, flags=re.I).strip()

        matching_skills = [s for s in next_skills if skill_in_text(s, target_frag_clean)]
        if matching_skills or "skill" in prompt_low:
            if "not related" in prompt_low or "unrelated" in prompt_low or "relevant" in prompt_low or "prioritize" in prompt_low:
                job_skill_set = {s.lower() for s in job_skills}
                keep_set = job_skill_set if job_skill_set else {s.lower() for s in next_skills[:8]}
                removed_added = [s for s in next_added if s.lower() not in keep_set]
                next_skills = [s for s in next_skills if s.lower() in keep_set] or next_skills[:8]
                next_added = [s for s in next_added if s.lower() not in keep_set]
                for rm in removed_added:
                    esc = re.escape(rm)
                    next_raw = re.sub(rf",\s*{esc}", "", next_raw, flags=re.I)
                    next_raw = re.sub(rf"{esc},\s*", "", next_raw, flags=re.I)
                if next_layout and removed_added:
                    next_layout = _sync_added_skills_in_layout(next_layout, {s.lower() for s in next_added})
                notes.append("Prioritized job-relevant skills and cleaned unrelated additions.")
                handled_direct = True
            elif matching_skills:
                rm_set = {s.lower() for s in matching_skills}
                next_skills = [s for s in next_skills if s.lower() not in rm_set]
                next_added = [s for s in next_added if s.lower() not in rm_set]
                for rm in matching_skills:
                    esc = re.escape(rm)
                    next_raw = re.sub(rf",\s*{esc}", "", next_raw, flags=re.I)
                    next_raw = re.sub(rf"{esc},\s*", "", next_raw, flags=re.I)
                if next_layout:
                    next_layout = _sync_added_skills_in_layout(next_layout, {s.lower() for s in next_added})
                notes.append(f"Removed {', '.join(matching_skills)} from skills.")
                handled_direct = True
        elif target_frag_clean:
            if ("summary" in target_scope or mentions_summary) and re.search(re.escape(target_frag_clean), full_summary, re.I):
                cleaned_sum = re.sub(rf"\b{re.escape(target_frag_clean)}[.,;:\s]*", "", full_summary, flags=re.I)
                cleaned_sum = re.sub(r"\s{2,}", " ", cleaned_sum).strip(" ,;")
                if cleaned_sum and not cleaned_sum.endswith((".", "!", "?")):
                    cleaned_sum += "."
                next_summary = cleaned_sum
                next_raw, next_layout = _replace_summary_in_raw_and_layout(next_raw, next_layout, next_summary)
                notes.append(f"Removed '{target_frag_clean}' from your Professional Summary.")
                handled_direct = True
            elif re.search(re.escape(target_frag_clean), next_raw, re.I):
                next_raw = re.sub(
                    rf"[^\n]*{re.escape(target_frag_clean)}[^\n]*\n?",
                    lambda m: re.sub(rf",?\s*{re.escape(target_frag_clean)},?", "", m.group(0), flags=re.I),
                    next_raw,
                    flags=re.I,
                )
                if re.search(re.escape(target_frag_clean), next_summary, re.I):
                    next_summary = re.sub(rf"\b{re.escape(target_frag_clean)}[.,;:\s]*", "", next_summary, flags=re.I).strip()
                if next_layout:
                    next_layout, _ = _replace_text_globally_in_layout(next_layout, target_frag_clean, "")
                notes.append(f"Removed '{target_frag_clean}' from your resume.")
                handled_direct = True

    # 0D. Direct insertion into Summary ("add <X> to summary", "mention <X> in summary")
    if not handled_direct and mentions_summary and re.search(r"\b(add|include|mention|append)\b", prompt_low):
        ins_match = re.search(
            r"\b(?:add|include|mention|append)\s+[\"']?(.+?)[\"']?(?:\s+(?:to|in|into)\s+(?:the\s+|my\s+)?(?:pro[f]{1,2}[aei][ct]{1,2}[aiou]{0,3}nal\s+)?(?:summ[aeu]r[yi]|profile))?\.?$",
            clean_prompt,
            re.IGNORECASE,
        )
        addition = ins_match.group(1).strip() if ins_match else ""
        addition = re.sub(r"\s+(?:to|in|into)\s+(?:the\s+|my\s+)?(?:pro[f]{1,2}[aei][ct]{1,2}[aiou]{0,3}nal\s+)?(?:summ[aeu]r[yi]|profile)$", "", addition, flags=re.I).strip()
        if addition:
            base = full_summary.strip().rstrip(".")
            if not base:
                next_summary = addition if addition.endswith((".", "!", "?")) else f"{addition}."
            elif len(addition.split()) <= 5 and not addition.endswith("."):
                next_summary = f"{base}. Experienced with {addition}."
            else:
                next_summary = f"{base}. {addition.rstrip('.')}."
            next_raw, next_layout = _replace_summary_in_raw_and_layout(next_raw, next_layout, next_summary)
            notes.append(f"Added '{addition}' into your Professional Summary.")
            handled_direct = True

    mentions_add_skill = bool(re.search(r"\b(add|include)\b", prompt_low)) and not mentions_summary
    mentions_remove_skill = bool(re.search(r"\b(remove|delete|drop|filter|prioritize)\b", prompt_low)) and (
        "skill" in prompt_low or any(skill_in_text(s, clean_prompt) for s in next_skills)
    )

    # 1. Summary rewrites / length / bullet format / focus control
    if not handled_direct and (
        mentions_summary or (line_target is not None and not mentions_bullets) or (mentions_shorten and not mentions_bullets)
    ):
        # If user asked for more lines than current condensed summary has, draw from orig_summary_full so expansion works!
        source_sum = (
            orig_summary_full
            if len(orig_summary_full) > len(full_summary) and (line_target is None or line_target >= 3)
            else full_summary
        )
        if "bullet" in prompt_low or "point" in prompt_low:
            sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", source_sum) if s.strip()]
            bullet_sum = "\n".join(f"• {s}" for s in sents[:4])
            next_summary = " ".join(sents[:4])
            next_raw, next_layout = _replace_summary_in_raw_and_layout(next_raw, next_layout, bullet_sum)
            notes.append("Formatted your Professional Summary into clean bullet points.")
        elif line_target is not None or mentions_shorten:
            target_n = line_target or 2
            next_summary = _condense_summary_to_lines(source_sum, target_lines=target_n)
            next_raw, next_layout = _replace_summary_in_raw_and_layout(next_raw, next_layout, next_summary)
            notes.append(
                f"Condensed your Professional Summary to {target_n} clean line{'s' if target_n != 1 else ''} ({len(next_summary)} characters)."
            )
        else:
            # Handle natural focus / tailor / rewrite prompts cleanly
            focus_match = re.search(r"\b(?:focus(?:ing)? on|highlight(?:ing)?|tailor(?:ed)? (?:for|to)|for|as)\s+(.+)$", clean_prompt, flags=re.I)
            focus_topic = (
                re.sub(r"\b(?:in\s+)?(?:the\s+|my\s+)?(?:professional\s+)?(?:summ[ae]ry|summery)\b", "", focus_match.group(1), flags=re.I).strip(" .,-")
                if focus_match
                else ""
            )
            role_label = focus_topic or job_title or "the target role"
            cleaned = re.sub(r"\b(results-driven|effectively|hands-on|additionally|very)\s+", "", source_sum, flags=re.I).strip()
            matched_job_skills = [sk for sk in next_skills if sk.lower() in {j.lower() for j in job_skills}][:4]
            if focus_topic:
                if matched_job_skills:
                    next_summary = f"{cleaned.rstrip('.')} Focusing on {focus_topic} with hands-on strengths in {', '.join(matched_job_skills)}."
                else:
                    next_summary = f"{cleaned.rstrip('.')} Tailored with emphasis on {focus_topic}."
            elif matched_job_skills and not all(sk.lower() in cleaned.lower() for sk in matched_job_skills):
                next_summary = f"{cleaned.rstrip('.')} Aligned for {role_label} with verified skills in {', '.join(matched_job_skills)}."
            elif role_label.lower() not in cleaned.lower() and job_title:
                next_summary = f"{cleaned.rstrip('.')} Targeting {role_label}."
            else:
                next_summary = cleaned
            next_raw, next_layout = _replace_summary_in_raw_and_layout(next_raw, next_layout, next_summary)
            notes.append(f"Rewrote your Professional Summary focusing on {role_label}.")

    # 2. Bullets / Experience / Projects enhancements
    if not handled_direct and mentions_bullets and not mentions_remove_skill:
        old_bullets = list(next_bullets)
        updated_bullets: List[str] = []
        for idx, b in enumerate(next_bullets):
            clean = b.strip()
            if not clean:
                updated_bullets.append(clean)
                continue
            if "action verb" in prompt_low or "stronger" in prompt_low or "rewrite" in prompt_low:
                verb = ACTION_VERBS[(idx + 2) % len(ACTION_VERBS)]
                words = clean.split()
                if words:
                    first_low = words[0].rstrip(",.;:").lower()
                    if any(clean.lower().startswith(w) for w in WEAK_OPENERS):
                        # Remove whole weak opener ("worked on", "helped with", ...)
                        for w in WEAK_OPENERS:
                            if clean.lower().startswith(w):
                                rest = clean[len(w):].strip()
                                clean = f"{verb} {rest}"
                                break
                    elif first_low in EXISTING_RESUME_VERBS:
                        # Replace existing past-tense verb only if not creating duplicate verb phrasing
                        rest = " ".join(words[1:])
                        clean = f"{verb} {rest}" if rest else clean
                    else:
                        clean = f"{verb} {clean[0].lower() + clean[1:]}" if len(clean) > 1 else clean
            if "short" in prompt_low or "concise" in prompt_low or "trim" in prompt_low or line_target == 1:
                clauses = re.split(r"[;,]\s+", clean)
                if len(clauses) > 1 and len(clauses[0]) >= 30:
                    clean = clauses[0].rstrip(".") + "."
            if ("quantif" in prompt_low or "impact" in prompt_low or "metric" in prompt_low) and "%" not in clean and "improving model reliability" not in clean.lower():
                clean = f"{clean.rstrip('.')}, improving reliability and end-to-end delivery speed."
            updated_bullets.append(clean)
        next_bullets = updated_bullets
        next_raw, next_layout = _replace_bullets_in_raw_and_layout(
            next_raw, next_layout, old_bullets, next_bullets
        )
        notes.append("Upgraded bullets cleanly across your resume and preview.")

    # 3. Skills add / remove / prioritize (also handles "add missing/suggested skills")
    if not handled_direct and mentions_remove_skill:
        if "not related" in prompt_low or "unrelated" in prompt_low or "relevant" in prompt_low or "prioritize" in prompt_low:
            job_skill_set = {s.lower() for s in job_skills}
            keep_set = job_skill_set if job_skill_set else {s.lower() for s in next_skills[:8]}
            removed_added = [s for s in next_added if s.lower() not in keep_set]
            next_skills = [s for s in next_skills if s.lower() in keep_set] or next_skills[:8]
            next_added = [s for s in next_added if s.lower() in keep_set]
            for rm in removed_added:
                esc = re.escape(rm)
                next_raw = re.sub(rf",\s*{esc}", "", next_raw, flags=re.I)
                next_raw = re.sub(rf"{esc},\s*", "", next_raw, flags=re.I)
            if next_layout and removed_added:
                keep_added_set = {s.lower() for s in next_added}
                next_layout = _sync_added_skills_in_layout(next_layout, keep_added_set)
            notes.append("Prioritized job-relevant skills and cleaned unrelated additions.")
        else:
            removed_any = [s for s in next_skills if skill_in_text(s, clean_prompt)]
            if removed_any:
                rm_set = {s.lower() for s in removed_any}
                next_skills = [s for s in next_skills if s.lower() not in rm_set]
                next_added = [s for s in next_added if s.lower() not in rm_set]
                for rm in removed_any:
                    esc = re.escape(rm)
                    next_raw = re.sub(rf",\s*{esc}", "", next_raw, flags=re.I)
                    next_raw = re.sub(rf"{esc},\s*", "", next_raw, flags=re.I)
                if next_layout:
                    next_layout = _sync_added_skills_in_layout(next_layout, {s.lower() for s in next_added})
                notes.append(f"Removed {', '.join(removed_any)} from skills.")
    elif not handled_direct and (mentions_add_skill or re.search(r"\b(suggest|missing|recommend)\b.*\bskill", prompt_low)):
        if re.search(r"\b(missing|suggest|recommend|job|target|relevant)\b", prompt_low):
            candidate_adds = [
                sk for sk in job_skills
                if sk.strip() and not skill_in_text(sk, next_raw)
            ]
        else:
            after_add = re.split(r"\b(?:add|include)\b", clean_prompt, maxsplit=1, flags=re.I)[1]
            after_add = re.split(r"\b(?:to|in|into)\s+(?:my\s+)?(?:skills|resume)\b", after_add, maxsplit=1, flags=re.I)[0]
            candidate_adds = [
                x.strip(" .,:;?!\"'")
                for x in re.split(r"[,&/]|\band\b", after_add)
                if 2 <= len(x.strip(" .,:;?!\"'")) <= 32
                and x.strip(" .,:;?!\"'").lower() not in {"skills", "skill", "my skills", "resume"}
            ]
        actually_added: List[str] = []
        for sk in candidate_adds:
            if sk.lower() not in {x.lower() for x in next_skills}:
                next_skills.append(sk)
            if sk.lower() not in {x.lower() for x in next_added} and not skill_in_text(sk, next_raw):
                next_added.append(sk)
                actually_added.append(sk)
        if actually_added:
            next_raw = _insert_skills_into_raw_text(next_raw, actually_added, placement="inline")
            if next_layout:
                next_layout = _insert_skills_into_layout(next_layout, actually_added, placement="inline")
            notes.append(f"Inserted {', '.join(actually_added)} cleanly into your Skills section.")
        else:
            notes.append("All requested job skills are already present in your resume.")

    # 4. Headline update
    if not handled_direct and mentions_headline:
        to_match = re.search(r"\b(?:to|as|into)\s+[\"']?([^\"'\n]{3,70})[\"']?$", clean_prompt, flags=re.I)
        target_hl = (to_match.group(1).strip() if to_match else "") or (job_title or "")
        if target_hl:
            next_raw, next_layout = _replace_headline_in_raw_and_layout(
                next_raw, next_layout, headline or "", target_hl
            )
            next_headline = target_hl
            notes.append(f"Updated header job title to '{target_hl}'.")

    # 5. Honest no-op fallback — never silently overwrite or truncate the user's summary on unrecognized input
    changed = True
    if not notes:
        changed = False
        notes.append(
            "No resume changes were made because that command wasn't recognized. "
            "Try instructions like 'Change summary to 2 lines', 'Replace X with Y', "
            "'Remove X from summary', 'Add Docker, Kubernetes', or edit text directly in Skills & Text."
        )
    elif notes == ["All requested job skills are already present in your resume."]:
        changed = False

    return {
        "tailored_summary": next_summary,
        "tailored_skills": next_skills,
        "added_skills": next_added,
        "customized_bullets": next_bullets,
        "tailored_raw_text": next_raw,
        "layout_rows": next_layout,
        "headline": next_headline or headline,
        "assistant_note": " ".join(notes),
        "changed": changed,
    }


async def _get_owned_customized_resume(
    db: AsyncSession,
    cust_id: str,
    current_user: User,
) -> Tuple[CustomizedResume, Profile]:
    """Resolve a CustomizedResume owned by current_user via Resume -> Profile join."""
    try:
        cust_uuid = uuid.UUID(cust_id)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid customization ID.")

    res = await db.execute(
        select(CustomizedResume, Profile)
        .join(Resume, CustomizedResume.resume_id == Resume.resume_id)
        .join(Profile, Resume.profile_id == Profile.profile_id)
        .where(
            CustomizedResume.cust_id == cust_uuid,
            Profile.user_id == current_user.user_id,
        )
    )
    row = res.first()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customized resume not found.")
    return row[0], row[1]


@router.post("/customized/{cust_id}/tweak")
async def tweak_customized_resume(
    cust_id: str,
    payload: TweakRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Apply an in-session AI Rewrite refinement to summary, skills, bullets, raw text, and layout rows."""
    cust, _ = await _get_owned_customized_resume(db, cust_id, current_user)

    non_edit_note = _classify_non_edit_tweak_prompt(
        payload.prompt, payload.job_title, list(payload.skills), list(payload.job_skills)
    )
    if non_edit_note is not None:
        return standard_success_response(
            {
                "cust_id": str(cust.cust_id),
                "tailored_summary": payload.summary,
                "tailored_skills": list(payload.skills),
                "added_skills": list(payload.added_skills or cust.added_skills or []),
                "customized_bullets": list(payload.bullets),
                "tailored_raw_text": payload.raw_text,
                "layout_rows": list(payload.layout_rows),
                "headline": payload.headline,
                "assistant_note": non_edit_note,
                "changed": False,
            }
        )

    updated = _apply_custom_tweak_logic(
        prompt=payload.prompt,
        summary=payload.summary,
        skills=list(payload.skills),
        bullets=list(payload.bullets),
        added_skills=list(payload.added_skills or cust.added_skills or []),
        job_title=payload.job_title,
        job_skills=list(payload.job_skills),
        raw_text=payload.raw_text,
        layout_rows=list(payload.layout_rows),
        headline=payload.headline,
        original_summary=payload.original_summary,
        original_raw_text=payload.original_raw_text,
    )

    # Use live LLM only for open-ended edit instructions that deterministic rules couldn't apply
    if not updated.get("changed", False):
        llm_out = await _try_llm_tweak(
            prompt=payload.prompt,
            summary=_extract_summary_from_layout_or_raw(payload.raw_text, payload.layout_rows, payload.summary),
            skills=list(payload.skills),
            bullets=list(payload.bullets),
            job_title=payload.job_title,
            job_skills=list(payload.job_skills),
        )
        if llm_out:
            raw_sum = llm_out.get("tailored_summary")
            next_summary = (raw_sum if isinstance(raw_sum, str) and raw_sum.strip() else payload.summary).strip()
            raw_sk = llm_out.get("tailored_skills")
            next_skills = (
                [str(x).strip() for x in raw_sk if isinstance(x, (str, int, float)) and str(x).strip()]
                if isinstance(raw_sk, list)
                else list(payload.skills)
            )
            raw_bul = llm_out.get("customized_bullets")
            next_bullets = (
                [str(x).strip() for x in raw_bul if isinstance(x, (str, int, float)) and str(x).strip()]
                if isinstance(raw_bul, list)
                else list(payload.bullets)
            )
            raw_hl = llm_out.get("headline")
            next_headline = raw_hl.strip() if isinstance(raw_hl, str) and raw_hl.strip() else payload.headline
            next_raw = payload.raw_text or ""
            next_layout = [dict(r) for r in payload.layout_rows] if payload.layout_rows else []
            if next_summary:
                next_raw, next_layout = _replace_summary_in_raw_and_layout(next_raw, next_layout, next_summary)
            if next_bullets != payload.bullets:
                next_raw, next_layout = _replace_bullets_in_raw_and_layout(
                    next_raw, next_layout, payload.bullets, next_bullets
                )
            if next_headline and next_headline != payload.headline:
                next_raw, next_layout = _replace_headline_in_raw_and_layout(
                    next_raw, next_layout, payload.headline or "", str(next_headline)
                )
            updated = {
                "tailored_summary": next_summary,
                "tailored_skills": next_skills,
                "added_skills": list(payload.added_skills or cust.added_skills or []),
                "customized_bullets": next_bullets,
                "tailored_raw_text": next_raw,
                "layout_rows": next_layout,
                "headline": next_headline,
                "assistant_note": str(llm_out.get("assistant_note") or "Updated resume using AI Rewrite."),
                "changed": True,
            }

    if updated.get("changed", True):
        cust.customized_bullets = updated["customized_bullets"]
        cust.added_skills = updated["added_skills"]
        await db.commit()

    score_payload: Dict[str, float] = {}
    (
        s_profile,
        s_resume,
        s_job_title,
        s_job_desc,
        s_job_loc,
        s_job_remote,
        s_job_yoe,
    ) = await _load_cust_scoring_context(db, current_user, cust)
    if s_resume is not None:
        b_score, a_score = _compute_truthful_custom_scores(
            profile=s_profile,
            resume=s_resume,
            tailored_raw_text=updated["tailored_raw_text"],
            tailored_skills=updated["tailored_skills"],
            tailored_bullets=updated["customized_bullets"],
            job_title=s_job_title or payload.job_title,
            job_description=s_job_desc,
            job_location=s_job_loc,
            job_is_remote=s_job_remote,
            job_min_yoe=s_job_yoe,
            original_raw_text=payload.original_raw_text or None,
        )
        score_payload = {"before_score": b_score, "after_score": a_score}

    return standard_success_response(
        {
            "cust_id": str(cust.cust_id),
            "tailored_summary": updated["tailored_summary"],
            "tailored_skills": updated["tailored_skills"],
            "added_skills": updated["added_skills"],
            "customized_bullets": updated["customized_bullets"],
            "tailored_raw_text": updated["tailored_raw_text"],
            "layout_rows": updated["layout_rows"],
            "headline": updated["headline"],
            "assistant_note": updated["assistant_note"],
            **score_payload,
            "changed": bool(updated.get("changed", True)),
        }
    )


@router.post("/customized/{cust_id}/rescore")
async def rescore_customized_resume(
    cust_id: str,
    payload: RescoreRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Compute real before/after match scores for live edits inside the customizer."""
    cust, _ = await _get_owned_customized_resume(db, cust_id, current_user)

    (
        s_profile,
        s_resume,
        s_job_title,
        s_job_desc,
        s_job_loc,
        s_job_remote,
        s_job_yoe,
    ) = await _load_cust_scoring_context(db, current_user, cust)
    if s_resume is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Base resume not found.")

    before_score, after_score = _compute_truthful_custom_scores(
        profile=s_profile,
        resume=s_resume,
        tailored_raw_text=payload.raw_text,
        tailored_skills=list(payload.skills),
        tailored_bullets=list(payload.bullets),
        job_title=s_job_title or payload.job_title,
        job_description=s_job_desc,
        job_location=s_job_loc,
        job_is_remote=s_job_remote,
        job_min_yoe=s_job_yoe,
    )
    return standard_success_response({"before_score": before_score, "after_score": after_score})


def _render_docx_response(
    cust_id: str,
    candidate_name: str,
    headline: str,
    contact_line: str,
    summary: str,
    skills: List[str],
    bullets: List[str],
    projects: List[Dict[str, Any]],
    education: List[str],
    filename: Optional[str] = None,
) -> StreamingResponse:
    doc = Document()
    title_p = doc.add_heading(candidate_name or "Tailored ATS Resume", level=0)
    if headline:
        sub_p = doc.add_paragraph(headline)
        sub_p.runs[0].bold = True
    if contact_line:
        c_p = doc.add_paragraph(contact_line)
        c_p.runs[0].font.size = Pt(9.5)

    if summary:
        doc.add_heading("PROFESSIONAL SUMMARY", level=2)
        doc.add_paragraph(summary)

    if skills:
        doc.add_heading("CORE SKILLS", level=2)
        doc.add_paragraph(", ".join(skills))

    if bullets:
        doc.add_heading("WORK EXPERIENCE & ALIGNED HIGHLIGHTS", level=2)
        for b in bullets:
            doc.add_paragraph(str(b), style="List Bullet")

    if projects:
        doc.add_heading("PROJECTS", level=2)
        for proj in projects:
            p_title = proj.get("title") or "Project"
            p_desc = proj.get("description") or ""
            p_para = doc.add_paragraph()
            run = p_para.add_run(f"{p_title}: ")
            run.bold = True
            p_para.add_run(p_desc)

    if education:
        doc.add_heading("EDUCATION", level=2)
        for ed in education:
            doc.add_paragraph(str(ed))

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", (filename or f"job360_tailored_{cust_id[:8]}").strip())
    if not safe_name.lower().endswith(".docx"):
        safe_name += ".docx"
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f"attachment; filename={safe_name}"},
    )


@router.get("/customized/{cust_id}/download")
async def download_customized_resume(
    cust_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Stream downloadable ATS-formatted DOCX of the customized resume."""
    cust, owner_profile = await _get_owned_customized_resume(db, cust_id, current_user)

    r_res = await db.execute(
        select(Resume).where(
            Resume.resume_id == cust.resume_id,
            Resume.profile_id == owner_profile.profile_id,
        )
    )
    orig_resume = r_res.scalar_one_or_none()
    if orig_resume:
        resolved_path = _resolve_resume_path(orig_resume.file_url)
        raw_text = orig_resume.raw_text or ""
        layout_rows: List[Dict[str, Any]] = []
        if resolved_path and resolved_path.suffix.lower() == ".pdf":
            try:
                sorted_txt, layout_rows = _extract_pdf_visual_layout(resolved_path)
                if sorted_txt.strip():
                    raw_text = sorted_txt
            except Exception:
                layout_rows = []
        added = list(cust.added_skills or [])
        return _render_preserved_raw_docx(
            cust_id=cust_id,
            raw_text=_insert_skills_into_raw_text(raw_text, added),
            source_docx_path=orig_resume.file_url,
            added_skills=added,
            layout_rows=_insert_skills_into_layout(layout_rows, added) if layout_rows else None,
        )

    return _render_docx_response(
        cust_id=cust_id,
        candidate_name="Tailored ATS Resume",
        headline="",
        contact_line=current_user.email,
        summary="",
        skills=list(cust.added_skills or []),
        bullets=[str(b) for b in (cust.customized_bullets or [])],
        projects=[],
        education=[],
    )


def _group_paragraph_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Merge consecutive wrapped paragraph or bullet lines while preserving headers, short standalone lines, and bold titles."""
    merged: List[Dict[str, Any]] = []
    bullet_chars = ("•", "-", "*", "▪", "●", "–", "◦", "‣")
    for idx, row in enumerate(rows):
        prev = merged[-1] if merged else None
        spans = row.get("spans") or []
        row_text = "".join(sp.get("text", "") for sp in spans).strip()
        starts_bullet = bool(row_text and row_text[0] in bullet_chars)
        starts_bold_label = bool(spans and spans[0].get("bold") and ":" in spans[0].get("text", ""))

        prev_spans = prev.get("spans", []) if prev else []
        prev_text = "".join(sp.get("text", "") for sp in prev_spans).strip()
        prev_starts_bullet = bool(prev_text and prev_text[0] in bullet_chars)
        prev_size = _safe_css_pt(prev_spans[0].get("size", 9.5), 9.5, 5.0, 48.0) if prev_spans else 9.5
        cur_size = _safe_css_pt(spans[0].get("size", 9.5), 9.5, 5.0, 48.0) if spans else 9.5
        prev_all_bold = bool(prev_spans) and all(sp.get("bold") for sp in prev_spans)
        cur_all_bold = bool(spans) and all(sp.get("bold") for sp in spans)
        prev_is_contact = bool("@" in prev_text or "http" in prev_text.lower() or "linkedin" in prev_text.lower())
        cur_is_contact = bool("@" in row_text or "http" in row_text.lower() or ("|" in row_text and len(row_text) < 90))
        prev_is_short_standalone = len(prev_text) < 52 and not prev_starts_bullet and ":" not in prev_text

        prev_ind = _safe_css_pt(prev.get("indent", 0.0), 0.0, 0.0, 120.0) if prev else 0.0
        cur_ind = _safe_css_pt(row.get("indent", 0.0), 0.0, 0.0, 120.0)
        indent_ok = (
            (prev_ind - 2.0 <= cur_ind <= prev_ind + 28.0)
            if prev_starts_bullet
            else abs(prev_ind - cur_ind) <= 4.0
        )

        can_merge = (
            prev is not None
            and not prev.get("is_heading")
            and not row.get("is_heading")
            and prev.get("align") == "left"
            and row.get("align") == "left"
            and abs(prev_size - cur_size) <= 0.6
            and not (prev_all_bold and not cur_all_bold and ":" not in prev_text)
            and not (not prev_all_bold and cur_all_bold)
            and not prev_is_contact
            and not cur_is_contact
            and not prev_is_short_standalone
            and indent_ok
            and _safe_css_pt(row.get("gap_top", 0.0), 0.0, 0.0, 24.0) <= 4.8
            and not starts_bullet
            and not starts_bold_label
        )
        if can_merge and prev is not None:
            prev["spans"] = [*prev_spans, {"text": " ", "bold": False, "italic": False, "size": prev_size}, *spans]
        else:
            merged.append(dict(row))
    return merged


def _hex_to_rgb(hex_str: Optional[str]) -> Optional[RGBColor]:
    if not hex_str or not hex_str.startswith("#") or len(hex_str) != 7:
        return None
    try:
        return RGBColor(int(hex_str[1:3], 16), int(hex_str[3:5], 16), int(hex_str[5:7], 16))
    except ValueError:
        return None


def _add_bottom_border(paragraph, color_hex: str = "1F3A5F") -> None:
    safe_hex = _safe_css_color(color_hex).lstrip("#").upper()
    p_pr = paragraph._p.get_or_add_pPr()
    p_bdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "6")
    bottom.set(qn("w:space"), "2")
    bottom.set(qn("w:color"), safe_hex)
    p_bdr.append(bottom)
    p_pr.append(p_bdr)


def _append_spans_to_paragraph(paragraph, spans: List[Dict[str, Any]]) -> None:
    for sp in spans:
        run = paragraph.add_run(str(sp.get("text", "")))
        run.bold = bool(sp.get("bold"))
        run.italic = bool(sp.get("italic"))
        if sp.get("size") is not None:
            safe_size = _safe_css_pt(sp.get("size"), 9.5, min_val=5.0, max_val=48.0)
            if safe_size:
                run.font.size = Pt(safe_size)
        rgb = _hex_to_rgb(sp.get("color"))
        if rgb:
            run.font.color.rgb = rgb


def _render_preserved_raw_docx(
    cust_id: str,
    raw_text: str,
    source_docx_path: Optional[str] = None,
    added_skills: Optional[List[str]] = None,
    layout_rows: Optional[List[Dict[str, Any]]] = None,
    filename: Optional[str] = None,
) -> StreamingResponse:
    """Export the candidate's full preserved resume (reusing original DOCX or layout_rows)."""
    from app.common.validators import UPLOAD_ROOT

    safe_docx: Optional[Path] = None
    if source_docx_path and source_docx_path.lower().endswith(".docx"):
        cand = Path(source_docx_path)
        if not cand.is_absolute():
            cand = (Path.cwd() / source_docx_path.lstrip("/\\")).resolve()
        else:
            cand = cand.resolve()
        if cand.is_relative_to(UPLOAD_ROOT.resolve()) and cand.exists():
            safe_docx = cand
    if safe_docx is not None:
        doc = Document(str(safe_docx))
        if added_skills:
            inserted = False
            for idx, para in enumerate(doc.paragraphs):
                if para.text.strip().rstrip(":").lower() in SKILLS_HEADINGS:
                    target_idx = idx + 1 if idx + 1 < len(doc.paragraphs) else idx
                    doc.paragraphs[target_idx].add_run(f"\nTarget Role Skills: {', '.join(added_skills)}")
                    inserted = True
                    break
            if not inserted:
                doc.add_heading("ADDITIONAL RELEVANT SKILLS", level=2)
                doc.add_paragraph(", ".join(added_skills))
    elif layout_rows:
        doc = Document()
        for sec in doc.sections:
            sec.top_margin = Inches(0.45)
            sec.bottom_margin = Inches(0.45)
            sec.left_margin = Inches(0.55)
            sec.right_margin = Inches(0.55)
        for row in _group_paragraph_rows(layout_rows):
            p = doc.add_paragraph()
            safe_gap = _safe_css_pt(row.get("gap_top", 1.5), 1.5, min_val=0.0, max_val=24.0) or 1.5
            p.paragraph_format.space_before = Pt(min(6.0, safe_gap * 0.6))
            p.paragraph_format.space_after = Pt(1.5)
            align = row.get("align", "left")
            if row.get("is_heading"):
                p.paragraph_format.space_before = Pt(7)
                p.paragraph_format.space_after = Pt(2)
                color_hex = "#1f3a5f"
                if row.get("spans") and row["spans"][0].get("color"):
                    color_hex = row["spans"][0]["color"]
                _add_bottom_border(p, color_hex)
                _append_spans_to_paragraph(p, row.get("spans", []))
            elif align == "center":
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                _append_spans_to_paragraph(p, row.get("spans", []))
            elif align == "split":
                p.paragraph_format.tab_stops.add_tab_stop(Inches(7.1), WD_TAB_ALIGNMENT.RIGHT)
                _append_spans_to_paragraph(p, row.get("spans", []))
                p.add_run("\t")
                _append_spans_to_paragraph(p, row.get("right_spans", []))
            else:
                indent_pt = _safe_css_pt(row.get("indent", 0.0), 0.0, min_val=0.0, max_val=120.0) or 0.0
                if indent_pt > 2:
                    p.paragraph_format.left_indent = Pt(indent_pt)
                _append_spans_to_paragraph(p, row.get("spans", []))
    else:
        doc = Document()
        lines = [l.rstrip() for l in raw_text.splitlines()]
        for i, line in enumerate(lines):
            stripped = line.strip()
            if not stripped:
                continue
            norm = stripped.rstrip(":").lower()
            if i == 0 and len(stripped.split()) <= 6:
                doc.add_heading(stripped, level=0)
            elif norm in SECTION_HEADINGS or (stripped.isupper() and len(stripped) <= 45):
                doc.add_heading(stripped, level=2)
            elif stripped[0] in "•-*▪●–◦‣":
                doc.add_paragraph(stripped.lstrip("•-*▪●–◦‣ ").strip(), style="List Bullet")
            else:
                doc.add_paragraph(stripped)

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", (filename or f"job360_tailored_{cust_id[:8]}").strip())
    if not safe_name.lower().endswith(".docx"):
        safe_name += ".docx"
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f"attachment; filename={safe_name}"},
    )


_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{3,8}$")


def _safe_css_color(value: Any, default: str = "#000000") -> str:
    raw = str(value or "").strip()
    return raw if _HEX_COLOR_RE.fullmatch(raw) else default


def _safe_css_pt(value: Any, default: float, min_val: float = 0.0, max_val: float = 72.0) -> Optional[float]:
    try:
        num = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(num):
        return default
    return max(min_val, min(max_val, num))


def _spans_to_html(spans: List[Dict[str, Any]]) -> str:
    parts: List[str] = []
    for sp in spans:
        txt = html.escape(str(sp.get("text", "")))
        style_bits = []
        if sp.get("size") is not None:
            safe_size = _safe_css_pt(sp.get("size"), 9.5, min_val=5.0, max_val=48.0)
            style_bits.append(f"font-size:{safe_size:.1f}pt")
        if sp.get("color"):
            style_bits.append(f"color:{_safe_css_color(sp.get('color'))}")
        if sp.get("bold"):
            style_bits.append("font-weight:bold")
        if sp.get("italic"):
            style_bits.append("font-style:italic")
        parts.append(f'<span style="{";".join(style_bits)}">{txt}</span>')
    return "".join(parts)


def _render_layout_pdf_response(
    cust_id: str,
    layout_rows: List[Dict[str, Any]],
    raw_text: str,
    filename: Optional[str] = None,
) -> StreamingResponse:
    """Render a layout-faithful PDF matching the candidate's original font, alignment, and headings."""
    dom_font = _detect_dominant_font_family(layout_rows) if layout_rows else "sans"
    css_font = (
        '"Times New Roman", Georgia, Times, serif'
        if dom_font == "serif"
        else '"Courier New", monospace'
        if dom_font == "mono"
        else "Helvetica, Arial, sans-serif"
    )
    body_html_parts: List[str] = []
    if layout_rows:
        for row in _group_paragraph_rows(layout_rows):
            align = row.get("align", "left")
            indent = _safe_css_pt(row.get("indent", 0.0), 0.0, min_val=0.0, max_val=120.0) or 0.0
            gap = min(8.0, _safe_css_pt(row.get("gap_top", 2.0), 2.0, min_val=0.0, max_val=24.0) or 2.0)
            left_html = _spans_to_html(row.get("spans", []))

            if row.get("is_heading"):
                color = "#000000"
                if row.get("spans") and row["spans"][0].get("color"):
                    color = _safe_css_color(row["spans"][0]["color"])
                body_html_parts.append(
                    f'<div style="margin-top:{max(6.0, gap)}pt;margin-bottom:3pt;padding-bottom:2pt;border-bottom:1.5px double {color};">{left_html}</div>'
                )
            elif align == "center":
                body_html_parts.append(
                    f'<div style="text-align:center;margin-top:{gap * 0.6:.1f}pt;margin-bottom:1pt;">{left_html}</div>'
                )
            elif align == "split":
                right_html = _spans_to_html(row.get("right_spans", []))
                body_html_parts.append(
                    f'<table style="width:100%;border-collapse:collapse;margin-top:{gap * 0.5:.1f}pt;margin-left:{indent:.1f}pt;">'
                    f'<tr><td style="padding:0;text-align:left;">{left_html}</td>'
                    f'<td style="padding:0;text-align:right;white-space:nowrap;">{right_html}</td></tr></table>'
                )
            else:
                body_html_parts.append(
                    f'<div style="margin-top:{gap * 0.45:.1f}pt;margin-left:{indent:.1f}pt;line-height:1.28;">{left_html}</div>'
                )
    else:
        for line in raw_text.splitlines():
            escaped = html.escape(line.strip())
            if not escaped:
                continue
            body_html_parts.append(f'<div style="margin-bottom:3pt;font-size:9.5pt;">{escaped}</div>')

    full_html = f"""
    <html>
      <body style="font-family: {css_font}; color: #000000; margin: 0; padding: 0;">
        {"".join(body_html_parts)}
      </body>
    </html>
    """
    story = pymupdf.Story(html=full_html)
    mediabox = pymupdf.paper_rect("a4")
    where = mediabox + (34, 28, -34, -28)
    buf = io.BytesIO()
    writer = pymupdf.DocumentWriter(buf)
    try:
        more = True
        page_count = 0
        while more and page_count < 20:
            dev = writer.begin_page(mediabox)
            more, _ = story.place(where)
            story.draw(dev, None)
            writer.end_page()
            page_count += 1
    finally:
        writer.close()
    buf.seek(0)

    safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", (filename or f"job360_tailored_{cust_id[:8]}").strip())
    if not safe_name.lower().endswith(".pdf"):
        safe_name += ".pdf"
    return StreamingResponse(
        buf,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={safe_name}"},
    )


@router.post("/customized/{cust_id}/download-pdf")
async def download_preserved_pdf(
    cust_id: str,
    payload: DownloadCustomizedRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Stream downloadable layout-preserving PDF of the candidate's resume with added skills."""
    cust, _ = await _get_owned_customized_resume(db, cust_id, current_user)
    _ = cust

    return _render_layout_pdf_response(
        cust_id=cust_id,
        layout_rows=payload.layout_rows,
        raw_text=payload.raw_text or "",
        filename=payload.filename,
    )


@router.post("/customized/{cust_id}/download")
async def download_edited_customized_resume(
    cust_id: str,
    payload: DownloadCustomizedRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Stream downloadable ATS-formatted DOCX reflecting the user's preserved resume + added skills."""
    cust, owner_profile = await _get_owned_customized_resume(db, cust_id, current_user)

    if payload.raw_text and payload.raw_text.strip():
        r_res = await db.execute(
            select(Resume).where(
                Resume.resume_id == cust.resume_id,
                Resume.profile_id == owner_profile.profile_id,
            )
        )
        orig_resume = r_res.scalar_one_or_none()
        return _render_preserved_raw_docx(
            cust_id=cust_id,
            raw_text=payload.raw_text,
            source_docx_path=orig_resume.file_url if orig_resume else None,
            added_skills=payload.added_skills or list(cust.added_skills or []),
            layout_rows=payload.layout_rows,
            filename=payload.filename,
        )

    contact_parts = [p for p in [payload.location, payload.candidate_email or current_user.email] if p]
    return _render_docx_response(
        cust_id=cust_id,
        candidate_name=payload.candidate_name or "Tailored ATS Resume",
        headline=payload.headline or "",
        contact_line=" | ".join(contact_parts),
        summary=payload.summary or "",
        skills=payload.skills,
        bullets=payload.bullets or [str(b) for b in (cust.customized_bullets or [])],
        projects=payload.projects,
        education=payload.education,
        filename=payload.filename,
    )
