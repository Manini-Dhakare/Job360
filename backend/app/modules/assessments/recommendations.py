"""Resume & Target-Role Quiz Recommendation Engine (IT, Core Engineering, Business & Custom)."""
import re
from typing import Any, Dict, List, Optional, Sequence

from app.modules.assessments.ai_generator import build_custom_quiz_identity

TECH_TRACK_RULES: List[Dict[str, Any]] = [
    {
        "quiz_id": "python",
        "title": "Python",
        "skill": "Python",
        "patterns": (r"\bpython\b", r"\bfastapi\b", r"\bdjango\b", r"\bflask\b", r"\bpytest\b", r"\bpandas\b"),
    },
    {
        "quiz_id": "sql",
        "title": "SQL",
        "skill": "SQL",
        "patterns": (r"\bsql\b", r"\bpostgresql\b", r"\bpostgres\b", r"\bmysql\b", r"\bsqlite\b", r"\brdbms\b"),
    },
    {
        "quiz_id": "aiml",
        "title": "AI / ML",
        "skill": "AI/ML",
        "patterns": (
            r"\bpytorch\b",
            r"\btensorflow\b",
            r"\bscikit-learn\b",
            r"\bsklearn\b",
            r"\blangchain\b",
            r"\bllm\b",
            r"\bnlp\b",
            r"\brag\b",
            r"\bmachine learning\b",
            r"\bdeep learning\b",
            r"\bai/ml\b",
            r"\bai\s+engineer\b",
            r"\bml\s+engineer\b",
            r"\bdata scientist\b",
        ),
    },
    {
        "quiz_id": "react",
        "title": "React",
        "skill": "React",
        "patterns": (r"\breact\b", r"\breact\.?js\b", r"\bnext\.?js\b", r"\bnextjs\b", r"\bfrontend\b"),
    },
    {
        "quiz_id": "java",
        "title": "Java",
        "skill": "Java",
        "patterns": (r"\bjava\b", r"\bspring\s*boot\b", r"\bhibernate\b", r"\bjvm\b", r"\bmaven\b"),
    },
    {
        "quiz_id": "devops",
        "title": "DevOps",
        "skill": "DevOps & Cloud",
        "patterns": (
            r"\bdocker\b",
            r"\bkubernetes\b",
            r"\bk8s\b",
            r"\bterraform\b",
            r"\bci/cd\b",
            r"\bgithub actions\b",
            r"\bdevops\b",
            r"\bsre\b",
            r"\baws\b",
            r"\bazure\b",
            r"\bgcp\b",
        ),
    },
    {
        "quiz_id": "qa",
        "title": "QA & Testing",
        "skill": "QA & Testing",
        "patterns": (
            r"\bqa\b",
            r"\bquality assurance\b",
            r"\bplaywright\b",
            r"\bselenium\b",
            r"\bcypress\b",
            r"\bautomation testing\b",
            r"\bunit testing\b",
            r"\btest engineer\b",
            r"\bsdet\b",
        ),
    },
    {
        "quiz_id": "dsa",
        "title": "DSA",
        "skill": "DSA",
        "patterns": (
            r"\bdata structures\b",
            r"\balgorithms\b",
            r"\bdsa\b",
            r"\bleetcode\b",
            r"\bsystem design\b",
            r"\bsoftware engineer\b",
            r"\bbackend engineer\b",
        ),
    },
]

CORE_TRACK_RULES: List[Dict[str, Any]] = [
    {
        "quiz_id": "mechanical",
        "title": "Mechanical",
        "skill": "Mechanical Engineering",
        "patterns": (
            r"\bmechanical\b",
            r"\bsolidworks\b",
            r"\bautocad\b",
            r"\bansys\b",
            r"\bcatia\b",
            r"\bcreo\b",
            r"\bgd&t\b",
            r"\bthermodynamics\b",
            r"\bfluid mechanics\b",
            r"\bhvac\b",
            r"\bmanufacturing\b",
            r"\bcnc\b",
        ),
    },
    {
        "quiz_id": "ece",
        "title": "ECE (Electronics)",
        "skill": "ECE & Electronics",
        "patterns": (
            r"\bece\b",
            r"\belectronics and communication\b",
            r"\bembedded\b",
            r"\bvlsi\b",
            r"\bverilog\b",
            r"\bvhdl\b",
            r"\bmicrocontroller\b",
            r"\bstm32\b",
            r"\barduino\b",
            r"\bpcb\b",
            r"\bfpga\b",
            r"\bi2c\b",
            r"\bspi\b",
            r"\bsignal processing\b",
        ),
    },
    {
        "quiz_id": "civil",
        "title": "Civil",
        "skill": "Civil Engineering",
        "patterns": (
            r"\bcivil\b",
            r"\bstaad\b",
            r"\betabs\b",
            r"\brevit\b",
            r"\bstructural\b",
            r"\brcc\b",
            r"\bconcrete\b",
            r"\bgeotechnical\b",
            r"\bsurveying\b",
            r"\bboq\b",
            r"\bsite engineer\b",
            r"\bconstruction\b",
        ),
    },
    {
        "quiz_id": "electrical",
        "title": "Electrical (EEE)",
        "skill": "Electrical Engineering",
        "patterns": (
            r"\beee\b",
            r"\belectrical\b",
            r"\bpower systems\b",
            r"\btransformer\b",
            r"\bswitchgear\b",
            r"\bplc\b",
            r"\bscada\b",
            r"\bsubstation\b",
            r"\bmotor control\b",
            r"\bvfd\b",
            r"\bhigh voltage\b",
        ),
    },
]

BUSINESS_TRACK_RULES: List[Dict[str, Any]] = [
    {
        "quiz_id": "hr",
        "title": "HR & Recruiting",
        "skill": "HR & Talent Acquisition",
        "patterns": (
            r"\bhuman resources\b",
            r"\bhr\b",
            r"\btalent acquisition\b",
            r"\brecruit(?:er|ing|ment)\b",
            r"\bonboarding\b",
            r"\bpayroll\b",
            r"\bpeople operations\b",
        ),
    },
    {
        "quiz_id": "finance",
        "title": "Finance & Accounting",
        "skill": "Finance & Accounting",
        "patterns": (
            r"\bfinance\b",
            r"\baccounting\b",
            r"\bfinancial\b",
            r"\bfp&a\b",
            r"\baudit(?:ing)?\b",
            r"\btaxation\b",
            r"\bchartered accountant\b",
            r"\btally\b",
        ),
    },
    {
        "quiz_id": "marketing",
        "title": "Digital Marketing",
        "skill": "Digital Marketing",
        "patterns": (
            r"\bdigital marketing\b",
            r"\bmarketing\b",
            r"\bseo\b",
            r"\bsem\b",
            r"\bsocial media\b",
            r"\bcontent strategy\b",
            r"\bcampaign\b",
            r"\bbrand management\b",
        ),
    },
    {
        "quiz_id": "sales",
        "title": "Sales & BD",
        "skill": "Sales & Business Development",
        "patterns": (
            r"\bb2b sales\b",
            r"\bsales\b",
            r"\bbusiness development\b",
            r"\baccount executive\b",
            r"\baccount manager\b",
            r"\bcrm\b",
            r"\blead generation\b",
        ),
    },
    {
        "quiz_id": "operations",
        "title": "Operations & Supply Chain",
        "skill": "Operations & Supply Chain",
        "patterns": (
            r"\bsupply chain\b",
            r"\blogistics\b",
            r"\bprocurement\b",
            r"\binventory\b",
            r"\boperations manager\b",
            r"\bvendor management\b",
            r"\bsix sigma\b",
            r"\bquality control\b",
        ),
    },
]


def _count_matches(text: str, patterns: Sequence[str]) -> int:
    if not text:
        return 0
    return sum(1 for pat in patterns if re.search(pat, text, flags=re.IGNORECASE))


def _score_track_group(
    rules: Sequence[Dict[str, Any]],
    *,
    skills_text: str,
    role_text: str,
    body_text: str,
    target_role: Optional[str],
    headline: Optional[str],
    earned_badges_by_quiz_id: Dict[str, Dict[str, Any]],
) -> List[tuple[int, Dict[str, Any]]]:
    scored: List[tuple[int, Dict[str, Any]]] = []
    for rule in rules:
        skill_hits = _count_matches(skills_text, rule["patterns"])
        role_hits = _count_matches(role_text, rule["patterns"])
        raw_hits = _count_matches(body_text, rule["patterns"])
        total_score = skill_hits * 4 + role_hits * 3 + raw_hits
        if total_score <= 0:
            continue

        if skill_hits > 0 and role_hits > 0:
            reason = f"Listed in resume & matches target role ({target_role or headline})"
        elif role_hits > 0:
            reason = f"Matches your target role ({target_role or headline})"
        elif skill_hits > 0:
            reason = "Listed in your uploaded resume"
        else:
            reason = "Detected in your resume background"

        badge_info = earned_badges_by_quiz_id.get(rule["quiz_id"])
        scored.append(
            (
                total_score + (0 if badge_info else 2),
                {
                    "kind": "track",
                    "quiz_id": rule["quiz_id"],
                    "title": rule["title"],
                    "skill": rule["skill"],
                    "custom_skill": None,
                    "reason": reason,
                    "verified": bool(badge_info),
                    "best_score": badge_info["best_score"] if badge_info else None,
                },
            )
        )
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return scored


def build_resume_recommendations(
    *,
    skills: Sequence[str],
    target_role: Optional[str],
    headline: Optional[str],
    raw_text: Optional[str],
    resume_title: Optional[str],
    has_resume: bool,
    earned_badges_by_quiz_id: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    """Compute IT, Core Engineering, Business & Custom assessment recommendations."""
    clean_skills = [str(s).strip() for s in (skills or []) if str(s).strip()]
    skills_text = " , ".join(clean_skills)
    role_text = " ".join(filter(None, [target_role or "", headline or ""])).strip()
    body_text = (raw_text or "")[:12000]

    common_kwargs = {
        "skills_text": skills_text,
        "role_text": role_text,
        "body_text": body_text,
        "target_role": target_role,
        "headline": headline,
        "earned_badges_by_quiz_id": earned_badges_by_quiz_id,
    }

    tech_scored = _score_track_group(TECH_TRACK_RULES, **common_kwargs)
    core_scored = _score_track_group(CORE_TRACK_RULES, **common_kwargs)
    biz_scored = _score_track_group(BUSINESS_TRACK_RULES, **common_kwargs)

    top_tech_score = tech_scored[0][0] if tech_scored else 0
    top_core_score = core_scored[0][0] if core_scored else 0
    top_biz_score = biz_scored[0][0] if biz_scored else 0

    aptitude_badge = earned_badges_by_quiz_id.get("aptitude")
    aptitude_card = {
        "kind": "track",
        "quiz_id": "aptitude",
        "title": "Aptitude & Communication",
        "skill": "Aptitude & Workplace Communication",
        "custom_skill": None,
        "reason": "Recommended quantitative, logic & workplace communication prep",
        "verified": bool(aptitude_badge),
        "best_score": aptitude_badge["best_score"] if aptitude_badge else None,
    }

    recommendations: List[Dict[str, Any]] = []
    if top_core_score >= top_tech_score and top_core_score >= top_biz_score and core_scored:
        domain_type = "core"
        default_stream = "core"
        recommendations = [item for _, item in core_scored[:2]]
        if biz_scored:
            recommendations.append(biz_scored[0][1])
        else:
            recommendations.append(aptitude_card)
    elif top_biz_score > top_tech_score and biz_scored:
        domain_type = "non_tech"
        default_stream = "business"
        recommendations = [item for _, item in biz_scored[:2]] + [aptitude_card]
    elif tech_scored:
        domain_type = "tech"
        default_stream = "it"
        recommendations = [item for _, item in tech_scored[:3]]
    elif role_text:
        domain_type = "non_tech"
        default_stream = "custom"
        role_clean = (target_role or headline or "").strip()[:80]
        custom_qid, _, custom_skill_label = build_custom_quiz_identity(role_clean, None)
        badge_info = earned_badges_by_quiz_id.get(custom_qid)
        recommendations = [
            {
                "kind": "custom",
                "quiz_id": custom_qid,
                "title": role_clean,
                "skill": custom_skill_label,
                "custom_skill": role_clean,
                "reason": "Tailored directly to your target role",
                "verified": bool(badge_info),
                "best_score": badge_info["best_score"] if badge_info else None,
            },
            aptitude_card,
        ]
    else:
        domain_type = "none"
        default_stream = "it"

    return {
        "has_resume": has_resume,
        "resume_title": resume_title,
        "target_role": target_role or headline,
        "domain_type": domain_type,
        "default_stream": default_stream,
        "extracted_skills": clean_skills[:20],
        "recommendations": recommendations,
    }
