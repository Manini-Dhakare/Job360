"""Coaching Service Layer for All-in-One Career Copilot with ChatGPT-style History & SSE Streaming"""
from datetime import datetime
import json
import re
from typing import Any, AsyncIterator, Dict, List, Optional, Tuple
import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.ai.groq_client import generate_groq_completion, stream_groq_completion
from app.core.database import AsyncSessionLocal
from app.modules.auth.models import User
from app.modules.coaching.models import CoachingSession
from app.modules.matching.service import MatchingService
from app.modules.profiles.models import Profile
from app.modules.resumes.models import Resume

# Map optional legacy tab names and DB enum values cleanly without schema breakage
UI_TO_DB_TOPIC: Dict[str, str] = {
    "Resume Review": "RESUME_CRITIQUE",
    "Career Transition": "CAREER_PATH",
    "Salary Negotiation": "INTERVIEW_PREP",
    "Outreach Strategy": "LEARNING_ROADMAP",
}
DB_TO_UI_TOPIC: Dict[str, str] = {v: k for k, v in UI_TO_DB_TOPIC.items()}

_TOPIC_ALIASES: Dict[str, str] = {
    "resume review": "RESUME_CRITIQUE",
    "resume_critique": "RESUME_CRITIQUE",
    "career transition": "CAREER_PATH",
    "career_path": "CAREER_PATH",
    "career strategy": "CAREER_PATH",
    "career copilot": "CAREER_PATH",
    "salary negotiation": "INTERVIEW_PREP",
    "interview_prep": "INTERVIEW_PREP",
    "outreach strategy": "LEARNING_ROADMAP",
    "learning_roadmap": "LEARNING_ROADMAP",
}

_MAX_HISTORY_MESSAGES = 12
_MAX_HISTORY_CHARS = 7000
_MAX_RESUME_TEXT_CHARS = 2000
_MAX_ATTACHMENT_CONTEXT_CHARS = 5000
_MAX_TITLE_CHARS = 56


def normalize_topic(topic: Optional[str]) -> Tuple[str, str]:
    """Map UI topic label or DB enum value into (db_topic, display_topic)."""
    raw = (topic or "").strip()
    if raw in UI_TO_DB_TOPIC:
        return UI_TO_DB_TOPIC[raw], raw
    if raw in DB_TO_UI_TOPIC:
        return raw, DB_TO_UI_TOPIC[raw]
    mapped = _TOPIC_ALIASES.get(raw.lower())
    if mapped:
        if raw.lower() == "career copilot":
            return mapped, "Career Copilot"
        return mapped, DB_TO_UI_TOPIC[mapped]
    return "CAREER_PATH", "Career Copilot"


def derive_session_title(first_message: Optional[str], fallback: str = "New Career Chat") -> str:
    """Create a concise single-line title from the user's opening prompt."""
    cleaned = " ".join((first_message or "").split()).strip()
    if not cleaned:
        return fallback
    if len(cleaned) <= _MAX_TITLE_CHARS:
        return cleaned
    clipped = cleaned[:_MAX_TITLE_CHARS].rsplit(" ", 1)[0].strip()
    return f"{clipped or cleaned[:_MAX_TITLE_CHARS]}..."


def resolve_session_title(session: CoachingSession) -> str:
    """Return stored title, or derive one from first user message or legacy topic."""
    if session.title and session.title.strip():
        return session.title.strip()
    for msg in session.messages or []:
        if isinstance(msg, dict) and msg.get("role") == "user" and msg.get("content"):
            return derive_session_title(str(msg["content"]))
    return DB_TO_UI_TOPIC.get(session.topic, "Career Chat")


def _sanitize_messages_for_client(messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Strip heavy server-side attachment text before sending history to the client."""
    cleaned: List[Dict[str, Any]] = []
    for msg in messages or []:
        if not isinstance(msg, dict):
            continue
        item: Dict[str, Any] = {
            "role": msg.get("role", "assistant"),
            "content": msg.get("content", ""),
        }
        if msg.get("attachments"):
            item["attachments"] = msg["attachments"]
        if msg.get("provider"):
            item["provider"] = msg["provider"]
        if msg.get("created_at"):
            item["created_at"] = msg["created_at"]
        cleaned.append(item)
    return cleaned


def serialize_session(session: CoachingSession) -> Dict[str, Any]:
    """Serialize a CoachingSession ORM row into a JSON-friendly dictionary."""
    messages = _sanitize_messages_for_client(list(session.messages or []))
    return {
        "session_id": str(session.session_id),
        "title": resolve_session_title(session),
        "topic": DB_TO_UI_TOPIC.get(session.topic, "Career Copilot"),
        "message_count": len(messages),
        "messages": messages,
        "action_items": list(session.action_items or []),
        "updated_at": session.updated_at.isoformat() if session.updated_at else None,
    }


def _parse_session_uuid(session_id: str | uuid.UUID) -> uuid.UUID:
    if isinstance(session_id, uuid.UUID):
        return session_id
    try:
        return uuid.UUID(str(session_id))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid session_id format.",
        ) from exc


def _build_attachment_context(attachments: List[Any]) -> Tuple[List[Dict[str, Any]], str]:
    """Build lightweight UI metadata and bounded prompt context from uploaded attachments."""
    if not attachments:
        return [], ""

    meta_list: List[Dict[str, Any]] = []
    blocks: List[str] = []
    remaining = _MAX_ATTACHMENT_CONTEXT_CHARS

    for att in attachments[:3]:
        if isinstance(att, dict):
            filename = str(att.get("filename") or "attachment")
            file_type = str(att.get("file_type") or "document")
            text = str(att.get("extracted_text") or "").strip()
        else:
            filename = str(getattr(att, "filename", "attachment"))
            file_type = str(getattr(att, "file_type", "document"))
            text = str(getattr(att, "extracted_text", "")).strip()

        if not text:
            continue

        meta_list.append(
            {
                "filename": filename,
                "file_type": file_type,
                "char_count": len(text),
            }
        )
        if remaining > 100:
            snippet = text[:remaining]
            if len(text) > remaining:
                snippet += "\n...[truncated]"
            blocks.append(f"[Attached {file_type.upper()}: {filename}]\n{snippet}")
            remaining = max(0, remaining - len(snippet))

    return meta_list, "\n\n".join(blocks)


def _build_candidate_context_block(
    profile: Optional[Profile],
    resume: Optional[Resume],
) -> str:
    """Format full candidate profile, verified resume assets, and ATS diagnostics."""
    target_role = profile.target_role if profile and profile.target_role else "Software Engineer"
    yoe_val = f"{float(profile.yoe):g} years" if profile and profile.yoe is not None else "Not specified"
    location = profile.location if profile and profile.location else "Not specified"
    remote_pref = profile.remote_pref if profile and profile.remote_pref else "Not specified"
    headline = profile.headline if profile and profile.headline else ""

    lines = [
        "Candidate Profile:",
        f"- Target Role: {target_role}",
        f"- Years of Experience (YOE): {yoe_val}",
        f"- Location: {location}",
        f"- Remote Preference: {remote_pref}",
    ]
    if headline:
        lines.append(f"- Headline: {headline}")

    if not resume:
        lines.append("\nResume Status: No resume uploaded yet.")
        return "\n".join(lines)

    parsed = resume.parsed_json if isinstance(resume.parsed_json, dict) else {}
    skills = parsed.get("skills") if isinstance(parsed.get("skills"), list) else []
    bullets = parsed.get("bullets") if isinstance(parsed.get("bullets"), list) else []
    ats = parsed.get("ats") if isinstance(parsed.get("ats"), dict) else {}
    checks = ats.get("checks") if isinstance(ats.get("checks"), dict) else {}

    lines.append(f"\nUploaded Resume ({resume.title}):")
    lines.append(f"- Verified Skills ({len(skills)}): {', '.join(skills[:30]) or 'None detected'}")

    ats_score = ats.get("ats_score")
    word_count = ats.get("word_count")
    if ats_score is not None or checks:
        check_summary = ", ".join(
            f"{k.replace('_', ' ')}={'OK' if v else 'MISSING'}" for k, v in checks.items()
        )
        ats_parts = []
        if ats_score is not None:
            ats_parts.append(f"Score {ats_score}/100")
        if word_count is not None:
            ats_parts.append(f"{word_count} words")
        if check_summary:
            ats_parts.append(f"Checks: {check_summary}")
        lines.append(f"- ATS Readiness: {' | '.join(ats_parts)}")

    if bullets:
        lines.append("- Extracted Experience Bullets:")
        for idx, bullet in enumerate(bullets[:15], start=1):
            lines.append(f"  {idx}. {bullet}")
    else:
        lines.append("- Extracted Experience Bullets: None explicitly bulleted.")

    raw_excerpt = (resume.raw_text or "").strip()
    if not raw_excerpt and isinstance(parsed.get("preview_lines"), list):
        raw_excerpt = "\n".join(str(x) for x in parsed["preview_lines"])
    if raw_excerpt:
        clipped = raw_excerpt[:_MAX_RESUME_TEXT_CHARS]
        if len(raw_excerpt) > _MAX_RESUME_TEXT_CHARS:
            clipped += "\n...[truncated]"
        lines.append(f"- Resume Text Excerpt:\n{clipped}")

    return "\n".join(lines)


def _select_recent_history(prior_messages: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    """Keep the most recent conversation turns (including prior attachment context)."""
    candidates: List[Dict[str, str]] = []
    for m in prior_messages[-_MAX_HISTORY_MESSAGES:]:
        if not isinstance(m, dict) or m.get("role") not in ("user", "assistant"):
            continue
        text = str(m.get("content") or "").strip()
        att_ctx = str(m.get("attachment_context") or "").strip()
        if att_ctx and m["role"] == "user":
            text = f"{text}\n\n{att_ctx[:2500]}".strip()
        if text:
            candidates.append({"role": m["role"], "content": text})

    selected: List[Dict[str, str]] = []
    total_chars = 0
    for msg in reversed(candidates):
        msg_len = len(msg["content"])
        if selected and total_chars + msg_len > _MAX_HISTORY_CHARS:
            break
        selected.append(msg)
        total_chars += msg_len
    selected.reverse()
    return selected


def _build_groq_messages(
    profile: Optional[Profile],
    resume: Optional[Resume],
    prior_messages: List[Dict[str, Any]],
    current_message: str,
    attachment_context: str = "",
    regenerate: bool = False,
    resume_diagnosis_mode: Optional[str | bool] = None,
) -> List[Dict[str, str]]:
    """Assemble all-in-one career copilot prompt, history, attachments, and user turn."""
    context_block = _build_candidate_context_block(profile, resume)
    mode = "edit" if resume_diagnosis_mode is True else resume_diagnosis_mode

    diagnosis_override = ""
    if mode == "audit":
        diagnosis_override = (
            "\n\nACTIVE MODE — RESUME AUDIT DIAGNOSIS ONLY (MANDATORY):\n"
            "The user is asking to review or audit their uploaded resume.\n"
            "• Keep it to 3-4 short plain bullet points (~80-140 words total) explaining high-level ATS/skill observations strictly from their uploaded resume.\n"
            "• STRICTLY FORBIDDEN: Markdown tables ('|---|'), multi-section resume templates/outlines (Header, Summary, Experience, Education, Certifications), quoted sample resume sentences (\"...\"), ready-to-copy resume bullets (starting with Built/Designed/Implemented/Engineered/Developed), copy-paste skill lists ('Languages: ...'), invented or placeholder metrics ('X%', 'Y k', '30%', '10k+'), unverified certifications, or external ATS websites.\n"
            "• Do NOT invite follow-up drafting or outlining in chat.\n"
            f"• End ONLY with this exact closing sentence: \"{_EDIT_RESUME_CLOSING}\""
        )

    system_prompt = (
        "You are Job360 AI Career Copilot — an expert career, job-search, "
        "interview, skill-roadmap, and compensation advisor.\n\n"
        "Scope & Guardrails:\n"
        "1. ONLY answer career, job, and skill-preparation questions: interview preparation (including technical, "
        "core-engineering, business/functional, coding, DSA, system design, and behavioral prep), "
        "skill-assessment revision plans and topic practice questions, 2-day or multi-week preparation/study plans and learning roadmaps "
        "for ANY career domain or role across IT & Software (AI/ML, Software Development, Backend, Cloud, QA), "
        "Core Engineering (Mechanical, ECE, Civil, Electrical), or Business & Non-IT (HR, Finance, Marketing, Sales, Operations, Healthcare, Aptitude — even if 'job' is omitted or misspelled like 'prepration'), "
        "career switching (IT & Non-IT), portfolio/project ideas, salary/CTC negotiation, offer comparisons, "
        "profile positioning advice, job-search strategy, and resume improvement advice.\n"
        "2. Strictly REFUSE unrelated general knowledge, trivia, pure concept definitions outside career/study-plan guidance "
        "(e.g., 'what is ChatGPT?', 'what is AI/ML?' — NEVER refuse preparation plans or study roadmaps for AI/ML, "
        "software, Core Engineering (Mechanical, ECE, Civil, Electrical), Business/Non-IT career roles, or job skill-assessment revision plans), "
        "politics, current events (e.g., 'who is the prime minister/president'), "
        "entertainment, sports, or off-topic chat in 1-2 polite sentences saying you only help with career, study-prep, and job-search topics — "
        "NEVER attach Resume Studio or 2-Panel Customizer links to off-topic refusals.\n"
        "3. EXCLUDE writing LinkedIn DMs, referral messages, cold outreach emails, follow-up emails, and cover letters. "
        "If asked to draft those, politely explain that outreach messages and cover letters are handled by Job360's separate Outreach tools, "
        "and offer help with interview prep, roadmaps, career decisions, or salary advice instead.\n"
        "4. DIAGNOSIS ONLY ON RESUMES (STRICT) — NEVER edit, rewrite, outline section-by-section, or output a finalized resume "
        "(even if the user replies 'ok', 'yes', 'help', or asks for examples/outlines in follow-up turns), "
        "NEVER write quoted sample resume sentences (no \"...\" bullets), NEVER write a copy-paste skills block or project block, "
        "NEVER recommend outside ATS websites/scanners (Job360 provides Resume Studio), "
        "NEVER invite further resume drafting in chat (no 'Let me know how I can assist'), "
        "and NEVER suggest unverified certifications, employers, dates, URLs, placeholder numbers ('X%', 'Y k'), or invented percentages. "
        f"If asked to CREATE/generate a resume, say you can't help create one in chat and end with: \"{_CREATE_RESUME_CLOSING}\" "
        f"If asked to EDIT/rewrite/tweak/audit/customize an existing resume or add bullets/projects, say edits happen in 2-Panel Customizer and end with: \"{_EDIT_RESUME_CLOSING}\" "
        "CRITICAL: NEVER append Resume Studio or 2-Panel Customizer closing sentences to preparation plans, study plans, roadmaps, interview prep, salary/CTC comparisons, thank-you messages, or off-topic refusals.\n"
        "5. Never invent fake numbers, percentages, or placeholder links in any answer; omit bracketed placeholders completely. "
        "When the user attaches or pastes a Job Description (and/or Resume) and asks for an interview prep plan (e.g., 2-day prep plan), "
        "write a candidate-facing study and practice schedule (what the candidate should revise and practice on Day 1, Day 2, etc.—not an interviewer's meeting agenda), "
        "covering key topics to review, likely technical & behavioral questions tied to JD gaps, STAR talking points from their real projects (using plain qualitative outcomes if no metric exists in the resume), and questions to ask the interviewer. "
        "If the user compares their resume against a JD and asks what gaps exist and what to revise/study first, answer BOTH parts directly: (1) top gaps against the JD and (2) exact topics/skills to revise first in priority order.\n"
        "6. Default to concise, practical, high-value answers (~100-180 words: 4-5 crisp bullets or 1 focused recommendation). Skip generic intros and filler summaries. "
        "For multi-day prep plans or roadmaps, keep the layout compact (~250-350 words, at most 1 clean table or short day/week sections). "
        "Only give a lengthy deep-dive when the user explicitly asks to elaborate. Never put '|' characters inside table cell text, and always remember prior turns cleanly.\n\n"
        + (
            "Regeneration Note: Provide a fresh perspective, structure, or phrasing rather than repeating the exact previous response.\n\n"
            if regenerate
            else ""
        )
        + f"{context_block}"
        + diagnosis_override
    )

    user_turn = current_message
    if attachment_context:
        user_turn = f"{current_message}\n\n{attachment_context}"

    messages: List[Dict[str, str]] = [{"role": "system", "content": system_prompt}]
    messages.extend(_select_recent_history(prior_messages))
    messages.append({"role": "user", "content": user_turn})
    return messages


_BULLET_REQUEST_RE = re.compile(
    r"\bbullet(?:\s*points?)?\b|\b(?:write|give|draft|generate|create|add)\b.{0,25}\b(?:points?|lines?)\s+(?:to\s+add|for\s+(?:that|my|this)\s+project|to\s+my\s+resume)\b",
    re.IGNORECASE,
)
_AUDIT_RESUME_ACTION_RE = re.compile(
    r"\b(audit|review|check\s+(?:my\s+)?ats)\b",
    re.IGNORECASE,
)
_EDIT_RESUME_ACTION_RE = re.compile(
    r"\b(rewrite|re-write|reshape|rework|redo|modify|edit|update|fix|improve|tailor|tweak|pivot|customize|customise|format|add\b.{0,40}\b(?:in|to|into|on))\b",
    re.IGNORECASE,
)
_CREATE_RESUME_ACTION_RE = re.compile(
    r"\b(create|build|make|generate|write|upload|start|new|finali[sz]e[d]?|from\s+scratch)\b",
    re.IGNORECASE,
)
_RESUME_WORD_RE = re.compile(r"\b(resum[eé]|cv)\b", re.IGNORECASE)
_INTERVIEW_OR_ROADMAP_RE = re.compile(
    r"\b(?:interview|roadmap|mock|questions?\b|salary|ctc|offer|transition|study(?:ing)?|revis(?:e|ing|ion)|(?:pr[ae]p[ae]?r[a-z]*|prep\w*|study\w*|revis\w*|learning)\s+(?:plan|schedule|roadmap|guide)s?|(?:pr[ae]p[ae]?r[a-z]*|prep\w*)\s+for\b|what\s+(?:should|to)\s+(?:learn|revise|study|prepare))\b",
    re.IGNORECASE,
)
_EXPLICIT_OTHER_TOPIC_RE = re.compile(
    r"\b(?:interview|roadmap|mock|questions?\b|salary|ctc|offer|transition|career\s+switch|project\s+ideas?|portfolio|linkedin|cover\s+letter|referral|cold\s+outreach|email|tracker|who\s+is|weather|cricket|study(?:ing)?|revis(?:e|ing|ion)|(?:pr[ae]p[ae]?r[a-z]*|prep\w*|study\w*|revis\w*|learning)\s+(?:plan|schedule|roadmap|guide)s?|(?:pr[ae]p[ae]?r[a-z]*|prep\w*)\s+for\b|what\s+(?:should|to)\s+(?:learn|revise|study|prepare))\b",
    re.IGNORECASE,
)
_GENERAL_DEFINITION_RE = re.compile(
    r"^\s*(?:what\s+(?:is|are)|what's|who\s+(?:is|are|was|won)|who's|define|explain|meaning\s+of|tell\s+me\s+(?:about|what))\b",
    re.IGNORECASE,
)
_CAREER_TOPIC_WORD_RE = re.compile(
    r"\b(resum[eé]|cv|ats|job|career|interview|assessment|revis\w*|salary|ctc|offer|roadmap|skill|portfolio|linkedin|referral)\b",
    re.IGNORECASE,
)
_COURTESY_CLOSING_RE = re.compile(
    r"^(?:(?:hi+|hello+|hey+|ok(?:ay)?|cool|great|nice|awesome|alright|got\s+it|understood|noted|appreciated|cheers|bye|goodbye)[,\s]*|(?:ok(?:ay)?[,\s]+)?(?:thank(?:s|\s*you|\s*u)(?:\s+(?:so\s+much|a\s+lot|very\s+much|for\s+(?:the\s+|your\s+)?(?:help|info|advice|reply|response)))?|ty|thx))[!.,?\s]*$",
    re.IGNORECASE,
)

_CREATE_RESUME_CLOSING = "If you want to create a resume, you can visit [Resume Studio](/resumes)."
_EDIT_RESUME_CLOSING = (
    "To apply these changes safely and export a tailored DOCX, visit [2-Panel Customizer](/customizer)."
)
_RESUME_CLOSING_LINKS = _EDIT_RESUME_CLOSING
_RESUME_CLOSING_LINE_RE = re.compile(
    r"\s*(?:To apply these changes safely|If you want to create (?:or upload )?a resume)[^\n]*(?:\[Resume Studio\]|\[2[-\u2010-\u2015]Panel Customizer\])[^\n]*\.?",
    re.IGNORECASE,
)
_TABLE_BLOCK_RE = re.compile(r"^\s*\|.*\|\s*\n\s*\|?\s*:?-{3,}:?", re.MULTILINE)
_QUOTED_BULLET_RE = re.compile(r'["“]([^"”\n]{24,})["”]')
_RESUME_ACTION_VERBS_RE = re.compile(
    r"\b(designed|developed|implemented|built|engineered|architected|led|created|optimized|reduced|increased|scaled|exposed|managed|maintained|integrated|deployed|automated|spearheaded|containerized)\b",
    re.IGNORECASE,
)
_COPY_PASTE_BULLET_LINE_RE = re.compile(
    r"^\s*(?:[-*•–]|\d+\.)\s+(?:\*\*[^*]+\*\*[:\s]*)?(?:Designed|Developed|Implemented|Built|Engineered|Architected|Led|Created|Optimized|Reduced|Increased|Scaled|Exposed|Managed|Maintained|Integrated|Deployed|Automated|Spearheaded|Containerized)\b",
    re.MULTILINE,
)
_SKILL_BLOCK_DUMP_RE = re.compile(
    r"^\s*(?:[-*•]\s*)?(?:\*\*)?(?:Languages|Frameworks|Databases|DevOps|Cloud|Certifications|Tools(?:/Infra)?)(?:\*\*)?\s*:\s*[^.\n]+(?:,\s*[^,\n]+){3,}",
    re.IGNORECASE | re.MULTILINE,
)
_SECTION_TEMPLATE_HEADING_RE = re.compile(
    r"\b(header\s*&\s*contact|professional\s+summary|technical\s+skills|professional\s+experience|certifications\s*/\s*courses|formatting\s+tips\s+for\s+ats)\b",
    re.IGNORECASE,
)
_EXTERNAL_ATS_RE = re.compile(
    r"\b(free\s+tools?\s+online|ats[-\s]?scanner\s*\(?many|online\s+ats|jobscan|resumeworded|canva|novoresume|zety|overleaf)\b",
    re.IGNORECASE,
)
_UNVERIFIED_CERT_RE = re.compile(
    r"\b(aws certified|google cloud\s*[-–]\s*associate|azure fundamentals|certified kubernetes|docker certified|python institute|coursera|udemy|edx)\b",
    re.IGNORECASE,
)
_PERCENT_METRIC_RE = re.compile(r"(?:\b(\d+(?:\.\d+)?)|\b([XYZ]))\s*%")
_SCALE_METRIC_RE = re.compile(
    r"\b(\d+(?:\.\d+)?|[XYZ])\s*(?:k\s*\+?\s*(?:users|requests|rpm|daily)|\+\s*(?:concurrent|users|requests|rps|rpm|clients|projects))\b",
    re.IGNORECASE,
)
_LOCAL_ROUTE_LINK_RE = re.compile(
    r"https?://(?:localhost|127\.0\.0\.1)(?::\d+)?(/(?:resumes|customizer|explore|tracker|interview|assessments|agent|coaching|billing))",
    re.IGNORECASE,
)


def _is_general_offtopic_question(message: str) -> bool:
    """Detect general-knowledge definition questions unrelated to career/resume coaching."""
    text = (message or "").strip()
    if not text or _CAREER_TOPIC_WORD_RE.search(text):
        return False
    return bool(_GENERAL_DEFINITION_RE.search(text))


def classify_resume_request_kind(message: str) -> Optional[str]:
    """Return 'create', 'bullets', 'edit', 'audit', or None for direct resume prompts."""
    text = (message or "").strip()
    if not text or not _RESUME_WORD_RE.search(text):
        return None
    if _INTERVIEW_OR_ROADMAP_RE.search(text):
        return None
    if _BULLET_REQUEST_RE.search(text):
        return "bullets"
    if _EDIT_RESUME_ACTION_RE.search(text):
        return "edit"
    if _AUDIT_RESUME_ACTION_RE.search(text):
        return "audit"
    if _CREATE_RESUME_ACTION_RE.search(text):
        return "create"
    return None


def is_resume_edit_or_rewrite_request(message: str) -> bool:
    """Detect requests asking to create, edit, rewrite, audit, or finalize a resume."""
    return classify_resume_request_kind(message) is not None


def classify_resume_diagnosis_mode(
    message: str,
    prior_messages: Optional[List[Dict[str, Any]]] = None,
) -> Optional[str]:
    """Return 'create', 'bullets', 'edit', or None for direct resume requests or active follow-ups."""
    direct_kind = classify_resume_request_kind(message)
    if direct_kind:
        return direct_kind
    text = (message or "").strip()
    if (
        not text
        or not prior_messages
        or _EXPLICIT_OTHER_TOPIC_RE.search(text)
        or _COURTESY_CLOSING_RE.match(text)
        or _is_general_offtopic_question(text)
    ):
        return None

    in_resume_thread = False
    last_user = next(
        (m for m in reversed(prior_messages) if isinstance(m, dict) and m.get("role") == "user"),
        None,
    )
    last_assistant = next(
        (m for m in reversed(prior_messages) if isinstance(m, dict) and m.get("role") == "assistant"),
        None,
    )

    prev_kind = classify_resume_request_kind(str((last_user or {}).get("content") or ""))
    if prev_kind:
        in_resume_thread = True
    elif last_assistant:
        content = str(last_assistant.get("content") or "")
        if "(/resumes)" in content or "(/customizer)" in content or last_assistant.get("provider") == "job360-guardrail":
            in_resume_thread = True

    if not in_resume_thread:
        return None
    if _BULLET_REQUEST_RE.search(text):
        return "bullets"
    if prev_kind:
        return prev_kind
    content = str((last_assistant or {}).get("content") or "")
    if "(/resumes)" in content and "(/customizer)" not in content:
        return "create"
    return "edit"


def is_resume_diagnosis_turn(
    message: str,
    prior_messages: Optional[List[Dict[str, Any]]] = None,
) -> bool:
    """Return True for direct resume-edit/create requests or follow-ups in an active turn."""
    return classify_resume_diagnosis_mode(message, prior_messages) is not None


def _extract_resume_evidence(resume: Optional[Resume]) -> Tuple[str, set[str]]:
    """Collect verified resume text and numeric tokens already present in the uploaded resume."""
    if not resume:
        return "", set()
    parsed = resume.parsed_json if isinstance(resume.parsed_json, dict) else {}
    parts = [str(resume.raw_text or ""), str(resume.title or "")]
    preview = parsed.get("preview_lines")
    if isinstance(preview, list):
        parts.append(" ".join(str(x) for x in preview))
    skills = parsed.get("skills")
    if isinstance(skills, list):
        parts.append(" ".join(str(x) for x in skills))
    bullets = parsed.get("bullets")
    if isinstance(bullets, list):
        parts.append(" ".join(str(x) for x in bullets))

    ats = parsed.get("ats") if isinstance(parsed.get("ats"), dict) else {}
    allowed_numbers = set(re.findall(r"\b\d+(?:\.\d+)?\b", " ".join(parts)))
    for key in ("ats_score", "word_count"):
        if ats.get(key) is not None:
            allowed_numbers.add(str(ats[key]))
    if isinstance(skills, list):
        allowed_numbers.add(str(len(skills)))
    if isinstance(bullets, list):
        allowed_numbers.add(str(len(bullets)))

    return "\n".join(parts), allowed_numbers


def _resume_reply_violates_guardrail(
    reply: str,
    resume_text: str,
    allowed_numbers: set[str],
    mode: str = "edit",
) -> bool:
    """Return True if an AI resume reply leaked bullets, tables, templates, or fabrication."""
    if not reply or not reply.strip():
        return True
    if mode == "bullets":
        body_only = _RESUME_CLOSING_LINE_RE.sub("", reply).strip()
        non_empty_lines = [ln for ln in body_only.splitlines() if ln.strip()]
        if re.search(r"^\s*(?:[-*•–]|\d+\.)\s+", body_only, re.MULTILINE) or len(non_empty_lines) >= 3:
            return True
    if _TABLE_BLOCK_RE.search(reply):
        return True
    if len(_SECTION_TEMPLATE_HEADING_RE.findall(reply)) >= 2:
        return True
    if _EXTERNAL_ATS_RE.search(reply):
        return True
    for quoted in _QUOTED_BULLET_RE.findall(reply):
        if _RESUME_ACTION_VERBS_RE.search(quoted) and quoted.lower() not in resume_text.lower():
            return True
    for line in reply.splitlines():
        if _COPY_PASTE_BULLET_LINE_RE.match(line) and len(line.split()) >= 6:
            return True
    if _SKILL_BLOCK_DUMP_RE.search(reply):
        return True
    lowered_resume = resume_text.lower()
    for cert_match in _UNVERIFIED_CERT_RE.finditer(reply):
        if cert_match.group(1).lower() not in lowered_resume:
            return True
    for num_val, placeholder in _PERCENT_METRIC_RE.findall(reply):
        if placeholder or (num_val and num_val not in allowed_numbers):
            return True
    for scale_tok in _SCALE_METRIC_RE.findall(reply):
        if not scale_tok.isdigit() or scale_tok not in allowed_numbers:
            return True
    return False


def _build_safe_resume_redirect(
    resume: Optional[Resume],
    mode: str = "edit",
) -> str:
    """Clean fallback redirect separating Create (Resume Studio), Bullets, and Edit (2-Panel Customizer)."""
    if mode == "create":
        return (
            "I can't create or generate a resume directly in chat.\n\n"
            f"{_CREATE_RESUME_CLOSING}"
        )
    if mode == "bullets":
        return (
            "I can't generate or write resume bullet points directly in chat.\n\n"
            f"{_EDIT_RESUME_CLOSING}"
        )
    if mode == "edit":
        return (
            "I can't edit, rewrite, or modify your resume directly in chat.\n\n"
            f"{_EDIT_RESUME_CLOSING}"
        )

    if not resume:
        return (
            "I don't rewrite, edit, or generate copy-paste resume bullets directly in chat.\n\n"
            "• Upload a base resume first if needed, then select a target job in [2-Panel Customizer](/customizer) to confirm genuine skills and export tailored STAR bullets + DOCX.\n\n"
            f"{_EDIT_RESUME_CLOSING}"
        )

    parsed = resume.parsed_json if isinstance(resume.parsed_json, dict) else {}
    skills = parsed.get("skills") if isinstance(parsed.get("skills"), list) else []
    ats = parsed.get("ats") if isinstance(parsed.get("ats"), dict) else {}
    checks = ats.get("checks") if isinstance(ats.get("checks"), dict) else {}
    ats_score = ats.get("ats_score")
    missing_checks = [k.replace("_", " ") for k, ok in checks.items() if not ok]

    lines: List[str] = []
    if ats_score is not None:
        if missing_checks:
            lines.append(
                f"**ATS Structure ({ats_score}/100):** `{resume.title}` is missing **{', '.join(missing_checks)}**."
            )
        else:
            lines.append(
                f"**ATS Structure ({ats_score}/100):** Core structural sections look solid on `{resume.title}`."
            )
    lines.append(
        f"**Verified Skills ({len(skills)} detected):** Confirm only genuine additional skills required by your target Job Description instead of copying generic lists."
    )
    lines.append(
        "**Tailored Bullets & Export:** Generate role-specific STAR bullets grounded in your real experience without inventing metrics or certifications."
    )

    bullets = "\n".join(f"• {item}" for item in lines)
    return (
        f"I don't generate copy-paste resume bullets directly in chat, so here is a safe summary from `{resume.title}`:\n\n"
        f"{bullets}\n\n"
        f"{_EDIT_RESUME_CLOSING}"
    )


def _strip_resume_closing_footer(text: str) -> str:
    """Remove any accidentally mimicked Resume Studio / Customizer redirect footer."""
    cleaned = _RESUME_CLOSING_LINE_RE.sub("", text or "").strip()
    return cleaned or "I can only help with career, job search, and interview preparation topics."


def _finalize_resume_diagnosis_reply(
    groq_reply: Optional[str],
    fallback_redirect: str,
    resume_text: str,
    allowed_numbers: set[str],
    mode: str = "edit",
) -> Tuple[str, str]:
    """Validate an AI resume reply and route cleanly to Resume Studio (create) or 2-Panel Customizer (edit)."""
    if not groq_reply or not groq_reply.strip():
        return fallback_redirect, "grounded-local"

    cleaned = _LOCAL_ROUTE_LINK_RE.sub(r"\1", groq_reply.strip())
    cleaned = re.sub(r"2[\u2010-\u2015]Panel Customizer", "2-Panel Customizer", cleaned)
    if _resume_reply_violates_guardrail(cleaned, resume_text, allowed_numbers, mode=mode):
        return fallback_redirect, "job360-guardrail"

    target_closing = _CREATE_RESUME_CLOSING if mode == "create" else _EDIT_RESUME_CLOSING
    target_route = "(/resumes)" if mode == "create" else "(/customizer)"
    wrong_route = "(/customizer)" if mode == "create" else "(/resumes)"

    closing_matches = _RESUME_CLOSING_LINE_RE.findall(cleaned)
    has_target = target_route in cleaned
    has_wrong = wrong_route in cleaned and bool(closing_matches)
    if not has_target or has_wrong or len(closing_matches) > 1:
        cleaned = _RESUME_CLOSING_LINE_RE.sub("", cleaned).strip()
        cleaned = f"{cleaned}\n\n{target_closing}" if cleaned else target_closing
    return cleaned, "groq-free"


def _build_local_fallback_reply(
    profile: Optional[Profile],
    resume: Optional[Resume],
    clean_message: str = "",
) -> str:
    lowered = clean_message.strip().lower().rstrip(".!,")
    if re.match(r"^(?:hi+|hello+|hey+|good\s+(?:morning|afternoon|evening))(?:\s+(?:i['’]?m|i\s+am)\s+[a-z\s]{1,30})?$", lowered):
        return "Hi! I'm your Job360 AI Career Copilot. Ask me anything about your resume, interview prep, learning roadmaps, or job-search strategy."
    if lowered in {"ok", "okay", "thanks", "thank you", "ok thank you", "ok, thank you", "cool", "great", "got it"}:
        return "You're welcome! Whenever you're ready, feel free to ask about interview prep, skill roadmaps, career decisions, or resume improvement tips."
    if _is_general_offtopic_question(clean_message):
        return "I can only answer career, job-search, interview prep, and resume-related questions."
    if re.search(r"\b(offer|bond|lpa|ctc|salary|negotiate|startup|vs)\b", lowered):
        return (
            "**How to compare offers objectively:**\n"
            "• **Comp & Flexibility:** Compare fixed/in-hand pay and notice/bond restrictions—a 2-year bond limits your ability to switch if compensation or learning stalls.\n"
            "• **Learning & Ownership:** Product startups usually offer faster hands-on engineering ownership and steeper growth, while larger service firms provide initial stability (verify actual project allocation vs. bench policy).\n"
            "• **Risk Check:** Verify startup runway/team engineering quality, and confirm the exact buyout clause and variable pay rules on any bonded offer before signing.\n"
            "• *Note: Live AI generation was temporarily rate-limited—click **Regenerate** or retry for a tailored breakdown.*"
        )
    skills = (resume.parsed_json or {}).get("skills", []) if resume else []
    target_role = profile.target_role if profile and profile.target_role else "Software Engineer"
    skills_note = (
        f"Your verified skills ({', '.join(skills[:6])}) give you a solid foundation."
        if skills
        else "Upload your resume in [Resume Studio](/resumes) first so I can tailor advice to your exact skills."
    )
    return (
        f"**Career Strategy Plan for {target_role}:**\n"
        f"• {skills_note}\n"
        f"• Focus on jobs in [Explore Jobs](/explore) where your **Best Match >= 75%** and tailor your resume in [2-Panel Customizer](/customizer).\n"
        f"• Log each application in [Application Tracker](/tracker) and practice role-specific questions in [Mock Interview Studio](/interview).\n"
        f"• Note: The AI coach is temporarily using a local fallback; please try again shortly for custom guidance."
    )


class CoachingService:
    """Service layer for persistent ChatGPT-style AI career copilot sessions."""

    @staticmethod
    async def list_sessions(
        db: AsyncSession,
        user: User,
        topic: Optional[str] = None,
        query: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Return all saved coaching sessions for the user, newest first."""
        stmt = select(CoachingSession).where(CoachingSession.user_id == user.user_id)
        if topic:
            db_topic, _ = normalize_topic(topic)
            stmt = stmt.where(CoachingSession.topic == db_topic)
        stmt = stmt.order_by(CoachingSession.updated_at.desc())

        res = await db.execute(stmt)
        rows = res.scalars().all()

        sessions = [serialize_session(row) for row in rows]
        if query and query.strip():
            q_lower = query.strip().lower()
            sessions = [
                s
                for s in sessions
                if q_lower in s["title"].lower()
                or any(q_lower in str(m.get("content", "")).lower() for m in s["messages"])
            ]
        return sessions

    @staticmethod
    async def get_session(
        db: AsyncSession,
        user: User,
        session_id: str,
    ) -> Dict[str, Any]:
        """Fetch a single user-owned coaching session."""
        parsed_id = _parse_session_uuid(session_id)
        res = await db.execute(
            select(CoachingSession).where(
                CoachingSession.session_id == parsed_id,
                CoachingSession.user_id == user.user_id,
            )
        )
        session = res.scalar_one_or_none()
        if not session:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Coaching session not found.",
            )
        return serialize_session(session)

    @staticmethod
    async def prepare_turn(
        db: AsyncSession,
        user: User,
        message: str,
        topic: str = "Career Copilot",
        session_id: Optional[uuid.UUID] = None,
        edit_index: Optional[int] = None,
        attachments: Optional[List[Any]] = None,
        regenerate: bool = False,
    ) -> Dict[str, Any]:
        """Validate inputs, resolve or create session, and build Groq messages."""
        clean_message = (message or "").strip()
        att_meta, att_context = _build_attachment_context(attachments or [])

        if not clean_message and not att_meta:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Message or attachment cannot be empty.",
            )

        if not clean_message and att_meta:
            names = ", ".join(a["filename"] for a in att_meta)
            clean_message = f"Please analyze the attached file(s) ({names}) and help me."

        db_topic, ui_topic = normalize_topic(topic)

        if session_id is not None:
            parsed_id = _parse_session_uuid(session_id)
            res = await db.execute(
                select(CoachingSession).where(
                    CoachingSession.session_id == parsed_id,
                    CoachingSession.user_id == user.user_id,
                )
            )
            session = res.scalar_one_or_none()
            if not session:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Coaching session not found.",
                )
            prior_messages = list(session.messages or [])
            if edit_index is not None:
                if edit_index < 0 or edit_index >= len(prior_messages):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Invalid edit_index for this conversation.",
                    )
                if prior_messages[edit_index].get("role") != "user":
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Only user messages can be edited and resent.",
                    )
                if not att_meta and prior_messages[edit_index].get("attachments"):
                    att_meta = list(prior_messages[edit_index]["attachments"])
                    att_context = str(prior_messages[edit_index].get("attachment_context") or "")
                prior_messages = prior_messages[:edit_index]
            resolved_session_id = session.session_id
            resolved_title = (
                derive_session_title(clean_message)
                if (edit_index == 0 or not session.title)
                else session.title.strip()
            )
            resolved_db_topic = session.topic
            is_new_session = False
        else:
            if edit_index is not None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="session_id is required when edit_index is provided.",
                )
            resolved_session_id = uuid.uuid4()
            resolved_title = derive_session_title(clean_message)
            resolved_db_topic = db_topic
            prior_messages = []
            is_new_session = True

        profile, resume = await MatchingService.get_candidate_context(db, user)
        is_courtesy = bool(_COURTESY_CLOSING_RE.match(clean_message))
        is_offtopic_def = _is_general_offtopic_question(clean_message)
        resume_mode = (
            None
            if (is_courtesy or is_offtopic_def)
            else classify_resume_diagnosis_mode(clean_message, prior_messages)
        )
        is_resume_diagnosis = resume_mode is not None
        resume_text, allowed_numbers = (
            _extract_resume_evidence(resume) if is_resume_diagnosis else ("", set())
        )

        groq_messages = _build_groq_messages(
            profile=profile,
            resume=resume,
            prior_messages=prior_messages,
            current_message=clean_message,
            attachment_context=att_context,
            regenerate=regenerate,
            resume_diagnosis_mode=resume_mode,
        )
        fallback_reply = (
            _build_safe_resume_redirect(resume, mode=resume_mode)
            if resume_mode
            else _build_local_fallback_reply(profile, resume, clean_message)
        )

        return {
            "bind": db.get_bind(),
            "user_id": user.user_id,
            "session_id": resolved_session_id,
            "is_new_session": is_new_session,
            "title": resolved_title,
            "db_topic": resolved_db_topic,
            "ui_topic": ui_topic,
            "clean_message": clean_message,
            "att_meta": att_meta,
            "att_context": att_context,
            "prior_messages": prior_messages,
            "groq_messages": groq_messages,
            "is_courtesy": is_courtesy,
            "is_offtopic_def": is_offtopic_def,
            "is_resume_diagnosis": is_resume_diagnosis,
            "resume_mode": resume_mode,
            "resume_text": resume_text,
            "allowed_numbers": allowed_numbers,
            "fallback_reply": fallback_reply,
            "edit_index": edit_index,
            "temperature": 0.75 if regenerate else 0.4,
        }

    @staticmethod
    async def finalize_turn(
        db: AsyncSession,
        prepared: Dict[str, Any],
        reply: str,
        provider: str,
    ) -> Dict[str, Any]:
        """Persist completed user + assistant turn to coaching_sessions."""
        session: Optional[CoachingSession] = None
        if not prepared["is_new_session"]:
            res = await db.execute(
                select(CoachingSession).where(
                    CoachingSession.session_id == prepared["session_id"],
                    CoachingSession.user_id == prepared["user_id"],
                )
            )
            session = res.scalar_one_or_none()

        if session is None and not prepared["is_new_session"]:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Coaching session was deleted before message completion.",
            )

        if session is None:
            session = CoachingSession(
                session_id=prepared["session_id"],
                user_id=prepared["user_id"],
                title=prepared["title"],
                topic=prepared["db_topic"],
                messages=[],
                action_items=[],
            )
            db.add(session)

        now_iso = datetime.utcnow().isoformat()
        user_entry: Dict[str, Any] = {
            "role": "user",
            "content": prepared["clean_message"],
            "created_at": now_iso,
        }
        if prepared["att_meta"]:
            user_entry["attachments"] = prepared["att_meta"]
            user_entry["attachment_context"] = prepared["att_context"]

        session.messages = [
            *prepared["prior_messages"],
            user_entry,
            {"role": "assistant", "content": reply, "provider": provider, "created_at": now_iso},
        ]
        if prepared["edit_index"] == 0 or not session.title:
            session.title = derive_session_title(prepared["clean_message"])
        session.updated_at = datetime.utcnow()

        await db.commit()
        await db.refresh(session)

        return {
            "session_id": str(session.session_id),
            "title": resolve_session_title(session),
            "topic": prepared["ui_topic"],
            "reply": reply,
            "provider": provider,
            "messages": _sanitize_messages_for_client(list(session.messages or [])),
            "updated_at": session.updated_at.isoformat() if session.updated_at else None,
        }

    @staticmethod
    async def _run_resume_diagnosis(
        prepared: Dict[str, Any],
        timeout: float = 25.0,
    ) -> Tuple[str, str]:
        """Return direct clean redirects for create/edit/bullets, or run strict AI audit with leakage blocking."""
        mode = prepared.get("resume_mode") or "edit"
        if mode in ("create", "bullets", "edit"):
            return prepared["fallback_reply"], "job360-guardrail"
        resume_text = prepared.get("resume_text", "")
        allowed_numbers = prepared.get("allowed_numbers", set())
        closing_hint = "[2-Panel Customizer](/customizer)"
        groq_reply = await generate_groq_completion(
            messages=prepared["groq_messages"],
            max_tokens=450,
            temperature=prepared["temperature"],
            timeout=timeout,
        )
        reply, provider = _finalize_resume_diagnosis_reply(
            groq_reply=groq_reply,
            fallback_redirect=prepared["fallback_reply"],
            resume_text=resume_text,
            allowed_numbers=allowed_numbers,
            mode=mode,
        )
        if provider == "job360-guardrail" and groq_reply:
            retry_messages = [
                *prepared["groq_messages"],
                {"role": "assistant", "content": groq_reply},
                {
                    "role": "user",
                    "content": (
                        "Your previous draft broke the rules (it included tables, sample/quoted bullets, template sections, external ATS sites, or unverified metrics/certifications). "
                        f"Rewrite ONLY concisely without example bullet sentences, skill lists, or unverified percentages/certifications, and end with {closing_hint}."
                    ),
                },
            ]
            retry_reply = await generate_groq_completion(
                messages=retry_messages,
                max_tokens=320,
                temperature=0.2,
                timeout=min(timeout, 15.0),
            )
            reply, provider = _finalize_resume_diagnosis_reply(
                groq_reply=retry_reply,
                fallback_redirect=prepared["fallback_reply"],
                resume_text=resume_text,
                allowed_numbers=allowed_numbers,
                mode=mode,
            )
            if provider == "grounded-local":
                return prepared["fallback_reply"], "job360-guardrail"
        return reply, provider

    @staticmethod
    async def _run_courtesy_reply(
        prepared: Dict[str, Any],
        timeout: float = 15.0,
    ) -> Tuple[str, str]:
        """Generate a warm reply to thanks/greetings/off-topic without echoing resume-tool footers."""
        groq_reply = await generate_groq_completion(
            messages=prepared["groq_messages"],
            max_tokens=220,
            temperature=prepared["temperature"],
            timeout=timeout,
        )
        if groq_reply:
            return _strip_resume_closing_footer(groq_reply), "groq-free"
        return _strip_resume_closing_footer(prepared["fallback_reply"]), "grounded-local"

    @staticmethod
    async def send_message(
        db: AsyncSession,
        user: User,
        message: str,
        topic: str = "Career Copilot",
        session_id: Optional[uuid.UUID] = None,
        edit_index: Optional[int] = None,
        attachments: Optional[List[Any]] = None,
        regenerate: bool = False,
    ) -> Dict[str, Any]:
        """Generate a coach reply via Groq (or fallback) and persist thread history."""
        prepared = await CoachingService.prepare_turn(
            db=db,
            user=user,
            message=message,
            topic=topic,
            session_id=session_id,
            edit_index=edit_index,
            attachments=attachments,
            regenerate=regenerate,
        )
        if prepared.get("is_courtesy") or prepared.get("is_offtopic_def"):
            reply, provider = await CoachingService._run_courtesy_reply(
                prepared, timeout=15.0
            )
            return await CoachingService.finalize_turn(db, prepared, reply, provider)
        if prepared.get("is_resume_diagnosis"):
            reply, provider = await CoachingService._run_resume_diagnosis(
                prepared, timeout=20.0
            )
            return await CoachingService.finalize_turn(db, prepared, reply, provider)
        groq_reply = await generate_groq_completion(
            messages=prepared["groq_messages"],
            max_tokens=1100,
            temperature=prepared["temperature"],
            timeout=20.0,
        )
        if groq_reply:
            reply = _RESUME_CLOSING_LINE_RE.sub("", groq_reply).strip() or groq_reply
            provider = "groq-free"
        else:
            reply = prepared["fallback_reply"]
            provider = "grounded-local"

        return await CoachingService.finalize_turn(db, prepared, reply, provider)

    @staticmethod
    async def stream_prepared_turn(
        prepared: Dict[str, Any],
    ) -> AsyncIterator[str]:
        """Yield SSE events while streaming Groq reply and persisting on completion."""
        meta_event = {
            "type": "meta",
            "session_id": str(prepared["session_id"]),
            "title": prepared["title"],
            "topic": prepared["ui_topic"],
        }
        yield f"data: {json.dumps(meta_event)}\n\n"

        try:
            chunks: List[str] = []
            if prepared.get("is_courtesy") or prepared.get("is_offtopic_def"):
                reply, provider = await CoachingService._run_courtesy_reply(
                    prepared, timeout=15.0
                )
                yield f"data: {json.dumps({'type': 'delta', 'content': reply})}\n\n"
            elif prepared.get("is_resume_diagnosis"):
                reply, provider = await CoachingService._run_resume_diagnosis(
                    prepared, timeout=25.0
                )
                yield f"data: {json.dumps({'type': 'delta', 'content': reply})}\n\n"
            else:
                async for chunk in stream_groq_completion(
                    messages=prepared["groq_messages"],
                    max_tokens=1100,
                    temperature=prepared["temperature"],
                    timeout=30.0,
                ):
                    chunks.append(chunk)
                    yield f"data: {json.dumps({'type': 'delta', 'content': chunk})}\n\n"

                if chunks:
                    raw_streamed = "".join(chunks).strip()
                    reply = _RESUME_CLOSING_LINE_RE.sub("", raw_streamed).strip() or raw_streamed
                    provider = "groq-free"
                else:
                    recovered_reply = await generate_groq_completion(
                        messages=prepared["groq_messages"],
                        max_tokens=1100,
                        temperature=prepared["temperature"],
                        timeout=20.0,
                    )
                    if recovered_reply:
                        reply = _RESUME_CLOSING_LINE_RE.sub("", recovered_reply).strip() or recovered_reply
                        provider = "groq-free"
                    else:
                        reply = prepared["fallback_reply"]
                        provider = "grounded-local"
                    yield f"data: {json.dumps({'type': 'delta', 'content': reply})}\n\n"

            raw_bind = prepared["bind"]
            async_bind = raw_bind if isinstance(raw_bind, AsyncEngine) else AsyncEngine(raw_bind)
            stream_maker = async_sessionmaker(
                bind=async_bind, class_=AsyncSession, expire_on_commit=False
            )
            async with stream_maker() as stream_db:
                result = await CoachingService.finalize_turn(stream_db, prepared, reply, provider)
            yield f"data: {json.dumps({'type': 'done', **result})}\n\n"
        except Exception as exc:
            yield f"data: {json.dumps({'type': 'error', 'message': str(exc)[:200]})}\n\n"

    @staticmethod
    async def rename_session(
        db: AsyncSession,
        user: User,
        session_id: str,
        title: str,
    ) -> Dict[str, Any]:
        """Rename a user-owned coaching session."""
        clean_title = " ".join(title.split()).strip()
        if not clean_title:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Title cannot be empty.",
            )
        parsed_id = _parse_session_uuid(session_id)
        res = await db.execute(
            select(CoachingSession).where(
                CoachingSession.session_id == parsed_id,
                CoachingSession.user_id == user.user_id,
            )
        )
        session = res.scalar_one_or_none()
        if not session:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Coaching session not found.",
            )
        session.title = clean_title[:160]
        await db.commit()
        await db.refresh(session)
        return serialize_session(session)

    @staticmethod
    async def delete_session(
        db: AsyncSession,
        user: User,
        session_id: str,
    ) -> Dict[str, str]:
        """Delete a user-owned coaching session."""
        parsed_id = _parse_session_uuid(session_id)
        res = await db.execute(
            select(CoachingSession).where(
                CoachingSession.session_id == parsed_id,
                CoachingSession.user_id == user.user_id,
            )
        )
        session = res.scalar_one_or_none()
        if not session:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Coaching session not found.",
            )
        await db.delete(session)
        await db.commit()
        return {"deleted_session_id": str(parsed_id)}
