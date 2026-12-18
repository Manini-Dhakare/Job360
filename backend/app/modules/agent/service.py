"""Referral & Outreach Studio Service Layer"""
import json
import os
import re
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

import httpx
from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logging import logger
from app.modules.agent.models import OutreachLog, ReferrerContact
from app.modules.agent.schemas import (
    ContactCreateRequest,
    FollowupGenerateRequest,
    OutreachCreateRequest,
    OutreachGenerateRequest,
)
from app.modules.auth.models import User
from app.modules.jobs.aggregators import strip_html
from app.modules.jobs.models import Company, Job
from app.modules.matching.service import MatchingService
from app.modules.profiles.models import Education, Experience
from app.modules.resumes.service import extract_skills_from_text
from app.modules.tracker.models import Application

VALID_STATUSES = ("Draft", "Sent", "Replied", "Follow-up", "Referred", "Rejected")
VALID_CATEGORIES = ("Employee", "Alumni", "Recruiter", "Hiring Manager")


def _extract_json_object(raw: str) -> Optional[Dict[str, str]]:
    """Parse JSON object from LLM output, handling markdown code fences."""
    if not raw:
        return None
    cleaned = raw.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return {
                "professional": str(parsed.get("professional") or "").strip(),
                "friendly": str(parsed.get("friendly") or "").strip(),
                "concise": str(parsed.get("concise") or "").strip(),
            }
    except Exception:
        pass
    return None


def _extract_resume_projects(raw_text: str, bullets: List[str]) -> List[str]:
    """Extract clean project titles (excluding URLs and description bullets) from raw resume text."""
    projects: List[str] = []
    if raw_text:
        lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
        in_projects = False
        for ln in lines:
            low = ln.lower().rstrip(":")
            if re.match(r"^(key\s+|academic\s+|personal\s+|technical\s+)?projects?$", low):
                in_projects = True
                continue
            if in_projects and re.match(
                r"^(education|experience|work experience|internship|internships|industrial training|training|employment|career|skills|technical skills|certifications|certificates|achievements|awards|summary|objective|languages|publications|extracurricular|activities|volunteering|hobbies|interests|references)\b",
                low,
            ):
                break
            if in_projects:
                # Skip bullet description lines
                if ln.startswith(("•", "-", "*", "◦", "▪")):
                    continue
                cleaned = ln.strip()
                c_low = cleaned.lower()
                # Skip URL / GitHub / Tech Stack / link lines
                if (
                    "http://" in c_low
                    or "https://" in c_low
                    or "github.com" in c_low
                    or "linkedin.com" in c_low
                    or c_low.startswith(("github:", "live:", "demo:", "link:", "url:", "tech stack:", "technologies:", "tools:"))
                ):
                    continue
                # Skip internship/role/date-range lines
                if re.search(r"\b(intern|internship|trainee)\b", c_low) or re.search(
                    r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)\s+\d{4}\b",
                    c_low,
                ):
                    continue
                # Skip long sentence descriptions (usually bullets missing a bullet character)
                if len(cleaned) > 95 or cleaned.endswith("."):
                    continue
                if re.match(r"^(built|developed|designed|implemented|created|integrated|engineered|utilized|achieved|worked|led)\b", c_low):
                    continue
                if len(cleaned) >= 4:
                    projects.append(cleaned)
                    if len(projects) >= 6:
                        break
    return list(dict.fromkeys(projects))[:6]


class GrowthOutreachService:
    """Service layer for AI Referral & Networking Management."""

    @staticmethod
    async def _collect_candidate_facts(db: AsyncSession, user: User) -> Dict[str, Any]:
        profile, resume = await MatchingService.get_candidate_context(db, user)
        full_name = (
            (profile.full_name if profile and profile.full_name else "").strip()
            or user.email.split("@")[0]
        )
        target_role = (
            (profile.target_role if profile and profile.target_role else "")
            .split(",")[0]
            .strip()
            or "Software Engineer"
        )
        yoe = float(profile.yoe) if profile and profile.yoe is not None else None
        location = (profile.location if profile and profile.location else "").strip()

        profile_skills = list(profile.skills or []) if profile else []
        resume_json = (resume.parsed_json or {}) if resume else {}
        resume_skills = list(resume_json.get("skills", []))
        combined_skills = list(dict.fromkeys([*resume_skills, *profile_skills]))
        resume_bullets = [str(b).strip() for b in (resume_json.get("bullets") or []) if str(b).strip()][:4]
        raw_resume_text = (resume.raw_text or "").lower() if resume else ""

        # Real work experience from Profile Experience table
        exp_items: List[str] = []
        edu_items: List[str] = []
        if profile:
            exp_res = await db.execute(
                select(Experience)
                .where(Experience.profile_id == profile.profile_id)
                .order_by(Experience.is_current.desc(), Experience.start_date.desc())
                .limit(3)
            )
            for ex in exp_res.scalars().all():
                bullet = (ex.bullets or [""])[0] if ex.bullets else ""
                summary = f"{ex.title} at {ex.company}"
                if bullet:
                    summary += f" ({bullet[:120]})"
                exp_items.append(summary)

            edu_res = await db.execute(
                select(Education)
                .where(Education.profile_id == profile.profile_id)
                .order_by(Education.end_date.desc())
                .limit(2)
            )
            for ed in edu_res.scalars().all():
                deg = " in ".join(
                    part for part in (ed.degree, ed.field_of_study) if part
                )
                edu_items.append(
                    f"{deg} from {ed.institution}".strip() if deg else ed.institution
                )

        # Determine whether candidate has real experience in resume/profile or is a Fresher
        has_resume_exp = bool(
            re.search(r"\b(work experience|employment|internship|intern|software engineer|developer at)\b", raw_resume_text)
        )
        is_fresher = not exp_items and not has_resume_exp and (yoe is None or yoe <= 0.5)
        extracted_projects = _extract_resume_projects(
            resume.raw_text if resume else "", resume_bullets
        )

        return {
            "full_name": full_name,
            "target_role": target_role,
            "yoe": yoe,
            "is_fresher": is_fresher,
            "location": location,
            "skills": combined_skills,
            "experience": exp_items,
            "education": edu_items,
            "projects": extracted_projects,
            "resume_bullets": resume_bullets,
            "has_resume": bool(resume),
        }

    @staticmethod
    def _compute_analytics(logs: List[OutreachLog]) -> Dict[str, Any]:
        sent_logs = [l for l in logs if l.status != "Draft"]
        total_sent = len(sent_logs)
        total_drafts = sum(1 for l in logs if l.status == "Draft")
        total_replies = sum(1 for l in logs if l.status in ("Replied", "Referred"))
        total_referrals = sum(1 for l in logs if l.status == "Referred")
        pending_followups = sum(
            1 for l in logs if l.status in ("Sent", "Follow-up")
        )
        response_rate = (
            round((total_replies / total_sent) * 100, 1) if total_sent > 0 else 0.0
        )
        referral_rate = (
            round((total_referrals / total_sent) * 100, 1) if total_sent > 0 else 0.0
        )
        return {
            "total_sent": total_sent,
            "total_drafts": total_drafts,
            "total_replies": total_replies,
            "total_referrals": total_referrals,
            "pending_followups": pending_followups,
            "response_rate": response_rate,
            "referral_rate": referral_rate,
        }

    @staticmethod
    async def get_overview(db: AsyncSession, user: User) -> Dict[str, Any]:
        facts = await GrowthOutreachService._collect_candidate_facts(db, user)

        # Tracked jobs with full JD so frontend can personalize
        app_res = await db.execute(
            select(Application, Job, Company)
            .join(Job, Application.job_id == Job.job_id)
            .outerjoin(Company, Job.company_id == Company.company_id)
            .where(
                Application.user_id == user.user_id,
                or_(Job.created_by_user_id.is_(None), Job.created_by_user_id == user.user_id),
            )
            .order_by(Application.applied_at.desc())
            .limit(25)
        )
        tracker_jobs = []
        for app_row, job, company in app_res.all():
            clean_desc = strip_html(job.description or "")
            jd_skills = extract_skills_from_text(f"{job.title}\n{clean_desc}")
            cand_set = {s.lower() for s in facts["skills"]}
            matched = [s for s in jd_skills if s.lower() in cand_set]
            tracker_jobs.append(
                {
                    "job_id": str(job.job_id),
                    "title": job.title,
                    "company_name": (company.name if company else None)
                    or job.company_name
                    or "Company",
                    "location": job.location or "India",
                    "status": app_row.status,
                    "description": clean_desc[:1200],
                    "matched_skills": matched[:8],
                }
            )

        # Contacts
        c_res = await db.execute(
            select(ReferrerContact)
            .where(ReferrerContact.user_id == user.user_id)
            .order_by(ReferrerContact.created_at.desc())
        )
        contact_rows = c_res.scalars().all()

        # Logs
        logs_res = await db.execute(
            select(OutreachLog)
            .where(OutreachLog.user_id == user.user_id)
            .order_by(OutreachLog.created_at.desc())
        )
        log_rows = logs_res.scalars().all()
        now = datetime.utcnow()

        # Count outreach history per contact
        history_by_contact: Dict[str, int] = {}
        for item in log_rows:
            if item.contact_id:
                cid = str(item.contact_id)
                history_by_contact[cid] = history_by_contact.get(cid, 0) + 1

        contacts = [
            {
                "contact_id": str(c.contact_id),
                "name": c.name,
                "designation": c.designation or "",
                "company": c.company,
                "category": c.category,
                "linkedin_url": c.linkedin_url or "",
                "notes": c.notes or "",
                "outreach_count": history_by_contact.get(str(c.contact_id), 0),
                "created_at": c.created_at.isoformat() if c.created_at else None,
            }
            for c in contact_rows
        ]

        outreach_logs = []
        for item in log_rows:
            days_elapsed = (
                max(0, (now - item.created_at).days) if item.created_at else 0
            )
            outreach_logs.append(
                {
                    "log_id": str(item.log_id),
                    "contact_id": str(item.contact_id) if item.contact_id else None,
                    "job_id": str(item.job_id) if item.job_id else None,
                    "company": item.company,
                    "role": item.role,
                    "contact_name": item.contact_name or "",
                    "recipient_designation": item.recipient_designation or "",
                    "recipient_category": item.recipient_category or "Employee",
                    "recipient_linkedin": item.recipient_linkedin or "",
                    "message_type": item.message_type,
                    "tone": item.tone,
                    "variation": item.variation or "Professional",
                    "follow_up_days": item.follow_up_days or 5,
                    "message_body": item.message_body,
                    "status": item.status,
                    "days_elapsed": days_elapsed,
                    "created_at": item.created_at.isoformat() if item.created_at else None,
                }
            )

        analytics = GrowthOutreachService._compute_analytics(log_rows)

        return {
            "candidate": facts,
            "tracker_jobs": tracker_jobs,
            "contacts": contacts,
            "outreach_logs": outreach_logs,
            "analytics": analytics,
        }

    @staticmethod
    async def _call_groq_variations(
        prompt: str, temperature: float = 0.82, email_only: bool = False
    ) -> Optional[Dict[str, str]]:
        groq_key = (settings.GROQ_API_KEY or os.getenv("GROQ_API_KEY", "")).strip()
        if not groq_key:
            return None
        sys_msg = (
            "You are an executive career coach and networking writer. "
            "Write compelling, high-converting, human-sounding cold emails. "
            'Always return a valid JSON object with a single key "professional". '
            "Strictly use only the candidate facts, selected skills, projects, and experience provided. "
            "Never invent companies, projects, degrees, or years of experience."
            if email_only
            else "You are an executive career coach and networking writer. "
            "Write compelling, high-converting, human-sounding referral DMs and networking messages. "
            "Always return a valid JSON object with exactly three string keys: "
            '"professional", "friendly", and "concise". '
            "Strictly use only the candidate facts, selected skills, projects, and experience provided. "
            "Never invent companies, projects, degrees, or years of experience. "
            "If recipient name is missing, address them naturally (e.g. 'Hi there,')."
        )
        async with httpx.AsyncClient(timeout=14.0) as client:
            for model_name in ("llama-3.3-70b-versatile", "llama-3.1-8b-instant"):
                try:
                    resp = await client.post(
                        "https://api.groq.com/openai/v1/chat/completions",
                        headers={"Authorization": f"Bearer {groq_key}"},
                        json={
                            "model": model_name,
                            "response_format": {"type": "json_object"},
                            "messages": [
                                {"role": "system", "content": sys_msg},
                                {"role": "user", "content": prompt},
                            ],
                            "max_tokens": 900,
                            "temperature": temperature,
                        },
                    )
                    if resp.status_code == 200:
                        raw = resp.json()["choices"][0]["message"]["content"]
                        parsed = _extract_json_object(raw)
                        if parsed and parsed.get("professional"):
                            if email_only:
                                return {
                                    "professional": parsed["professional"],
                                    "friendly": "",
                                    "concise": "",
                                }
                            if all(parsed.values()):
                                return parsed
                    else:
                        logger.warning(
                            f"Groq API ({model_name}) returned {resp.status_code}: {resp.text[:200]}"
                        )
                except Exception as exc:
                    logger.warning(f"Groq API ({model_name}) exception: {exc}")
                    continue
        return None

    @staticmethod
    async def generate_outreach(
        db: AsyncSession, user: User, payload: OutreachGenerateRequest
    ) -> Dict[str, Any]:
        facts = await GrowthOutreachService._collect_candidate_facts(db, user)

        # Load Job description if job_id provided (enforce visibility/ownership)
        jd_text = (payload.job_description or "").strip()
        matched_skills: List[str] = []
        if payload.job_id:
            try:
                job_uuid = uuid.UUID(str(payload.job_id))
            except ValueError as exc:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid job ID.") from exc
            j_res = await db.execute(
                select(Job).where(
                    Job.job_id == job_uuid,
                    or_(Job.created_by_user_id.is_(None), Job.created_by_user_id == user.user_id),
                )
            )
            job_obj = j_res.scalar_one_or_none()
            if not job_obj:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
            jd_text = jd_text or strip_html(job_obj.description or "")

        if jd_text:
            jd_skills = extract_skills_from_text(f"{payload.role}\n{jd_text}")
            cand_set = {s.lower() for s in facts["skills"]}
            matched_skills = [s for s in jd_skills if s.lower() in cand_set]

        # Respect explicit user selections from Composer when provided
        if payload.selected_skills is not None:
            top_skills = [s.strip() for s in payload.selected_skills if s.strip()]
        else:
            top_skills = matched_skills[:5] or facts["skills"][:5]

        skills_str = ", ".join(top_skills) if top_skills else "software engineering"
        company = payload.company.strip()
        role = payload.role.strip()
        recipient_name = (payload.contact_name or "").strip()
        first_name = recipient_name.split()[0] if recipient_name else "there"
        recipient_role = (payload.recipient_designation or "").strip()
        recipient_cat = payload.recipient_category or "Employee"
        yoe_str = f"{facts['yoe']:g} years" if facts["yoe"] is not None else ""

        chosen_exp = (
            [e.strip() for e in payload.selected_experience if e.strip()]
            if payload.selected_experience is not None
            else facts["experience"][:2]
        )
        chosen_projects = (
            [p.strip() for p in payload.selected_projects if p.strip()]
            if payload.selected_projects is not None
            else facts.get("projects", [])[:2]
        )
        use_fresher = (
            payload.is_fresher
            if payload.is_fresher is not None
            else (facts.get("is_fresher", False) and not chosen_exp)
        )

        exp_str = "; ".join(chosen_exp)
        proj_str = "; ".join(chosen_projects)
        edu_str = "; ".join(facts["education"][:1])
        exp_level_input = (payload.experience_level or "").strip()
        if exp_level_input:
            exp_status = (
                f"{exp_level_input} (do NOT claim more years than this)"
                if "fresher" in exp_level_input.lower() or "graduate" in exp_level_input.lower()
                else (f"{exp_level_input} — {exp_str}" if exp_str else exp_level_input)
            )
        elif use_fresher:
            exp_status = "Fresher / Recent Graduate (do NOT claim years of industry experience)"
        else:
            exp_status = exp_str or (f"{yoe_str} of experience" if yoe_str else "Hands-on engineering background")

        is_email = payload.message_type == "email"
        msg_kind = {
            "referral": "LinkedIn Referral Request DM",
            "email": "Hiring Manager Cold Email (include a strong Subject: line)",
            "followup": "Polite Follow-Up Message",
        }.get(payload.message_type, "LinkedIn Referral Request DM")

        regen_note = (
            f"\nRegeneration attempt #{payload.regenerate_count}: write a completely fresh opening hook and structure."
            if payload.regenerate_count > 0
            else ""
        )

        if is_email:
            prompt = (
                f"Draft 1 detailed, executive-grade, persuasive {msg_kind} from {facts['full_name']} to {recipient_name or 'the Hiring Manager'} "
                f"({recipient_role or recipient_cat} at {company}) for the role '{role}'.\n\n"
                f"VERIFIED CANDIDATE FACTS (mention ALL selected skills, ALL selected projects, and experience level):\n"
                f"- Name: {facts['full_name']}\n"
                f"- Selected Skills to Mention: {', '.join(top_skills) or 'None listed'}\n"
                f"- Experience Level: {exp_status}\n"
                f"- Selected Projects to Mention: {proj_str or 'None selected'}\n"
                f"- Education: {edu_str or 'Not specified'}\n"
                f"- Job Description Snippet: {jd_text[:500] or 'Not provided'}\n\n"
                f"STYLE RULES:\n"
                f"- Write 3 well-structured paragraphs: (1) Strong opening & role fit, (2) Concrete technical depth mentioning the selected skills, all selected projects, and experience level, (3) Confident call-to-action.\n"
                f"- Zero casual slang.\n"
                f'Return ONLY JSON: {{"professional": "Subject: ...\\n\\n..."}}'
                f"{regen_note}"
            )
        else:
            prompt = (
                f"Draft 3 strong, executive-quality variations of a {msg_kind} from {facts['full_name']} to {recipient_name or 'the recipient'} "
                f"({recipient_role or recipient_cat} at {company}) for the role '{role}'.\n\n"
                f"VERIFIED CANDIDATE FACTS (mention the selected skills, selected projects, and experience level):\n"
                f"- Name: {facts['full_name']}\n"
                f"- Selected Skills to Mention: {', '.join(top_skills) or 'None listed'}\n"
                f"- Experience Level: {exp_status}\n"
                f"- Selected Projects to Mention: {proj_str or 'None selected'}\n"
                f"- Education: {edu_str or 'Not specified'}\n"
                f"- Job Description Snippet: {jd_text[:500] or 'Not provided'}\n\n"
                f"STYLE RULES (CRITICAL):\n"
                f"- Tone must be confident, articulate, and strong—NO casual slang.\n"
                f"- Explicitly reference the selected skills, projects, and experience level.\n"
                f'1. "professional": Polished, executive-grade message with a clear value proposition and direct ask.\n'
                f'2. "friendly": Warm yet professional and poised message suitable for alumni or peers.\n'
                f'3. "concise": High-impact LinkedIn note strictly under 290 characters.\n'
                f'Return ONLY JSON: {{"professional": "...", "friendly": "...", "concise": "..."}}'
                f"{regen_note}"
            )

        temp = 0.95 if payload.regenerate_count > 0 else 0.82
        variations = await GrowthOutreachService._call_groq_variations(
            prompt, temperature=temp, email_only=is_email
        )
        provider = "groq-llm"
        if not variations:
            provider = "grounded-local"
            salutation = f"Hi {first_name}," if recipient_name else "Hi there,"
            formal_salutation = f"Dear {first_name}," if recipient_name else "Hello,"
            bg_phrase = (
                f"as a {exp_level_input.lower()} with strong foundations in {skills_str}"
                if exp_level_input and ("fresher" in exp_level_input.lower() or "graduate" in exp_level_input.lower())
                else (
                    f"with {exp_level_input.lower()} and core skills in {skills_str}"
                    if exp_level_input
                    else (
                        f"as a recent graduate with strong foundations in {skills_str}"
                        if use_fresher
                        else (
                            f"with experience in {exp_str} and core skills in {skills_str}"
                            if exp_str
                            else f"with {yoe_str} of experience specializing in {skills_str}" if yoe_str else f"with hands-on expertise in {skills_str}"
                        )
                    )
                )
            )
            all_projects_str = ", ".join(chosen_projects)
            proj_paragraph = (
                f" In particular, I have built {all_projects_str}, applying {skills_str} to solve real-world engineering problems end-to-end."
                if all_projects_str
                else ""
            )
            variant_idx = payload.regenerate_count % 3

            if is_email:
                email_templates = [
                    (
                        f"Subject: Application for {role} at {company} — {facts['full_name']}\n\n"
                        f"{formal_salutation}\n\n"
                        f"I am writing to express my strong interest in the {role} position at {company}. "
                        f"Coming {bg_phrase}, my technical background aligns closely with what your team is building.\n\n"
                        f"Across my recent work, I have focused heavily on {skills_str}.{proj_paragraph} "
                        f"These experiences have equipped me to ramp up quickly, write clean production code, and collaborate effectively across engineering teams.\n\n"
                        f"I have attached my resume for your review and would welcome the opportunity to discuss how I can contribute to {company}.\n\n"
                        f"Best regards,\n{facts['full_name']}"
                    ),
                    (
                        f"Subject: {role} Candidate ({skills_str}) — {facts['full_name']}\n\n"
                        f"{formal_salutation}\n\n"
                        f"I noticed the {role} opening at {company} and wanted to reach out directly regarding how my background fits your engineering roadmap.\n\n"
                        f"I bring {exp_level_input.lower() if exp_level_input else ('a fresher background' if use_fresher else 'hands-on experience')} specializing in {skills_str}.{proj_paragraph} "
                        f"I enjoy turning complex requirements into reliable, scalable systems.\n\n"
                        f"I would appreciate a brief conversation or the chance to share my resume for your consideration.\n\n"
                        f"Sincerely,\n{facts['full_name']}"
                    ),
                    (
                        f"Subject: Interest in {role} at {company} | {facts['full_name']}\n\n"
                        f"{formal_salutation}\n\n"
                        f"I am reaching out to apply for the {role} role at {company}. With a strong foundation in {skills_str} and {exp_level_input.lower() if exp_level_input else 'hands-on project delivery'}, I am eager to contribute to your team.\n\n"
                        f"{('Key projects I have delivered include ' + all_projects_str + '. ') if all_projects_str else ''}"
                        f"I am confident that my problem-solving approach and technical depth would make an immediate impact at {company}.\n\n"
                        f"Thank you for your time and consideration. I look forward to hearing from you.\n\n"
                        f"Best regards,\n{facts['full_name']}"
                    ),
                ]
                variations = {
                    "professional": email_templates[variant_idx],
                    "friendly": "",
                    "concise": "",
                }
            elif payload.message_type == "followup":
                pro_followups = [
                    (
                        f"{formal_salutation}\n\n"
                        f"I wanted to follow up on my earlier note regarding the {role} opening at {company}. "
                        f"Coming {bg_phrase}, I am confident I can contribute immediately to your engineering team.{proj_paragraph}\n\n"
                        f"Please let me know if you need my resume or any additional details.\n\n"
                        f"Best regards,\n{facts['full_name']}"
                    ),
                    (
                        f"{formal_salutation}\n\n"
                        f"Checking in briefly on my previous message about the {role} position at {company}. "
                        f"Since reaching out, I've continued sharpening my work in {skills_str}{(' across ' + all_projects_str) if all_projects_str else ''}.\n\n"
                        f"I would greatly appreciate a few minutes of your time or any update on the role.\n\n"
                        f"Sincerely,\n{facts['full_name']}"
                    ),
                    (
                        f"{formal_salutation}\n\n"
                        f"I remain very interested in the {role} role at {company} and wanted to resurface my earlier application note. "
                        f"With focused skills in {skills_str}, I'd welcome the chance to be considered.\n\n"
                        f"Thank you for your time,\n{facts['full_name']}"
                    ),
                ]
                friendly_followups = [
                    (
                        f"{salutation}\n\n"
                        f"Just wanted to follow up on my note regarding the {role} opening at {company}. "
                        f"I'd be glad to share my updated resume or job link if helpful.\n\nBest,\n{facts['full_name']}"
                    ),
                    (
                        f"{salutation}\n\n"
                        f"Bumping my earlier message about the {role} role at {company} in case it got buried! "
                        f"Still very keen on joining the team with my background in {skills_str}.\n\nThanks,\n{facts['full_name']}"
                    ),
                    (
                        f"{salutation}\n\n"
                        f"Wanted to check in once more on the {role} position at {company}. "
                        f"Happy to send over my resume or project links anytime!\n\nBest regards,\n{facts['full_name']}"
                    ),
                ]
                concise_followups = [
                    f"{salutation} Following up on the {role} role at {company}. Still very interested—happy to share my resume!",
                    f"{salutation} Quick check-in on my {role} referral request at {company} ({skills_str}). Happy to resend my resume!",
                    f"{salutation} Resurfacing my note for {role} at {company}. Would appreciate any guidance or referral if open!",
                ]
                variations = {
                    "professional": pro_followups[variant_idx],
                    "friendly": friendly_followups[variant_idx],
                    "concise": concise_followups[variant_idx][:290],
                }
            else:
                pro_referrals = [
                    (
                        f"{formal_salutation}\n\n"
                        f"I am reaching out regarding the {role} opening at {company}. Coming {bg_phrase}, my skills align closely with the role's requirements.{proj_paragraph}\n\n"
                        f"If my profile meets the bar, I would be grateful for a referral or any guidance on the hiring process.\n\n"
                        f"Best regards,\n{facts['full_name']}"
                    ),
                    (
                        f"{formal_salutation}\n\n"
                        f"I noticed the {role} position at {company} and believe my technical foundation in {skills_str} is a strong match. "
                        f"{('I recently delivered ' + all_projects_str + ', which gave me hands-on depth in building reliable systems. ') if all_projects_str else ''}"
                        f"I would truly value your referral if you feel my background fits the team's needs.\n\n"
                        f"Sincerely,\n{facts['full_name']}"
                    ),
                    (
                        f"{formal_salutation}\n\n"
                        f"I am preparing to apply for the {role} role at {company} and wanted to connect directly. "
                        f"Bringing {exp_level_input.lower() if exp_level_input else 'hands-on experience'} across {skills_str}"
                        f"{(' and projects such as ' + all_projects_str) if all_projects_str else ''}, I am eager to contribute to {company}.\n\n"
                        f"Would you be open to reviewing my resume for a referral?\n\n"
                        f"Best regards,\n{facts['full_name']}"
                    ),
                ]
                friendly_referrals = [
                    (
                        f"{salutation}\n\n"
                        f"I am reaching out regarding the {role} opening at {company}. I've been focusing on {skills_str}.{proj_paragraph}\n\n"
                        f"If you're open to it, I would really appreciate a referral—happy to send over my resume and job link."
                    ),
                    (
                        f"{salutation}\n\n"
                        f"I saw the {role} role at {company} and noticed your work on the team! "
                        f"With my background {bg_phrase}{(', including ' + all_projects_str) if all_projects_str else ''}, it feels like a great match.\n\n"
                        f"Would you be open to referring me or sharing any quick tips?\n\nBest,\n{facts['full_name']}"
                    ),
                    (
                        f"{salutation}\n\n"
                        f"I'm applying for the {role} position at {company} and wanted to introduce myself. "
                        f"I specialize in {skills_str}{(' and built ' + all_projects_str) if all_projects_str else ''}.\n\n"
                        f"Happy to share my resume if you're open to a referral!\n\nThanks,\n{facts['full_name']}"
                    ),
                ]
                concise_referrals = [
                    f"{salutation} Interested in {role} at {company} ({skills_str}" + (f"; built {chosen_projects[0]}" if chosen_projects else "") + "). Open to referring me? Happy to share my resume.",
                    f"{salutation} Applying for {role} at {company} with {skills_str}. Would appreciate a quick referral if my profile fits!",
                    f"{salutation} Reaching out about {role} at {company}. Skilled in {skills_str}" + (f" ({chosen_projects[0]})" if chosen_projects else "") + "—open to referring me?",
                ]
                variations = {
                    "professional": pro_referrals[variant_idx],
                    "friendly": friendly_referrals[variant_idx],
                    "concise": concise_referrals[variant_idx][:290],
                }

        return {
            "variations": variations,
            "message": variations["professional"],
            "matched_skills": matched_skills,
            "provider": provider,
        }

    @staticmethod
    async def generate_followup(
        db: AsyncSession, user: User, payload: FollowupGenerateRequest
    ) -> Dict[str, Any]:
        res = await db.execute(
            select(OutreachLog).where(
                OutreachLog.log_id == payload.log_id,
                OutreachLog.user_id == user.user_id,
            )
        )
        log = res.scalar_one_or_none()
        if not log:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Outreach log not found."
            )

        facts = await GrowthOutreachService._collect_candidate_facts(db, user)
        first_name = (log.contact_name or "").split()[0] if log.contact_name else "there"

        prompt = (
            f"Draft 3 strong, polite, executive-quality variations of a {payload.cadence_days}-day follow-up message "
            f"from {facts['full_name']} to {log.contact_name or 'the recipient'} at {log.company} regarding '{log.role}'.\n"
            f"Previous message sent: {log.message_body[:350]}\n\n"
            f'Return ONLY JSON: {{"professional": "...", "friendly": "...", "concise": "..."}} '
            f"(no casual slang; concise must be under 280 chars)."
        )
        variations = await GrowthOutreachService._call_groq_variations(prompt, temperature=0.85)
        provider = "groq-llm"
        if not variations:
            provider = "grounded-local"
            salutation = f"Hi {first_name}," if log.contact_name else "Hi there,"
            formal_salutation = f"Dear {first_name}," if log.contact_name else "Hello,"
            variations = {
                "professional": (
                    f"{formal_salutation}\n\n"
                    f"I hope you are doing well. I am following up on my note from {payload.cadence_days} days ago "
                    f"regarding the {log.role} opening at {log.company}. I remain very interested in contributing to the team—please let me know if you need my resume or any additional details.\n\n"
                    f"Best regards,\n{facts['full_name']}"
                ),
                "friendly": (
                    f"{salutation}\n\n"
                    f"Just wanted to gently check in on my note from {payload.cadence_days} days ago about the "
                    f"{log.role} role at {log.company}. Happy to share my updated resume or job link if helpful.\n\nBest,\n{facts['full_name']}"
                ),
                "concise": (
                    f"{salutation} Following up ({payload.cadence_days}d check-in) on my note for {log.role} at {log.company}. "
                    f"Still very interested—happy to share my resume!"
                )[:280],
            }

        return {
            "log_id": str(log.log_id),
            "cadence_days": payload.cadence_days,
            "variations": variations,
            "provider": provider,
        }

    @staticmethod
    async def create_outreach_log(
        db: AsyncSession, user: User, payload: OutreachCreateRequest
    ) -> Dict[str, Any]:
        if payload.contact_id:
            c_res = await db.execute(
                select(ReferrerContact).where(
                    ReferrerContact.contact_id == payload.contact_id,
                    ReferrerContact.user_id == user.user_id,
                )
            )
            if not c_res.scalar_one_or_none():
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Referrer contact not found.",
                )
        if payload.job_id:
            j_res = await db.execute(
                select(Job).where(
                    Job.job_id == payload.job_id,
                    or_(Job.created_by_user_id.is_(None), Job.created_by_user_id == user.user_id),
                )
            )
            if not j_res.scalar_one_or_none():
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Target job not found.",
                )
        safe_status = payload.status if payload.status in VALID_STATUSES else "Sent"
        safe_cat = (
            payload.recipient_category
            if payload.recipient_category in VALID_CATEGORIES
            else "Employee"
        )
        log = OutreachLog(
            user_id=user.user_id,
            contact_id=payload.contact_id or None,
            job_id=payload.job_id or None,
            company=payload.company.strip(),
            role=payload.role.strip(),
            contact_name=(payload.contact_name or "").strip() or None,
            recipient_designation=(payload.recipient_designation or "").strip() or None,
            recipient_category=safe_cat,
            recipient_linkedin=(payload.recipient_linkedin or "").strip() or None,
            message_type=payload.message_type.strip(),
            tone=payload.tone.strip(),
            variation=payload.variation.strip() or "Professional",
            follow_up_days=payload.follow_up_days,
            message_body=payload.message_body.strip(),
            status=safe_status,
        )
        db.add(log)
        await db.commit()
        await db.refresh(log)
        return {
            "log_id": str(log.log_id),
            "contact_id": str(log.contact_id) if log.contact_id else None,
            "job_id": str(log.job_id) if log.job_id else None,
            "company": log.company,
            "role": log.role,
            "contact_name": log.contact_name or "",
            "recipient_designation": log.recipient_designation or "",
            "recipient_category": log.recipient_category or "Employee",
            "recipient_linkedin": log.recipient_linkedin or "",
            "message_type": log.message_type,
            "tone": log.tone,
            "variation": log.variation or "Professional",
            "follow_up_days": log.follow_up_days or 5,
            "message_body": log.message_body,
            "status": log.status,
            "days_elapsed": 0,
            "created_at": log.created_at.isoformat() if log.created_at else None,
        }

    @staticmethod
    async def update_outreach_status(
        db: AsyncSession, user: User, log_id: str, new_status: str
    ) -> Dict[str, Any]:
        if new_status not in VALID_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Status must be one of: {', '.join(VALID_STATUSES)}.",
            )
        res = await db.execute(
            select(OutreachLog).where(
                OutreachLog.log_id == log_id, OutreachLog.user_id == user.user_id
            )
        )
        log = res.scalar_one_or_none()
        if not log:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Outreach log not found."
            )
        log.status = new_status
        log.updated_at = datetime.utcnow()
        await db.commit()
        return {"log_id": str(log.log_id), "status": log.status}

    @staticmethod
    async def delete_outreach_log(
        db: AsyncSession, user: User, log_id: str
    ) -> Dict[str, Any]:
        res = await db.execute(
            select(OutreachLog).where(
                OutreachLog.log_id == log_id, OutreachLog.user_id == user.user_id
            )
        )
        log = res.scalar_one_or_none()
        if log:
            await db.delete(log)
            await db.commit()
        return {"deleted": True}

    @staticmethod
    async def create_contact(
        db: AsyncSession, user: User, payload: ContactCreateRequest
    ) -> Dict[str, Any]:
        safe_cat = (
            payload.category if payload.category in VALID_CATEGORIES else "Employee"
        )
        contact = ReferrerContact(
            user_id=user.user_id,
            name=payload.name.strip(),
            designation=(payload.designation or "").strip() or None,
            company=payload.company.strip(),
            category=safe_cat,
            linkedin_url=(payload.linkedin_url or "").strip() or None,
            notes=(payload.notes or "").strip() or None,
        )
        db.add(contact)
        await db.commit()
        await db.refresh(contact)
        return {
            "contact_id": str(contact.contact_id),
            "name": contact.name,
            "designation": contact.designation or "",
            "company": contact.company,
            "category": contact.category,
            "linkedin_url": contact.linkedin_url or "",
            "notes": contact.notes or "",
            "outreach_count": 0,
            "created_at": contact.created_at.isoformat() if contact.created_at else None,
        }

    @staticmethod
    async def delete_contact(
        db: AsyncSession, user: User, contact_id: str
    ) -> Dict[str, Any]:
        res = await db.execute(
            select(ReferrerContact).where(
                ReferrerContact.contact_id == contact_id,
                ReferrerContact.user_id == user.user_id,
            )
        )
        contact = res.scalar_one_or_none()
        if contact:
            await db.delete(contact)
            await db.commit()
        return {"deleted": True}
