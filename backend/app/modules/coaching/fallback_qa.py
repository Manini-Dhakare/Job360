"""Intent-aware local Q&A, study plan, and conversational fallback helpers for AI Career Copilot."""
import re
from typing import List, Optional, Sequence, Tuple

from app.modules.profiles.models import Profile
from app.modules.resumes.models import Resume

GREETING_OR_COURTESY_RE = re.compile(
    r"^(?:"
    r"(?:hi+|hai+|hlo+|hlw|helo+|hello+|hey+|hy+|hola|namaste|yo|sup|gm|ge|"
    r"good\s+(?:morning|afternoon|evening)|"
    r"how\s+(?:are\s+you|r\s+u)|what'?s\s+up|whats\s+up|"
    r"who\s+are\s+you|what\s+can\s+you\s+do|help(?:\s+me)?)"
    r"(?:\s+(?:there|coach|copilot|ai|bot|bro|mate|sir|ma'?am|team|"
    r"(?:i['’]?m|i\s+am)\s+[a-z\s]{1,30}))?"
    r"|"
    r"(?:ok(?:ay)?|k+|cool|great|nice|awesome|alright|got\s+it|understood|noted|"
    r"appreciated|cheers|bye|goodbye|see\s+(?:you|ya))[!.,?\s]*"
    r"|"
    r"(?:ok(?:ay)?[,\s]+)?(?:thank(?:s|\s*you|\s*u)(?:\s+(?:so\s+much|a\s+lot|very\s+much|"
    r"for\s+(?:the\s+|your\s+)?(?:help|info|advice|reply|response)))?|ty|thx)"
    r")[!.,?\s]*$",
    re.IGNORECASE,
)

_CLOSING_COURTESY_RE = re.compile(
    r"^(?:(?:ok(?:ay)?|k+|cool|great|nice|awesome|alright|got\s+it|understood|noted|"
    r"appreciated|cheers|bye|goodbye|see\s+(?:you|ya))[,\s]*|"
    r"(?:ok(?:ay)?[,\s]+)?(?:thank(?:s|\s*you|\s*u)(?:\s+(?:so\s+much|a\s+lot|very\s+much|"
    r"for\s+(?:the\s+|your\s+)?(?:help|info|advice|reply|response)))?|ty|thx))[!.,?\s]*$",
    re.IGNORECASE,
)

_OUTREACH_RE = re.compile(
    r"\b(linkedin\s*(?:dm|message|note)|referral\s*(?:dm|message|email)|cold\s*(?:email|outreach|dm)|"
    r"cover\s*letter|follow[\s-]*up\s*email|hiring\s*manager\s*email|outreach\s*(?:message|email))\b",
    re.IGNORECASE,
)

_INTERVIEW_QA_RE = re.compile(
    r"\b(interview|questions?|q\s*&\s*a|qa|answers?|mock|behavioral|behavioural|hr\s+round|"
    r"technical\s+round|coding\s+round|tell\s+me\s+about\s+yourself|why\s+should\s+we\s+hire|"
    r"strengths?\s+and\s+weakness|ask\s+me|practice\s+questions?)\b",
    re.IGNORECASE,
)

_PREP_PLAN_RE = re.compile(
    r"\b(?:pr[ae]p[ae]?r[a-z]*|prep\w*|study\w*|revis\w*|learning)\s+(?:plan|schedule|roadmap|guide)s?\b|"
    r"\b(?:roadmap|study\s+plan|prep\s+plan|preparation|prepration|preprrattion|"
    r"what\s+(?:should|to)\s+(?:learn|revise|study|prepare)|day\s*\d+|week\s*\d+)\b",
    re.IGNORECASE,
)

_OFFER_SALARY_RE = re.compile(
    r"\b(offer|bond|lpa|ctc|salary|compensation|package|negotiat(?:e|ion)|startup\s+vs)\b",
    re.IGNORECASE,
)

_STRATEGY_RE = re.compile(
    r"\b(job\s*search|career\s*(?:plan|strategy|switch|transition|change|advice|path)|"
    r"how\s+to\s+(?:get|find|land)\s+(?:a\s+)?job|next\s+steps?|where\s+to\s+apply)\b",
    re.IGNORECASE,
)

_CONCEPT_EXPLAIN_RE = re.compile(
    r"^\s*(?:what\s+(?:is|are)|what's|explain|define|difference\s+between|how\s+does|compare)\b",
    re.IGNORECASE,
)

_OFFTOPIC_WORDS_RE = re.compile(
    r"\b(joke|poem|story|movie|song|lyrics|cricket|football|soccer|weather|recipe|horoscope|astrology|prime\s+minister|president|election|politics)\b",
    re.IGNORECASE,
)

_QA_BANK: dict[str, List[Tuple[str, str]]] = {
    "python": [
        (
            "What is the difference between a list and a tuple in Python, and when do you use each?",
            "Lists are mutable (`[]`) and suited for collections that grow or change. Tuples are immutable (`()`), slightly more memory-efficient, hashable when containing immutable items, and ideal for fixed records or dictionary keys.",
        ),
        (
            "How does Python's GIL affect concurrency, and how do you choose between threading, multiprocessing, and asyncio?",
            "The Global Interpreter Lock (GIL) allows only one thread to execute Python bytecode at a time per process. Use `asyncio` or `threading` for I/O-bound tasks (APIs, DB calls) and `multiprocessing` for CPU-bound workloads.",
        ),
        (
            "What are decorators and generators in Python, and why are they useful?",
            "Decorators wrap functions to add cross-cutting behavior (logging, auth, caching) cleanly. Generators (`yield`) produce items lazily one at a time, keeping memory usage constant on large datasets or streams.",
        ),
    ],
    "devops": [
        (
            "How do you design a reliable CI/CD pipeline from commit to production?",
            "Structure stages as: lint & static analysis -> unit/integration tests -> build & tag immutable container image -> security scan -> deploy to staging with smoke tests -> gated/canary production rollout with automated health checks and rollback.",
        ),
        (
            "What is the difference between `COPY` and `ADD` in a Dockerfile, and how do you optimize image size?",
            "`COPY` simply copies local files/directories, while `ADD` also extracts tarballs and fetches URLs (`COPY` is preferred for predictability). Optimize images with multi-stage builds, slim/alpine base images, `.dockerignore`, and combining `RUN` layers.",
        ),
        (
            "How does Terraform manage state, and how do you handle state locking and drift?",
            "Terraform tracks real infrastructure in a state file (`terraform.tfstate`). Store it in a remote backend (e.g., S3 + DynamoDB locking) for team safety, and run `terraform plan` / refresh regularly to detect and reconcile configuration drift.",
        ),
        (
            "How do you secure secrets in Jenkins and AWS deployments?",
            "Never commit secrets to Git. Store them in Jenkins Credentials or AWS Secrets Manager / Parameter Store, inject them at runtime via IAM roles (IRSA/EC2 instance profiles) with least-privilege permissions, and mask logs.",
        ),
    ],
    "aws": [
        (
            "How do Security Groups differ from Network ACLs (NACLs) in AWS VPC?",
            "Security Groups operate at the instance/ENI level, are stateful (return traffic is automatically allowed), and support allow rules only. NACLs operate at the subnet level, are stateless (must allow both inbound and outbound), and evaluate numbered allow/deny rules in order.",
        ),
        (
            "What is the principle of least privilege in AWS IAM, and how do you apply it?",
            "Grant each user, service, or role only the exact actions and resources required—prefer IAM roles with temporary STS credentials over long-lived access keys, scope policies to specific ARNs, and enforce MFA.",
        ),
    ],
    "backend": [
        (
            "How do you make REST API endpoints idempotent, and why does it matter?",
            "GET, PUT, and DELETE should be idempotent (repeating the request yields the same server state). For POST (e.g., payments or order creation), accept an `Idempotency-Key` header and deduplicate retries safely on the server.",
        ),
        (
            "How do you diagnose and optimize a slow SQL query?",
            "Inspect the execution plan with `EXPLAIN ANALYZE`, look for sequential scans on large tables, add composite indexes matching `WHERE`/`JOIN`/`ORDER BY` columns, avoid `SELECT *`, and eliminate N+1 query loops.",
        ),
        (
            "What is the difference between authentication and authorization, and how do JWTs fit in?",
            "Authentication verifies who the user is (e.g., login credentials); authorization verifies what they are allowed to do (RBAC/ABAC). Short-lived signed JWT access tokens carry verified identity claims, paired with revocable refresh tokens.",
        ),
    ],
    "frontend": [
        (
            "How do `useMemo`, `useCallback`, and `React.memo` help performance, and when should you avoid overusing them?",
            "`React.memo` skips re-rendering a child when props are shallowly equal; `useMemo` caches expensive computed values; `useCallback` stabilizes function references. Use them only when profiling shows real re-render cost, as overuse adds complexity.",
        ),
        (
            "Explain the JavaScript event loop (call stack, microtasks, macrotasks).",
            "Synchronous code runs on the call stack first. After each call stack clears, the runtime drains the entire microtask queue (`Promise.then`, `queueMicrotask`) before executing the next macrotask (`setTimeout`, UI events).",
        ),
    ],
    "aiml": [
        (
            "What is the bias-variance tradeoff, and how do you fix high variance (overfitting)?",
            "High bias causes underfitting (model too simple); high variance causes overfitting (memorizing training noise). Reduce overfitting with more quality data, cross-validation, regularization (L1/L2/dropout), early stopping, or simpler models.",
        ),
        (
            "When should you prioritize Precision vs. Recall vs. F1-score?",
            "Prioritize Precision when false positives are costly (spam filter, fraud alert blocks). Prioritize Recall when false negatives are costly (cancer screening, critical failure detection). Use F1 when classes are imbalanced and both matter.",
        ),
        (
            "How does a RAG (Retrieval-Augmented Generation) pipeline reduce LLM hallucinations?",
            "RAG retrieves relevant, verified chunks from a vector/hybrid index at query time and injects them into the prompt context so the LLM grounds its answer in real documents rather than parametric memory alone.",
        ),
    ],
    "system_design": [
        (
            "How would you design an API rate limiter?",
            "Use Redis with atomic Lua scripts implementing a Token Bucket or Sliding Window Counter keyed by user/IP/API key, returning `429 Too Many Requests` with `Retry-After` headers while failing open or gracefully if the cache degrades.",
        ),
        (
            "How do you scale a read-heavy backend service cleanly?",
            "Add CDN/edge caching for static responses, Redis read-through caching for hot data, database read replicas with connection pooling, pagination, and async queues (Kafka/Celery) for heavy writes or notifications.",
        ),
    ],
    "behavioral": [
        (
            "Tell me about yourself.",
            "Use a 60–90 second Present-Past-Future pitch: summarize your current role/focus and core strengths, highlight 1–2 concrete projects or outcomes from your background, and connect why you are excited about this target role.",
        ),
        (
            "Describe a challenging bug or production issue you resolved.",
            "Use **STAR**: **Situation** (what broke and impact), **Task** (your ownership), **Action** (how you reproduced, isolated logs/metrics, fixed root cause, and added tests/alerts), and **Result** (system stability restored and future recurrence prevented).",
        ),
        (
            "Why should we hire you for this role?",
            "Match 2–3 core requirements from the Job Description directly to your verified skills and past deliverables, emphasizing ownership, fast learning, and how you can contribute from week one.",
        ),
    ],
}

_TOPIC_MATCHERS: List[Tuple[str, re.Pattern[str]]] = [
    ("devops", re.compile(r"\b(devops|sre|ci/?cd|docker|kubernetes|k8s|terraform|jenkins|ansible|pipeline|container)\b", re.IGNORECASE)),
    ("aws", re.compile(r"\b(aws|cloud|vpc|iam|ec2|ecs|eks|s3|lambda|azure|gcp)\b", re.IGNORECASE)),
    ("python", re.compile(r"\b(python|fastapi|django|flask|pytest|asyncio|pandas)\b", re.IGNORECASE)),
    ("backend", re.compile(r"\b(backend|back[\s-]*end|api|rest|sql|postgres|mysql|database|redis|jwt|auth|microservices?)\b", re.IGNORECASE)),
    ("frontend", re.compile(r"\b(frontend|front[\s-]*end|react|next\.?js|typescript|javascript|css|html|ui)\b", re.IGNORECASE)),
    ("aiml", re.compile(r"\b(ai/?ml|aiml|machine\s+learning|deep\s+learning|llm|rag|nlp|pytorch|data\s+scien|ml\s+engineer)\b", re.IGNORECASE)),
    ("system_design", re.compile(r"\b(system\s+design|scalability|architecture|distributed|load\s+balancer|rate\s+limit)\b", re.IGNORECASE)),
    ("behavioral", re.compile(r"\b(behavioral|behavioural|hr|star|soft\s+skills|tell\s+me\s+about\s+yourself|strengths?|weakness|conflict|why\s+should\s+we\s+hire)\b", re.IGNORECASE)),
]


def _extract_verified_skills(resume: Optional[Resume]) -> List[str]:
    if not resume or not isinstance(resume.parsed_json, dict):
        return []
    skills = resume.parsed_json.get("skills")
    return [str(s).strip() for s in skills if str(s).strip()] if isinstance(skills, list) else []


def _detect_topics(text: str, skills: Sequence[str], attachment_context: str = "") -> List[str]:
    """Infer matching Q&A topic buckets from prompt, attachments, or verified resume skills."""
    matched: List[str] = []
    for key, pattern in _TOPIC_MATCHERS:
        if pattern.search(text):
            matched.append(key)

    if not matched and attachment_context:
        for key, pattern in _TOPIC_MATCHERS:
            if key != "behavioral" and pattern.search(attachment_context):
                matched.append(key)

    if not matched and skills:
        skill_blob = " ".join(skills)
        for key, pattern in _TOPIC_MATCHERS:
            if key != "behavioral" and pattern.search(skill_blob):
                matched.append(key)

    if not matched:
        matched = ["backend", "python", "behavioral"]
    elif "behavioral" not in matched and len(matched) <= 2:
        matched.append("behavioral")
    return matched


def _requested_qa_count(text: str, default: int = 5) -> int:
    m = re.search(r"\b(\d{1,2})\s+(?:\w+\s+){0,2}(?:questions?|q&a)\b", text, re.IGNORECASE)
    if m:
        return max(1, min(int(m.group(1)), 10))
    if re.search(r"\b(all|comprehensive|full|top)\b", text, re.IGNORECASE):
        return 6
    return default


_CONTINUATION_WORDS_RE = re.compile(
    r"\b(ok|okay|yes|yeah|yep|no|nope|sure|please|help|go|ahead|continue|more|tell|why|how|what)\b",
    re.IGNORECASE,
)


def is_unclear_short_input(text: str) -> bool:
    """Detect very short, ambiguous, or typo inputs with no clear career/question intent."""
    stripped = text.strip()
    if not stripped or "?" in stripped or GREETING_OR_COURTESY_RE.match(stripped):
        return False
    words = re.findall(r"[a-zA-Z0-9]+", stripped)
    if not words or len(words) > 2 or len(stripped) > 16:
        return False
    if _CONTINUATION_WORDS_RE.search(stripped):
        return False
    if any(p.search(stripped) for _, p in _TOPIC_MATCHERS):
        return False
    if (
        _INTERVIEW_QA_RE.search(stripped)
        or _PREP_PLAN_RE.search(stripped)
        or _OFFER_SALARY_RE.search(stripped)
        or _STRATEGY_RE.search(stripped)
        or _OUTREACH_RE.search(stripped)
        or _OFFTOPIC_WORDS_RE.search(stripped)
    ):
        return False
    return True


def _build_interview_qa_reply(
    clean_message: str,
    target_role: str,
    skills: Sequence[str],
    attachment_context: str = "",
) -> str:
    topics = _detect_topics(clean_message, skills, attachment_context=attachment_context)
    limit = _requested_qa_count(clean_message, default=5)
    lowered = clean_message.lower()

    if "tell me about yourself" in lowered:
        q, a = _QA_BANK["behavioral"][0]
        skill_hint = f" (mentioning your core stack: {', '.join(skills[:5])})" if skills else ""
        return (
            f"**How to answer \"{q}\"{skill_hint}:**\n"
            f"• **Present:** Start with your target focus as a **{target_role}** and your primary strengths.\n"
            f"• **Past:** Highlight 1–2 real projects you built and the specific problems you solved.\n"
            f"• **Future:** Explain why this role matches the impact you want to make next.\n"
            f"• **Framework:** {a}"
        )

    selected: List[Tuple[str, str]] = []
    seen_q = set()
    max_bucket = max(len(_QA_BANK[t]) for t in topics)
    for idx in range(max_bucket):
        for topic in topics:
            bucket = _QA_BANK[topic]
            if idx < len(bucket):
                q, a = bucket[idx]
                if q not in seen_q:
                    seen_q.add(q)
                    selected.append((q, a))
                    if len(selected) >= limit:
                        break
        if len(selected) >= limit:
            break

    context_line = (
        f"Tailored for **{target_role}** ({', '.join(skills[:6])}):"
        if skills
        else f"Tailored for **{target_role}**:"
    )
    lines = [f"**Interview Questions & Model Answers — {context_line}**"]
    for idx, (q, a) in enumerate(selected, start=1):
        lines.append(f"{idx}. **{q}**\n   - **Answer:** {a}")
    return "\n\n".join(lines)


def _build_prep_plan_reply(
    clean_message: str,
    target_role: str,
    skills: Sequence[str],
) -> str:
    lowered = clean_message.lower()
    if any(k in lowered for k in ("aiml", "ai/ml", "machine learning", "deep learning", "data scien")):
        focus_label = "AI / ML Engineer"
        topics = [
            "Supervised vs. unsupervised learning, bias-variance, regularization, and evaluation metrics (Precision, Recall, F1, ROC-AUC).",
            "Transformers, embeddings, RAG pipelines, prompt grounding, and handling LLM hallucinations.",
            "Python data structures, PyTorch/NumPy workflows, and end-to-end ML project trade-offs from your resume.",
        ]
    elif any(k in lowered for k in ("devops", "cloud", "aws", "docker", "terraform", "jenkins", "ci/cd")):
        focus_label = "DevOps / Cloud Engineer"
        topics = [
            "CI/CD pipeline stages, rollback strategies, and Jenkins/GitHub Actions automation.",
            "Docker multi-stage builds, container networking, and Kubernetes/ECS deployment health checks.",
            "Terraform state management, AWS IAM least-privilege policies, VPC networking, and production debugging.",
        ]
    elif any(k in lowered for k in ("frontend", "react", "next", "ui")):
        focus_label = "Frontend Engineer"
        topics = [
            "JavaScript event loop, closures, async/await, and TypeScript type safety.",
            "React rendering lifecycle, hooks (`useEffect`, `useMemo`, `useCallback`), state management, and Next.js SSR/CSR.",
            "Web performance, accessibility, API error handling, and walking through UI architecture from your projects.",
        ]
    else:
        focus_label = target_role
        stack_note = ", ".join(skills[:5]) if skills else "core backend, APIs, and databases"
        topics = [
            f"Core fundamentals & practical trade-offs in **{stack_note}**.",
            "DSA patterns (arrays, hash maps, trees, graphs, two-pointers) and SQL query optimization.",
            "2–3 STAR stories from your real projects + system design / architecture walkthroughs.",
        ]

    return (
        f"**Focused Preparation Plan for {focus_label}:**\n"
        f"1. **Day 1 — Core Concepts & Project Deep-Dive:**\n"
        f"   - Revise: {topics[0]}\n"
        f"   - Prepare 2–3 STAR stories explaining architecture, trade-offs, and debugging from your own projects.\n"
        f"2. **Day 2 — Practical Application & Mock Practice:**\n"
        f"   - Practice: {topics[1]}\n"
        f"   - Drill: {topics[2]}\n"
        f"   - Run a timed practice round in [Mock Interview Studio](/interview) and prepare 2 thoughtful questions for the interviewer."
    )


def build_intelligent_fallback_reply(
    profile: Optional[Profile],
    resume: Optional[Resume],
    clean_message: str = "",
    is_offtopic_def: bool = False,
    attachment_context: str = "",
) -> str:
    """Route local fallback responses accurately by user intent instead of a single generic plan."""
    text = (clean_message or "").strip()
    lowered = text.lower().rstrip(".!,?")
    skills = _extract_verified_skills(resume)
    target_role = profile.target_role if profile and profile.target_role else "Software Engineer"

    if _CLOSING_COURTESY_RE.match(text):
        return (
            "You're welcome! Whenever you're ready, feel free to ask for interview questions and answers, "
            "a study/prep plan, resume feedback, or salary/offer tips."
        )

    if GREETING_OR_COURTESY_RE.match(text):
        return (
            "Hi! I'm your **Job360 AI Career Copilot**. Ask me anything about:\n"
            "• **Interview Questions & Answers** (technical, coding, system design, or behavioral/HR)\n"
            "• **Preparation Plans & Roadmaps** (2-day sprints or multi-week study schedules)\n"
            "• **Resume & JD Gap Diagnosis** (or upload a JD/Resume right here)\n"
            "• **Salary / CTC / Offer Comparisons**"
        )

    if is_offtopic_def or _OFFTOPIC_WORDS_RE.search(text):
        return (
            "I can only help with career, job-search, interview preparation, study roadmaps, "
            "and resume-related topics."
        )

    if _OUTREACH_RE.search(text):
        return (
            "Outreach messages (LinkedIn DMs, referral notes, cold emails) and cover letters are handled by "
            "Job360's dedicated Outreach & Cover Letter tools rather than Copilot chat.\n\n"
            "I'd be happy to help you with **interview questions & answers**, a **prep plan**, "
            "**offer/CTC comparison**, or **resume gap feedback** instead!"
        )

    if _OFFER_SALARY_RE.search(lowered):
        return (
            "**How to compare offers & negotiate objectively:**\n"
            "• **Comp & Flexibility:** Compare fixed/in-hand pay, variable pay terms, and notice/bond restrictions—a long bond limits your mobility if growth stalls.\n"
            "• **Learning & Ownership:** Product teams often offer deeper engineering ownership, while larger firms offer structure (verify actual project allocation vs. bench policy).\n"
            "• **Negotiation Tip:** Anchor on market range + your verified skills and competing offers rather than personal expenses, and get all compensation components in writing."
        )

    if _PREP_PLAN_RE.search(text):
        return _build_prep_plan_reply(f"{text}\n{attachment_context}".strip(), target_role, skills)

    if _INTERVIEW_QA_RE.search(text) or _CONCEPT_EXPLAIN_RE.search(text) or any(
        p.search(text) for _, p in _TOPIC_MATCHERS
    ):
        return _build_interview_qa_reply(
            text, target_role, skills, attachment_context=attachment_context
        )

    if _STRATEGY_RE.search(text):
        skills_note = (
            f"Your verified skills ({', '.join(skills[:6])}) give you a solid foundation."
            if skills
            else "Upload your resume in [Resume Studio](/resumes) first so I can tailor advice to your exact skills."
        )
        return (
            f"**Job Search Strategy for {target_role}:**\n"
            f"• {skills_note}\n"
            f"• Target roles in [Explore Jobs](/explore) where your match is strong and tailor your resume in [2-Panel Customizer](/customizer).\n"
            f"• Track applications in [Application Tracker](/tracker) and practice role-specific rounds in [Mock Interview Studio](/interview)."
        )

    if is_unclear_short_input(text):
        return (
            f'I didn\'t quite understand `"{text}"`. Could you clarify or share your career question? For example:\n'
            "• *\"Give me 5 Python and Docker interview questions with answers\"*\n"
            "• *\"Give me a 2-day interview prep plan for Software Engineer\"*\n"
            "• *\"Compare a 8 LPA startup offer vs 6.5 LPA MNC offer\"*"
        )

    return _build_interview_qa_reply(
        text, target_role, skills, attachment_context=attachment_context
    )
