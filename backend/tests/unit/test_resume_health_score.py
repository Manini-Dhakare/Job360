"""Unit & integration tests for strictly resume-only Resume Health Score (6 weighted criteria)."""
from types import SimpleNamespace

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.database import Base
from app.modules.auth.models import User
from app.modules.profiles.health_score import compute_resume_health_score, has_degree_mention
from app.modules.profiles.schemas import EducationPayload, ExperiencePayload, ProfileUpdateRequest
from app.modules.profiles.service import ProfileService


def test_no_resume_returns_zero_percent_with_all_six_recommendations():
    res = compute_resume_health_score(resume=None)
    assert res["overall_score"] == 0
    assert res["is_complete"] is False
    assert res["has_active_resume"] is False
    weights = {c["key"]: c["weight"] for c in res["criteria"]}
    assert weights == {
        "skills": 20,
        "experience": 20,
        "certifications": 15,
        "links": 15,
        "projects": 15,
        "education": 15,
    }
    assert sum(weights.values()) == 100
    assert len(res["recommendations"]) == 6
    assert all(r["severity"] == "missing" and r["score"] == 0 for r in res["recommendations"])
    # Ensure no editing navigation targets are emitted
    assert all("action_target" not in r and "action_label" not in r for r in res["recommendations"])


def test_quality_checks_penalize_shallow_resume_sections():
    shallow_resume = SimpleNamespace(
        raw_text=(
            "Contact: linkedin.com/in/\n"
            "Skills: Python, SQL\n"
            "Experience\n"
            "Acme Corp - Software Developer\n"
            "Certifications\n"
            "Cloud Badge\n"
            "Projects\n"
            "1. Todo App\n"
            "Education\n"
            "State University\n"
        ),
        parsed_json={"skills": ["Python", "SQL"], "bullets": [], "links": []},
    )
    res = compute_resume_health_score(resume=shallow_resume)
    by_key = {c["key"]: c for c in res["criteria"]}
    assert by_key["skills"]["score"] == 7
    assert by_key["skills"]["status"] == "incomplete"
    assert by_key["experience"]["score"] == 12
    assert by_key["experience"]["status"] == "incomplete"
    assert by_key["certifications"]["score"] == 10
    assert by_key["certifications"]["status"] == "incomplete"
    assert by_key["links"]["score"] == 5
    assert by_key["links"]["status"] == "incomplete"
    assert by_key["projects"]["score"] == 8
    assert by_key["projects"]["status"] == "incomplete"
    assert by_key["education"]["score"] == 9
    assert by_key["education"]["status"] == "incomplete"
    assert res["overall_score"] == 51


def test_fresher_resume_accepted_via_academic_projects_and_reaches_100_with_tips():
    fresher_resume = SimpleNamespace(
        raw_text=(
            "Ananya Rao\n"
            "https://www.linkedin.com/in/ananya-rao\n"
            "Skills\n"
            "Python, FastAPI, React, TypeScript, PostgreSQL, Docker\n"
            "Projects\n"
            "Distributed Log Analyzer: Built async FastAPI pipeline processing 10k events/sec.\n"
            "Smart Placement Tracker: Created React & Node.js dashboard helping 400+ students.\n"
            "Certifications\n"
            "AWS Certified Cloud Practitioner - Amazon Web Services (2024)\n"
            "Education\n"
            "B.Tech in Computer Science, NIT Trichy (2021 - 2025)\n"
        ),
        parsed_json={
            "skills": ["Python", "FastAPI", "React", "TypeScript", "PostgreSQL", "Docker"],
            "bullets": [],
            "links": [],
        },
    )
    res = compute_resume_health_score(resume=fresher_resume)
    assert res["overall_score"] == 100
    assert res["is_complete"] is True
    assert res["status_message"] == "Your resume meets all the essential profile criteria!"

    tip_keys = {r["key"]: r for r in res["recommendations"]}
    assert tip_keys["experience"]["severity"] == "tip"
    assert "practical projects" in tip_keys["experience"]["message"].lower()
    assert tip_keys["skills"]["severity"] == "tip"
    assert tip_keys["links"]["severity"] == "tip"


def test_pdf_and_docx_embedded_hyperlinks_and_false_positive_guards():
    import io
    import fitz
    from docx import Document
    from app.modules.resumes.service import parse_resume_bytes

    # 1. PDF where visible text says ONLY "LinkedIn | GitHub | Portfolio" (links live in PDF annotations)
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((55, 65), "LinkedIn")
    page.insert_text((135, 65), "GitHub")
    page.insert_text((215, 65), "Portfolio")
    page.insert_link({"kind": fitz.LINK_URI, "from": fitz.Rect(50, 50, 120, 70), "uri": "https://www.linkedin.com/in/pdf-candidate"})
    page.insert_link({"kind": fitz.LINK_URI, "from": fitz.Rect(130, 50, 200, 70), "uri": "https://github.com/pdf-candidate"})
    page.insert_link({"kind": fitz.LINK_URI, "from": fitz.Rect(210, 50, 280, 70), "uri": "https://pdfcandidate.dev"})
    parsed_pdf = parse_resume_bytes("candidate_links.pdf", doc.tobytes())

    health_pdf = compute_resume_health_score(
        resume=SimpleNamespace(raw_text=parsed_pdf["raw_text"], parsed_json=parsed_pdf["parsed_json"])
    )
    pdf_links_crit = next(c for c in health_pdf["criteria"] if c["key"] == "links")
    assert pdf_links_crit["score"] == 15
    assert "Linkedin, Github, Website" in pdf_links_crit["summary"]

    # 2. DOCX external hyperlink relationship
    docx_doc = Document()
    p = docx_doc.add_paragraph("Resume Contact: ")
    docx_doc.part.relate_to(
        "https://github.com/docx-builder",
        "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
        is_external=True,
    )
    p.add_run("GitHub Profile")
    buf = io.BytesIO()
    docx_doc.save(buf)
    parsed_docx = parse_resume_bytes("cv.docx", buf.getvalue())
    health_docx = compute_resume_health_score(
        resume=SimpleNamespace(raw_text=parsed_docx["raw_text"], parsed_json=parsed_docx["parsed_json"])
    )
    assert next(c for c in health_docx["criteria"] if c["key"] == "links")["score"] == 15

    # 3. Guard against false positives: Node.js, Next.js, app.py, emails, "will be", "contact me"
    noisy_resume = SimpleNamespace(
        raw_text=(
            "Alex Kumar\n"
            "alex.kumar@gmail.com | GitHub: N/A | LinkedIn: None\n"
            "Summary\n"
            "I will be graduating soon and you can contact me for Node.js, Next.js, Vue.js, main.py, and index.html work.\n"
            "Background includes B.Tech and B.Com courses; Verification: coursera.org/verify/ABC123\n"
            "Experience\n"
            "None\n"
            "Certifications: None\n"
        ),
        parsed_json={"skills": ["Node.js", "Next.js", "Vue.js"], "links": []},
    )
    assert has_degree_mention("I will be graduating soon and you can contact me") is False
    assert has_degree_mention("B.E. in Computer Science") is True
    assert has_degree_mention("M.Tech in Data Science") is True

    noisy_health = compute_resume_health_score(resume=noisy_resume)
    by_key = {c["key"]: c for c in noisy_health["criteria"]}
    assert by_key["links"]["score"] == 0
    assert by_key["experience"]["score"] == 0
    assert by_key["certifications"]["score"] == 0
    assert by_key["education"]["score"] == 0


def test_wrapped_urls_labeled_handles_seasonal_internships_and_colon_projects():
    edge_resume = SimpleNamespace(
        raw_text=(
            "Neha Verma\n"
            "LinkedIn: /in/neha-verma | GitHub: @nehaverma\n"
            "Portfolio: https://nehaverma.dev/\nportfolio\n"
            "Technical Skills\n"
            "Python, SQL, React, FastAPI, Docker, Git\n"
            "Teamwork and problem solving in agile sprints.\n"
            "INTERNSHIPS\n"
            "Backend Intern at CloudScale (Summer 2024)\n"
            "Developed FastAPI ingestion services and reduced queue delays.\n"
            "Academic & Personal Projects: Smart Traffic Monitor: Built real-time OpenCV traffic counter with FastAPI APIs\n"
            "1. Expense Tracker — Engineered React dashboard with PostgreSQL analytics\n"
            "Certifications: AWS Certified Solutions Architect (2024)\n"
            "Education: M.Tech in Computer Science, NIT Surathkal (Pursuing)\n"
        ),
        parsed_json={"skills": ["Python", "SQL", "React", "FastAPI", "Docker", "Git"], "links": []},
    )
    res = compute_resume_health_score(resume=edge_resume)
    by_key = {c["key"]: c for c in res["criteria"]}
    assert by_key["skills"]["score"] == 20
    assert by_key["experience"]["score"] == 20
    assert by_key["certifications"]["score"] == 15
    assert by_key["links"]["score"] == 15
    assert "Linkedin, Github, Website" in by_key["links"]["summary"]
    assert by_key["projects"]["score"] == 15
    assert by_key["education"]["score"] == 15
    assert res["overall_score"] == 100
    assert res["is_complete"] is True


@pytest.mark.asyncio
async def test_profile_sections_do_not_inflate_score_and_resume_upload_delete_updates(tmp_path, monkeypatch):
    import io
    import fitz
    from fastapi import UploadFile
    from app.modules.resumes.service import ResumeService

    monkeypatch.chdir(tmp_path)

    doc = fitz.open()
    page = doc.new_page()
    y = 50
    for ln in [
        "Karan Patel",
        "karan.patel@example.in | +91 9876543210",
        "LinkedIn | GitHub",
        "Skills: Python, FastAPI, PostgreSQL, Docker, React, Communication",
        "Work Experience",
        "Software Engineer | FinStack | 2022 - Present",
        "- Built high-throughput billing APIs serving 50k requests/day.",
        "Projects",
        "Distributed Cache Proxy: Implemented LRU Redis cluster proxy in Python and FastAPI.",
        "Certifications",
        "AWS Certified Developer - Associate (Amazon Web Services, 2024)",
        "Education",
        "B.Tech in Information Technology, DAIICT (2018 - 2022)",
    ]:
        page.insert_text((50, y), ln)
        y += 18
    page.insert_link({"kind": fitz.LINK_URI, "from": fitz.Rect(45, 72, 100, 92), "uri": "https://linkedin.com/in/karan-patel"})
    page.insert_link({"kind": fitz.LINK_URI, "from": fitz.Rect(102, 72, 160, 92), "uri": "https://github.com/karan-patel"})
    pdf_bytes = doc.tobytes()

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_maker() as db:
        user = User(email="strict_resume@example.in", password_hash="hashed")
        db.add(user)
        await db.commit()
        await db.refresh(user)

        # Populate Profile tabs heavily WITHOUT uploading a resume -> must stay strictly 0%!
        await ProfileService.update_profile(
            db,
            user,
            ProfileUpdateRequest(
                linkedin_url="https://linkedin.com/in/profile-only",
                skills=["Python", "FastAPI", "React", "SQL", "Docker", "Communication"],
            ),
        )
        await ProfileService.add_education(
            db,
            user,
            EducationPayload(institution="IIT Bombay", degree="B.Tech", start_date="2019-07", end_date="2023-05"),
        )
        await ProfileService.add_experience(
            db,
            user,
            ExperiencePayload(company="Acme", title="Developer", start_date="2023-06", bullets=["Built APIs"]),
        )
        prof_no_resume = await ProfileService.get_full_profile(db, user)
        assert prof_no_resume["resume_health"]["overall_score"] == 0
        assert prof_no_resume["resume_health"]["has_active_resume"] is False

        # Uploading actual resume PDF immediately computes 100% strictly from the resume
        up_file = UploadFile(filename="karan_cv.pdf", file=io.BytesIO(pdf_bytes))
        uploaded = await ResumeService.upload_and_parse(db, user, up_file)
        prof_after_upload = await ProfileService.get_full_profile(db, user)
        assert prof_after_upload["resume_health"]["overall_score"] == 100
        assert prof_after_upload["resume_health"]["has_active_resume"] is True

        # Deleting the uploaded resume immediately drops health score back to 0%
        await ResumeService.delete_resume(db, user, uploaded["resume_id"])
        prof_after_delete = await ProfileService.get_full_profile(db, user)
        assert prof_after_delete["resume_health"]["overall_score"] == 0
        assert prof_after_delete["resume_health"]["has_active_resume"] is False

    await engine.dispose()


def test_google_docs_zero_width_spaces_and_leadership_stop_and_dynamic_tips():
    from app.modules.profiles.health_score import _extract_resume_sections, _parse_resume_projects

    zwsp_resume = SimpleNamespace(
        raw_text=(
            "TARAK RAM PODISHETTI\n"
            "https://github.com/TarakShetti\n"
            "SUMMARY\u200b\n"
            "Software engineer skilled in Python, SQL, Bash, Docker, Git, Communication.\n"
            "EDUCATION\u200b\n"
            "OSMANIA UNIVERSITY\u200b\n"
            "Master of Science (M.S.) Expected August 2026\n"
            "TECHNICAL SKILLS\u200b\n"
            "Python, SQL, Bash, Docker, Git, Pytest, Flask, Communication\n"
            "PROJECTS\u200b\n"
            "SECURE VAULT APPLICATION (Docker, Python, Flask, SQLite)\u200b   June 2026\n"
            "    ●\u200b  Engineered a full-stack credential management system using Python and Flask.\n"
            "    ●\u200b  Implemented an automated testing suite using Pytest for backend encryption.\n"
            "INTELLIQUERY - AI POWERED RAG PIPELINE (Python, Streamlit)\u200b   March 2026\n"
            "    ●\u200b  Architected a self-service BI pipeline translating natural language into SQL.\n"
            "Leadership\u200b\n"
            "Editorial Lead (Mindwire): Directed college e-magazine workflows.\n"
            "INTERNSHIPS\u200b\n"
            "Cyber Security Internship - Deloitte (Forage)\n"
            "    ●\u200b  Investigated simulated incidents by analyzing web and endpoint telemetry.\n"
            "    ●\u200b  Documented findings and remediation recommendations for threat triage.\n"
            "CERTIFICATIONS\u200b\n"
            "Getting Started with AWS - Simplilearn SkillUp (2025)\n"
        ),
        parsed_json={"skills": ["Python", "SQL", "Docker", "Flask", "Pytest", "Git"], "bullets": [], "links": []},
    )

    sections = _extract_resume_sections(zwsp_resume.raw_text)
    projects = _parse_resume_projects(sections["projects"])
    assert len(projects) == 2
    assert all("Editorial" not in p["title"] for p in projects)

    health = compute_resume_health_score(resume=zwsp_resume)
    assert health["overall_score"] == 100
    assert health["is_complete"] is True
    by_key = {c["key"]: c for c in health["criteria"]}
    assert by_key["experience"]["score"] == 20
    assert by_key["projects"]["score"] == 15
    assert "2 project(s)" in by_key["projects"]["summary"]
    assert "adding a second project" not in by_key["projects"]["improvement_tip"].lower()

    # Because GitHub is already found, the tip must suggest LinkedIn / portfolio rather than GitHub again
    links_tip = by_key["links"]["improvement_tip"].lower()
    assert "linkedin" in links_tip
    assert "adding your github" not in links_tip


def test_universal_false_positive_guards_jake_ryan_and_edge_cases():
    # 1. Jake Ryan resume: Google Cloud Platform under Developer Tools must NOT count as a certification
    jake_resume = SimpleNamespace(
        raw_text=(
            "Jake Ryan\n"
            "123-456-7890 | jake@su.edu | linkedin.com/in/jake | github.com/jake\n"
            "Education\n"
            "Southwestern University Georgetown, TX\n"
            "Bachelor of Arts in Computer Science, Minor in Business Aug. 2018 - May 2021\n"
            "Experience\n"
            "Undergraduate Research Assistant June 2020 - Present\n"
            "Texas A&M University College Station, TX\n"
            "- Developed a REST API using FastAPI and PostgreSQL to store data.\n"
            "- Developed a full-stack web application using Flask, React, PostgreSQL and Docker.\n"
            "Projects\n"
            "Gitlytics | Python, Flask, React, PostgreSQL, Docker June 2020 - Present\n"
            "- Developed a full-stack web application with Flask and React.\n"
            "Simple Paintball | Spigot API, Java, Maven, TravisCI, Git May 2018 - May 2020\n"
            "- Built continuous delivery using TravisCI and Java plugins.\n"
            "Technical Skills\n"
            "Languages: Java, Python, C/C++, SQL (Postgres), JavaScript, HTML/CSS, R\n"
            "Developer Tools: Git, Docker, TravisCI, Google Cloud Platform, VS Code\n"
        ),
        parsed_json={
            "skills": ["Java", "Python", "SQL", "React", "FastAPI", "Flask", "Docker", "Git"],
            "bullets": ["Developed a REST API using FastAPI and PostgreSQL."],
            "links": ["https://linkedin.com/in/...", "https://github.com/..."],
        },
    )
    jake_health = compute_resume_health_score(resume=jake_resume)
    by_key = {c["key"]: c for c in jake_health["criteria"]}
    assert by_key["certifications"]["score"] == 0
    assert by_key["certifications"]["status"] == "missing"
    assert by_key["links"]["score"] == 15
    assert by_key["experience"]["score"] == 20
    assert by_key["projects"]["score"] == 15
    assert by_key["education"]["score"] == 15
    assert by_key["skills"]["score"] == 20
    assert jake_health["overall_score"] == 85
    assert jake_health["is_complete"] is False

    # 2. Databases/skills listing Snowflake, Coursera, Udemy without real credentials must NOT give certifications
    tools_only_resume = SimpleNamespace(
        raw_text=(
            "Rohan Mehta\n"
            "https://linkedin.com/in/...\n"
            "https://github.com/...\n"
            "Objective\n"
            "Final year student seeking an AI Intern or Software Intern role.\n"
            "Summary\n"
            "Passionate Master's level problem solver interested in distributed systems.\n"
            "Technical Skills\n"
            "Databases: Snowflake, Databricks, PostgreSQL, Oracle, Salesforce\n"
            "Tools: Google Cloud Platform, Microsoft Azure, Git\n"
            "Projects\n"
            "Open Source Contributions\n"
            "Built demos inspired by MIT architecture papers in 2024.\n"
        ),
        parsed_json={"skills": ["Snowflake", "PostgreSQL", "Git"], "bullets": [], "links": []},
    )
    tools_health = compute_resume_health_score(resume=tools_only_resume)
    t_key = {c["key"]: c for c in tools_health["criteria"]}
    assert t_key["certifications"]["score"] == 0
    # Unedited "..." links must NOT pass as valid 15/15 profile links
    assert t_key["links"]["score"] == 5
    assert t_key["links"]["status"] == "incomplete"
    # "Seeking an AI Intern role" in Objective must NOT pass as 20/20 Experience
    assert t_key["experience"]["score"] == 0
    # Unrelated words across Summary ("Master's") + Projects ("MIT" + "2024") must NOT pass as Education
    assert t_key["education"]["score"] == 0
