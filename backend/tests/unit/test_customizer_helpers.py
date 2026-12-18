"""Unit tests for the Jobright-style 3-step Resume Customizer helpers."""
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.modules.customizer.router import (  # noqa: E402
    _build_tailored_summary,
    _extract_resume_sections,
    _insert_skills_into_raw_text,
    _star_rewrite_bullets,
    _to_ten_scale,
)


def test_star_rewrite_bullets_respects_quick_vs_full_mode():
    bullets = [f"worked on feature {i}" for i in range(5)]
    quick = _star_rewrite_bullets(bullets, ["Python", "Docker"], mode="quick", enhance=True)
    full = _star_rewrite_bullets(bullets, ["Python", "Docker", "AWS", "Redis"], mode="full", enhance=True)

    assert len(quick) == 5
    assert len(full) == 5
    assert "Python" in quick[0]
    assert "Docker" in quick[1]
    assert quick[3] == "worked on feature 3"
    assert not quick[0].lower().startswith("worked on")


def test_build_tailored_summary_anti_fabrication():
    summary = _build_tailored_summary(
        existing_summary="Built ML models in Python.",
        job_title="AI Research Engineer Intern",
        company_name="OpenSesame",
        verified_skills=["Python", "PyTorch"],
        confirmed_skills=["AI Prototyping"],
        enhance_summary=True,
    )
    assert summary.startswith("Built ML models in Python.")
    assert "AI Prototyping" in summary


def test_extract_resume_sections_reads_name_and_summary():
    user = SimpleNamespace(email="smita@example.com")
    profile = SimpleNamespace(headline="AI Engineer", bio="")
    raw_text = (
        "Smita Bansode\n"
        "smita@example.com\n"
        "SUMMARY\n"
        "Computer vision and ML intern.\n"
        "SKILLS\n"
        "Programming: Python, OpenCV, EasyOCR\n"
        "EXPERIENCE\n"
        "▪ Built real-time ANPR detection pipeline with Streamlit.\n"
    )
    extracted = _extract_resume_sections(raw_text, user, profile)
    assert extracted["candidate_name"] == "Smita Bansode"
    assert "Computer vision" in extracted["summary"]
    assert "OpenCV" in extracted["skill_lines"]
    assert "EasyOCR" in extracted["skill_lines"]
    assert len(extracted["experience_bullets"]) == 1
    assert _to_ten_scale(65.0) == 6.5
    assert _to_ten_scale(99.9) == 9.9


def test_insert_skills_into_raw_text_preserves_original_lines():
    original = (
        "SMITA BANSODE\n"
        "SUMMARY\n"
        "AI & Data Science student.\n"
        "CORE SKILLS\n"
        "Programming: Python, SQL\n"
        "EXPERIENCE\n"
        "- Built ANPR app with OpenCV.\n"
    )
    updated_inline = _insert_skills_into_raw_text(original, ["Docker", "FastAPI", "Python"], placement="inline")
    assert "SMITA BANSODE" in updated_inline
    assert "AI & Data Science student." in updated_inline
    assert "- Built ANPR app with OpenCV." in updated_inline
    assert "Programming: Python, SQL, Docker, FastAPI" in updated_inline
    assert updated_inline.count("Python") == 1

    updated_separate = _insert_skills_into_raw_text(original, ["Docker", "FastAPI", "Python"], placement="separate")
    assert "Target Role Skills: Docker, FastAPI" in updated_separate


def test_pdf_visual_layout_and_pdf_render(tmp_path):
    import pymupdf
    from app.modules.customizer.router import (
        _extract_pdf_visual_layout,
        _insert_skills_into_layout,
        _render_layout_pdf_response,
    )

    pdf_file = tmp_path / "sample_resume.pdf"
    story = pymupdf.Story(
        html="""
        <div style="text-align:center;font-weight:bold;font-size:16pt;">JANE DOE</div>
        <div style="font-weight:bold;color:#1f3a5f;border-bottom:1px solid #1f3a5f;">CORE SKILLS</div>
        <div><b>Tools:</b> Git, VS Code</div>
        <div style="font-weight:bold;color:#1f3a5f;border-bottom:1px solid #1f3a5f;">EDUCATION</div>
        <table style="width:100%"><tr><td>B.Tech Computer Science</td><td style="text-align:right">2022 - 2026</td></tr></table>
        """
    )
    writer = pymupdf.DocumentWriter(str(pdf_file))
    rect = pymupdf.paper_rect("a4")
    dev = writer.begin_page(rect)
    story.place(rect + (36, 36, -36, -36))
    story.draw(dev, None)
    writer.end_page()
    writer.close()

    sorted_text, rows = _extract_pdf_visual_layout(pdf_file)
    assert "JANE DOE" in sorted_text
    assert any(r["align"] == "center" for r in rows)
    assert any(r["align"] == "split" for r in rows)

    updated_rows = _insert_skills_into_layout(rows, ["Docker", "FastAPI"])
    assert any("Docker, FastAPI" in "".join(sp["text"] for sp in r["spans"]) for r in updated_rows)

    resp = _render_layout_pdf_response("12345678", updated_rows, sorted_text, "Jane_Tailored")
    assert resp.media_type == "application/pdf"


def test_extract_job_title_from_resume_never_uses_username():
    from app.modules.resumes.service import extract_job_title_from_text

    aiml_resume = (
        "SMITA NANASAHEB BANSODE\n"
        "AI/ML Engineer | Deep Learning & Time-Series Modeling | Computer Vision\n"
        "Hyderabad, India | smita859@gmail.com | github.com/Smita422\n"
        "PROFESSIONAL SUMMARY\n"
        "Recently completed B.Tech in AI & Data Science.\n"
    )
    assert extract_job_title_from_text(aiml_resume, "smita_resume.pdf") == "AI/ML Engineer"

    fullstack_resume = (
        "RAHUL SHARMA\n"
        "rahul@example.com | +91 9876543210\n"
        "Full Stack Developer | React, TypeScript & Node.js\n"
        "EXPERIENCE\n"
        "Backend Engineer Intern — Acme Corp\n"
    )
    assert extract_job_title_from_text(fullstack_resume, "rahul_cv.pdf") == "Full Stack Developer"

    exp_only_resume = (
        "ANANYA PATEL\n"
        "ananya@example.com\n"
        "EXPERIENCE\n"
        "Cloud Data Analyst Intern | Beta Analytics | 2024 - 2025\n"
        "• Built ETL pipelines in Python and SQL.\n"
    )
    assert extract_job_title_from_text(exp_only_resume, "resume.pdf") == "Cloud Data Analyst Intern"


def test_custom_tweak_condenses_summary_and_syncs_layout_rows():
    from app.modules.customizer.router import _apply_custom_tweak_logic

    long_summary = (
        "Recently completed B.Tech in AI & Data Science, seeking an AIML Intern role in computer vision. "
        "Built a real-time computer vision application for vehicle number plate detection and recognition using OpenCV and EasyOCR, "
        "and trained LSTM/GRU deep learning models during an AI internship at Infosys Springboard. "
        "Strong in Python, Git, and model evaluation including Precision, Recall, F1, and RMSE, with additional experience in LLMs and RAG pipelines. "
        "Eager to work with object detection models and deliver working applications from concept to deployment."
    )
    raw_text = (
        "SMITA NANASAHEB BANSODE\n"
        "AI/ML Engineer | Deep Learning & Time-Series Modeling\n"
        "PROFESSIONAL SUMMARY\n"
        f"{long_summary}\n"
        "CORE SKILLS\n"
        "Programming: Python, SQL\n"
    )
    layout_rows = [
        {"page": 0, "align": "center", "is_heading": False, "has_rule": False, "indent": 0.0, "gap_top": 0.0, "spans": [{"text": "SMITA NANASAHEB BANSODE", "bold": True, "italic": False, "size": 15.0, "color": "#1f3a5f"}], "right_spans": []},
        {"page": 0, "align": "center", "is_heading": False, "has_rule": False, "indent": 0.0, "gap_top": 2.0, "spans": [{"text": "AI/ML Engineer | Deep Learning & Time-Series Modeling", "bold": True, "italic": False, "size": 10.0, "color": "#000000"}], "right_spans": []},
        {"page": 0, "align": "left", "is_heading": True, "has_rule": True, "indent": 0.0, "gap_top": 8.0, "spans": [{"text": "PROFESSIONAL SUMMARY", "bold": True, "italic": False, "size": 10.5, "color": "#1f3a5f"}], "right_spans": []},
        {"page": 0, "align": "left", "is_heading": False, "has_rule": False, "indent": 0.0, "gap_top": 3.0, "spans": [{"text": long_summary[:150], "bold": False, "italic": False, "size": 9.5, "color": "#000000"}], "right_spans": []},
        {"page": 0, "align": "left", "is_heading": False, "has_rule": False, "indent": 0.0, "gap_top": 2.0, "spans": [{"text": long_summary[150:320], "bold": False, "italic": False, "size": 9.5, "color": "#000000"}], "right_spans": []},
        {"page": 0, "align": "left", "is_heading": False, "has_rule": False, "indent": 0.0, "gap_top": 2.0, "spans": [{"text": long_summary[320:], "bold": False, "italic": False, "size": 9.5, "color": "#000000"}], "right_spans": []},
        {"page": 0, "align": "left", "is_heading": True, "has_rule": True, "indent": 0.0, "gap_top": 8.0, "spans": [{"text": "CORE SKILLS", "bold": True, "italic": False, "size": 10.5, "color": "#1f3a5f"}], "right_spans": []},
        {"page": 0, "align": "left", "is_heading": False, "has_rule": False, "indent": 0.0, "gap_top": 3.0, "spans": [{"text": "Programming: Python, SQL", "bold": False, "italic": False, "size": 9.5, "color": "#000000"}], "right_spans": []},
    ]

    out = _apply_custom_tweak_logic(
        prompt="change the professional summery into 2 lines",
        summary=long_summary,
        skills=["Python", "SQL"],
        bullets=["worked on ANPR pipeline in OpenCV."],
        added_skills=[],
        job_title="Software Development Engineer (SDE-1)",
        job_skills=["Python", "TypeScript", "Docker"],
        raw_text=raw_text,
        layout_rows=layout_rows,
        headline="AI/ML Engineer",
    )

    assert len(out["tailored_summary"]) <= 190
    assert "Eager to work" not in out["tailored_summary"]
    assert "Eager to work" not in out["tailored_raw_text"]
    sum_idx = next(i for i, r in enumerate(out["layout_rows"]) if "PROFESSIONAL SUMMARY" in r["spans"][0]["text"])
    skills_idx = next(i for i, r in enumerate(out["layout_rows"]) if "CORE SKILLS" in r["spans"][0]["text"])
    summary_layout_lines = out["layout_rows"][sum_idx + 1 : skills_idx]
    assert 1 <= len(summary_layout_lines) <= 2

    added_out = _apply_custom_tweak_logic(
        prompt="Add Docker and TypeScript",
        summary=out["tailored_summary"],
        skills=out["tailored_skills"],
        bullets=out["customized_bullets"],
        added_skills=[],
        job_title="SDE-1",
        job_skills=["Python", "TypeScript", "Docker"],
        raw_text=out["tailored_raw_text"],
        layout_rows=out["layout_rows"],
    )
    assert "Docker" in added_out["tailored_skills"]
    assert "TypeScript" in added_out["tailored_skills"]
    assert "Docker" in added_out["tailored_raw_text"]


def test_boundary_safe_and_category_aware_skill_application():
    from app.modules.customizer.router import (
        _apply_custom_tweak_logic,
        _insert_skills_into_layout,
        _insert_skills_into_raw_text,
    )
    from app.modules.resumes.service import extract_skills_from_text, skill_in_text

    # Substring collision guard: "JavaScript" must not block "Java"; "github.com" must not block "Git"
    assert not skill_in_text("Java", "Proficient in JavaScript and Algorithms")
    assert not skill_in_text("Go", "Strong knowledge of Algorithms")
    assert skill_in_text("Java", "Languages: Python, Java, SQL")

    # Alias accuracy: "AI/ML" must NOT hallucinate PyTorch when PyTorch isn't mentioned
    aiml_skills = extract_skills_from_text("Seeking an AI/ML role with Python, OpenCV, and NumPy")
    assert "PyTorch" not in aiml_skills
    assert "OpenCV" in aiml_skills
    assert "NumPy" in aiml_skills

    raw = (
        "SMITA BANSODE\n"
        "CORE SKILLS\n"
        "Programming: Python, SQL, JavaScript\n"
        "Tools & Version Control: GitHub, VS Code\n"
        "EDUCATION\n"
        "B.Tech AI & Data Science\n"
    )
    updated = _insert_skills_into_raw_text(raw, ["Java", "TypeScript", "AWS", "Linux"], placement="inline")
    assert "Programming: Python, SQL, JavaScript, Java, TypeScript" in updated
    assert "Tools & Version Control: GitHub, VS Code, AWS, Linux" in updated

    layout_rows = [
        {"page": 0, "align": "left", "is_heading": True, "has_rule": True, "indent": 0.0, "gap_top": 6.0, "spans": [{"text": "CORE SKILLS", "bold": True, "size": 10.5, "color": "#1f3a5f"}], "right_spans": []},
        {"page": 0, "align": "left", "is_heading": False, "has_rule": False, "indent": 0.0, "gap_top": 3.0, "spans": [{"text": "Programming: ", "bold": True, "size": 9.5, "color": "#000000"}, {"text": "Python, SQL, JavaScript", "bold": False, "size": 9.5, "color": "#000000"}], "right_spans": []},
        {"page": 0, "align": "left", "is_heading": False, "has_rule": False, "indent": 0.0, "gap_top": 2.0, "spans": [{"text": "Tools & Version Control: ", "bold": True, "size": 9.5, "color": "#000000"}, {"text": "GitHub, VS Code", "bold": False, "size": 9.5, "color": "#000000"}], "right_spans": []},
        {"page": 0, "align": "left", "is_heading": True, "has_rule": True, "indent": 0.0, "gap_top": 8.0, "spans": [{"text": "EDUCATION", "bold": True, "size": 10.5, "color": "#1f3a5f"}], "right_spans": []},
    ]
    updated_layout = _insert_skills_into_layout(layout_rows, ["Java", "AWS"], placement="inline")
    prog_text = "".join(sp["text"] for sp in updated_layout[1]["spans"])
    tools_text = "".join(sp["text"] for sp in updated_layout[2]["spans"])
    assert "Java" in prog_text and "AWS" not in prog_text
    assert "AWS" in tools_text and "Java" not in tools_text

    # Prompt-based suggested skills application
    suggested_out = _apply_custom_tweak_logic(
        prompt="Add suggested missing job skills",
        summary="AI engineer summary.",
        skills=["Python", "SQL"],
        bullets=[],
        added_skills=[],
        job_title="SDE-1",
        job_skills=["Python", "Java", "AWS", "Linux"],
        raw_text=raw,
        layout_rows=layout_rows,
    )
    assert {"Java", "AWS", "Linux"}.issubset(set(suggested_out["added_skills"]))
    assert "Java" in suggested_out["tailored_raw_text"]
    assert "AWS" in suggested_out["tailored_raw_text"]


def test_manual_prompts_replace_remove_restore_and_no_duplicate_skills():
    from app.modules.customizer.router import _apply_custom_tweak_logic, _insert_skills_into_layout
    from app.modules.resumes.service import skill_in_text

    # Plural skill boundary match: REST APIs already covers REST API
    assert skill_in_text("REST API", "Tools: Git, GitHub, VS Code, REST APIs")

    layout_rows = [
        {"page": 0, "align": "center", "is_heading": False, "has_rule": False, "indent": 0.0, "gap_top": 0.0, "spans": [{"text": "SMITA BANSODE", "bold": True, "size": 15.0, "color": "#1f3a5f"}], "right_spans": []},
        {"page": 0, "align": "left", "is_heading": True, "has_rule": True, "indent": 0.0, "gap_top": 8.0, "spans": [{"text": "PROFESSIONAL SUMMARY", "bold": True, "size": 10.5, "color": "#1f3a5f"}], "right_spans": []},
        {"page": 0, "align": "left", "is_heading": False, "has_rule": False, "indent": 0.0, "gap_top": 3.0, "spans": [{"text": "Recently completed B.Tech in AI & Data Science, seeking an AIML Intern role. Built real-time CV apps with OpenCV and trained LSTM models.", "bold": False, "size": 9.5, "color": "#000000"}], "right_spans": []},
        {"page": 0, "align": "left", "is_heading": True, "has_rule": True, "indent": 0.0, "gap_top": 8.0, "spans": [{"text": "CORE SKILLS", "bold": True, "size": 10.5, "color": "#1f3a5f"}], "right_spans": []},
        {"page": 0, "align": "left", "is_heading": False, "has_rule": False, "indent": 0.0, "gap_top": 3.0, "spans": [{"text": "Programming: Python, SQL", "bold": False, "size": 9.5, "color": "#000000"}], "right_spans": []},
        {"page": 0, "align": "left", "is_heading": False, "has_rule": False, "indent": 0.0, "gap_top": 2.0, "spans": [{"text": "Tools: Git, REST APIs", "bold": False, "size": 9.5, "color": "#000000"}], "right_spans": []},
        {"page": 0, "align": "left", "is_heading": False, "has_rule": False, "indent": 0.0, "gap_top": 2.0, "spans": [{"text": "Target Role Skills: ", "bold": True, "size": 9.5, "color": "#000000", "is_added": True}, {"text": "Microservices", "bold": False, "size": 9.5, "color": "#000000", "is_added": True}], "right_spans": []},
        {"page": 0, "align": "left", "is_heading": True, "has_rule": True, "indent": 0.0, "gap_top": 8.0, "spans": [{"text": "PROJECTS", "bold": True, "size": 10.5, "color": "#1f3a5f"}], "right_spans": []},
        {"page": 0, "align": "left", "is_heading": False, "has_rule": False, "indent": 0.0, "gap_top": 2.0, "spans": [{"text": "• Deployed an end-to-end Streamlit app for number plate recognition.", "bold": False, "size": 9.5, "color": "#000000"}], "right_spans": []},
    ]
    raw = (
        "SMITA BANSODE\nPROFESSIONAL SUMMARY\n"
        "Recently completed B.Tech in AI & Data Science, seeking an AIML Intern role. Built real-time CV apps with OpenCV and trained LSTM models.\n"
        "CORE SKILLS\nProgramming: Python, SQL\nTools: Git, REST APIs\nTarget Role Skills: Microservices\n"
        "PROJECTS\n• Deployed an end-to-end Streamlit app for number plate recognition.\n"
    )

    # Single Target Role Skills row reused without duplication
    reused = _insert_skills_into_layout(layout_rows, ["GraphQL", "REST API"], placement="inline")
    target_rows = [r for r in reused if "Target Role Skills:" in "".join(sp["text"] for sp in r["spans"])]
    assert len(target_rows) == 1
    assert "GraphQL" in "".join(sp["text"] for sp in target_rows[0]["spans"])

    # Direct replace inside summary
    replaced = _apply_custom_tweak_logic(
        prompt="Replace AIML Intern with SDE-1 in summary",
        summary="",
        skills=["Python", "SQL"],
        bullets=["Deployed an end-to-end Streamlit app for number plate recognition."],
        added_skills=[],
        job_title="SDE-1",
        job_skills=["Python", "AWS"],
        raw_text=raw,
        layout_rows=reused,
        original_summary="Recently completed B.Tech in AI & Data Science, seeking an AIML Intern role. Built real-time CV apps with OpenCV and trained LSTM models.",
        original_raw_text=raw,
    )
    assert "SDE-1" in replaced["tailored_summary"]
    assert "AIML Intern" not in replaced["tailored_summary"]
    assert "SDE-1" in "".join(sp["text"] for r in replaced["layout_rows"] for sp in r["spans"])

    # Action-verb grammar fix: "Deployed ..." should never become "Implemented deployed ..."
    verbs = _apply_custom_tweak_logic(
        prompt="Use stronger action verbs for project bullets",
        summary=replaced["tailored_summary"],
        skills=replaced["tailored_skills"],
        bullets=["Deployed an end-to-end Streamlit app for number plate recognition."],
        added_skills=[],
        job_title="SDE-1",
        job_skills=["Python"],
        raw_text=replaced["tailored_raw_text"],
        layout_rows=replaced["layout_rows"],
    )
    assert "implemented deployed" not in verbs["customized_bullets"][0].lower()
    assert verbs["customized_bullets"][0].startswith("Spearheaded an end-to-end")

    # Restore original summary cleanly
    restored = _apply_custom_tweak_logic(
        prompt="Restore original summary",
        summary="Short.",
        skills=replaced["tailored_skills"],
        bullets=verbs["customized_bullets"],
        added_skills=[],
        job_title="SDE-1",
        job_skills=["Python"],
        raw_text=replaced["tailored_raw_text"],
        layout_rows=replaced["layout_rows"],
        original_summary="Recently completed B.Tech in AI & Data Science, seeking an AIML Intern role. Built real-time CV apps with OpenCV and trained LSTM models.",
    )
    assert "Built real-time CV apps" in restored["tailored_summary"]


def test_whole_section_and_all_projects_removal_prompts():
    from app.modules.customizer.router import _apply_custom_tweak_logic

    layout_rows = [
        {"page": 0, "align": "center", "is_heading": False, "has_rule": False, "indent": 0.0, "gap_top": 0.0, "spans": [{"text": "SMITA BANSODE", "bold": True, "size": 15.0, "color": "#1f3a5f"}], "right_spans": []},
        {"page": 0, "align": "left", "is_heading": True, "has_rule": True, "indent": 0.0, "gap_top": 8.0, "spans": [{"text": "PROFESSIONAL SUMMARY", "bold": True, "size": 10.5, "color": "#1f3a5f"}], "right_spans": []},
        {"page": 0, "align": "left", "is_heading": False, "has_rule": False, "indent": 0.0, "gap_top": 3.0, "spans": [{"text": "B.Tech AI graduate with OpenCV and deep learning experience.", "bold": False, "size": 9.5, "color": "#000000"}], "right_spans": []},
        {"page": 0, "align": "left", "is_heading": True, "has_rule": True, "indent": 0.0, "gap_top": 8.0, "spans": [{"text": "PROJECTS", "bold": True, "size": 10.5, "color": "#1f3a5f"}], "right_spans": []},
        {"page": 0, "align": "left", "is_heading": False, "has_rule": False, "indent": 0.0, "gap_top": 3.0, "spans": [{"text": "AI-Powered Vehicle Number Plate Detection System — ANPR", "bold": True, "size": 10.0, "color": "#000000"}], "right_spans": []},
        {"page": 0, "align": "left", "is_heading": False, "has_rule": False, "indent": 0.0, "gap_top": 2.0, "spans": [{"text": "• Built real-time ANPR detection with OpenCV and EasyOCR.", "bold": False, "size": 9.5, "color": "#000000"}], "right_spans": []},
        {"page": 0, "align": "left", "is_heading": False, "has_rule": False, "indent": 0.0, "gap_top": 4.0, "spans": [{"text": "Multivariate Air Quality Forecasting — LSTM", "bold": True, "size": 10.0, "color": "#000000"}], "right_spans": []},
        {"page": 0, "align": "left", "is_heading": False, "has_rule": False, "indent": 0.0, "gap_top": 2.0, "spans": [{"text": "• Trained GRU and LSTM models on sensor time-series data.", "bold": False, "size": 9.5, "color": "#000000"}], "right_spans": []},
        {"page": 0, "align": "left", "is_heading": True, "has_rule": True, "indent": 0.0, "gap_top": 8.0, "spans": [{"text": "EDUCATION", "bold": True, "size": 10.5, "color": "#1f3a5f"}], "right_spans": []},
        {"page": 0, "align": "left", "is_heading": False, "has_rule": False, "indent": 0.0, "gap_top": 3.0, "spans": [{"text": "B.Tech in AI & Data Science", "bold": False, "size": 9.5, "color": "#000000"}], "right_spans": []},
    ]
    raw = (
        "SMITA BANSODE\n"
        "PROFESSIONAL SUMMARY\n"
        "B.Tech AI graduate with OpenCV and deep learning experience.\n"
        "PROJECTS\n"
        "AI-Powered Vehicle Number Plate Detection System — ANPR\n"
        "• Built real-time ANPR detection with OpenCV and EasyOCR.\n"
        "Multivariate Air Quality Forecasting — LSTM\n"
        "• Trained GRU and LSTM models on sensor time-series data.\n"
        "EDUCATION\n"
        "B.Tech in AI & Data Science\n"
    )

    # 1. Whole summary removal (including typo "proffetional")
    no_sum = _apply_custom_tweak_logic(
        prompt="remove the entire proffetional summary",
        summary="B.Tech AI graduate with OpenCV and deep learning experience.",
        skills=["Python"],
        bullets=["Built real-time ANPR detection with OpenCV and EasyOCR."],
        added_skills=[],
        job_title="SDE-1",
        job_skills=["Python"],
        raw_text=raw,
        layout_rows=layout_rows,
        original_summary="B.Tech AI graduate with OpenCV and deep learning experience.",
        original_raw_text=raw,
    )
    assert no_sum["tailored_summary"] == ""
    assert "PROFESSIONAL SUMMARY" not in no_sum["tailored_raw_text"]
    assert "OpenCV and deep learning experience" not in no_sum["tailored_raw_text"]
    assert not any("PROFESSIONAL SUMMARY" in "".join(sp["text"] for sp in r["spans"]) for r in no_sum["layout_rows"])
    assert any("EDUCATION" in "".join(sp["text"] for sp in r["spans"]) for r in no_sum["layout_rows"])

    # 2. Whole projects removal removes heading AND EVERY project title & bullet below it
    no_proj = _apply_custom_tweak_logic(
        prompt="remove the projects",
        summary=no_sum["tailored_summary"],
        skills=["Python"],
        bullets=["Built real-time ANPR detection with OpenCV and EasyOCR."],
        added_skills=[],
        job_title="SDE-1",
        job_skills=["Python"],
        raw_text=no_sum["tailored_raw_text"],
        layout_rows=no_sum["layout_rows"],
    )
    joined_layout = " ".join(sp["text"] for r in no_proj["layout_rows"] for sp in r["spans"])
    assert "PROJECTS" not in no_proj["tailored_raw_text"]
    assert "ANPR" not in no_proj["tailored_raw_text"]
    assert "Air Quality Forecasting" not in no_proj["tailored_raw_text"]
    assert "ANPR" not in joined_layout
    assert "Air Quality Forecasting" not in joined_layout
    assert "B.Tech in AI & Data Science" in joined_layout
    assert len(no_proj["customized_bullets"]) == 0

    # 3. Restore summary even after entire summary section was deleted
    restored = _apply_custom_tweak_logic(
        prompt="Restore original summary",
        summary="",
        skills=["Python"],
        bullets=[],
        added_skills=[],
        job_title="SDE-1",
        job_skills=["Python"],
        raw_text=no_proj["tailored_raw_text"],
        layout_rows=no_proj["layout_rows"],
        original_summary="B.Tech AI graduate with OpenCV and deep learning experience.",
        original_raw_text=raw,
    )
    assert "PROFESSIONAL SUMMARY" in restored["tailored_raw_text"]
    assert "OpenCV and deep learning" in " ".join(sp["text"] for r in restored["layout_rows"] for sp in r["spans"])


def test_wingdings_glyphs_pipe_delimiters_and_header_line_preservation():
    from app.modules.customizer.router import (
        _detect_dominant_font_family,
        _group_paragraph_rows,
        _insert_skills_into_layout,
        _normalize_glyphs,
    )

    assert _normalize_glyphs("\uf0a7 Searched and manipulated files") == "▪ Searched and manipulated files"

    rows = [
        {"page": 0, "align": "left", "is_heading": False, "has_rule": False, "indent": 0.0, "gap_top": 0.0, "spans": [{"text": "FirstName LastName", "bold": True, "size": 14.0, "color": "#000000", "font_family": "serif"}], "right_spans": []},
        {"page": 0, "align": "left", "is_heading": False, "has_rule": False, "indent": 0.0, "gap_top": 2.0, "spans": [{"text": "Baltimore, MD | Firstlastname@gmail.com | 410-555-555", "bold": False, "size": 10.0, "color": "#000000", "font_family": "serif"}], "right_spans": []},
        {"page": 0, "align": "left", "is_heading": True, "has_rule": True, "indent": 0.0, "gap_top": 8.0, "spans": [{"text": "TECHNICAL SKILLS", "bold": True, "size": 10.5, "color": "#000000", "font_family": "serif"}], "right_spans": []},
        {"page": 0, "align": "left", "is_heading": False, "has_rule": False, "indent": 0.0, "gap_top": 3.0, "spans": [{"text": "Languages: ", "bold": True, "size": 9.5, "color": "#000000"}, {"text": "Python 2.7.3 | Java 7 | HTML ", "bold": False, "size": 9.5, "color": "#000000"}], "right_spans": []},
        {"page": 0, "align": "left", "is_heading": False, "has_rule": False, "indent": 0.0, "gap_top": 2.0, "spans": [{"text": "Tools and Software: ", "bold": True, "size": 9.5, "color": "#000000"}, {"text": "Dreamweaver | Photoshop", "bold": False, "size": 9.5, "color": "#000000"}], "right_spans": []},
        {"page": 0, "align": "left", "is_heading": True, "has_rule": True, "indent": 0.0, "gap_top": 8.0, "spans": [{"text": "RELEVANT INFORMATION TECHNOLOGY PROJECTS", "bold": True, "size": 10.5, "color": "#000000"}], "right_spans": []},
        {"page": 0, "align": "left", "is_heading": False, "has_rule": False, "indent": 18.0, "gap_top": 2.0, "spans": [{"text": "▪ Developed and implemented an ATM program, student information record system, and tic-tac-toe", "bold": False, "size": 9.5, "color": "#000000"}], "right_spans": []},
        {"page": 0, "align": "left", "is_heading": False, "has_rule": False, "indent": 36.0, "gap_top": 2.0, "spans": [{"text": "game in Python", "bold": False, "size": 9.5, "color": "#000000"}], "right_spans": []},
    ]

    assert _detect_dominant_font_family(rows) == "serif"

    grouped = _group_paragraph_rows(rows)
    # Name and contact must stay on separate lines
    assert "".join(sp["text"] for sp in grouped[0]["spans"]) == "FirstName LastName"
    assert "Baltimore, MD" in "".join(sp["text"] for sp in grouped[1]["spans"])
    # Wrapped bullet continuation with shifted indent must merge cleanly into one bullet
    bullet_texts = ["".join(sp["text"] for sp in r["spans"]) for r in grouped if "tic-tac-toe" in "".join(sp["text"] for sp in r["spans"])]
    assert len(bullet_texts) == 1 and "tic-tac-toe game in Python" in bullet_texts[0]

    # Native pipe separator preserved cleanly without stray space before delimiter
    with_skills = _insert_skills_into_layout(rows, ["TypeScript", "SQL", "AWS"], placement="inline")
    lang_row = "".join(sp["text"] for sp in with_skills[3]["spans"])
    tools_row = "".join(sp["text"] for sp in with_skills[4]["spans"])
    assert "HTML | TypeScript | SQL" in lang_row
    assert "Photoshop | AWS" in tools_row

    # Summary / bullet edits tag layout spans with is_modified=True for clean highlight previews
    from app.modules.customizer.router import _replace_summary_in_raw_and_layout

    _, mod_rows = _replace_summary_in_raw_and_layout(
        "SUMMARY\nOld summary text.\nEDUCATION\nB.S. IT",
        [
            {"page": 0, "align": "left", "is_heading": True, "has_rule": True, "indent": 0.0, "gap_top": 6.0, "spans": [{"text": "SUMMARY", "bold": True, "size": 10.5, "color": "#000000"}], "right_spans": []},
            {"page": 0, "align": "left", "is_heading": False, "has_rule": False, "indent": 0.0, "gap_top": 3.0, "spans": [{"text": "Old summary text.", "bold": False, "size": 9.5, "color": "#000000"}], "right_spans": []},
            {"page": 0, "align": "left", "is_heading": True, "has_rule": True, "indent": 0.0, "gap_top": 6.0, "spans": [{"text": "EDUCATION", "bold": True, "size": 10.5, "color": "#000000"}], "right_spans": []},
        ],
        "Concise IT summary tailored cleanly.",
    )
    assert any(sp.get("is_modified") for r in mod_rows for sp in r["spans"])


def test_custom_job_explicit_skills_merge():
    from app.modules.customizer.router import _merge_explicit_skills_into_scores

    scores = {"matched_skills": ["Python"], "missing_skills": ["Docker"]}
    matched, missing = _merge_explicit_skills_into_scores(
        scores=scores,
        explicit_skills=["Python", "TS/SCI Clearance", "FastAPI", "GraphQL"],
        candidate_skills=["Python", "FastAPI"],
        resume_raw_text="Proficient in Python, FastAPI, and REST APIs.",
    )
    assert "Python" in matched
    assert "FastAPI" in matched
    assert "Docker" in missing
    assert "TS/SCI Clearance" in missing
    assert "GraphQL" in missing


def test_extract_experience_all_resume_types():
    from app.modules.resumes.service import extract_experience_from_text

    fresher_intern_resume = (
        "SMITA NANASAHEB BANSODE\n"
        "AI/ML Engineer | Deep Learning & Time-Series Modeling | Computer Vision\n"
        "PROFESSIONAL SUMMARY\n"
        "Recently completed B.Tech in AI & Data Science, seeking an AIML Intern role in computer vision.\n"
        "INTERNSHIP EXPERIENCE\n"
        "AI Intern — Infosys Springboard\n"
        "• Designed and trained LSTM and GRU deep learning models.\n"
        "EDUCATION\n"
        "B.Tech, Artificial Intelligence & Data Science — DBATU Oct 2022 – Aug 2026\n"
        "CERTIFICATIONS\n"
        "CCNA — Cisco, 2025\n"
    )
    res_fresher = extract_experience_from_text(fresher_intern_resume)
    assert res_fresher["yoe"] == 0
    assert res_fresher["level"] == "intern"
    assert "Fresher" in res_fresher["label"]

    student_resume = (
        "FirstName LastName\n"
        "EDUCATION\n"
        "Bachelor of Science, Information Technology May 20XX\n"
        "RELEVANT INFORMATION TECHNOLOGY PROJECTS\n"
        "System Administration and Maintenance Fall 20XX\n"
        "• Searched and manipulated files in Linux.\n"
    )
    res_student = extract_experience_from_text(student_resume)
    assert res_student["yoe"] == 0
    assert res_student["level"] == "student"
    assert "Fresher" in res_student["label"]

    dated_intern_only = (
        "WORK EXPERIENCE\n"
        "Software Intern — Acme Corp\n"
        "May 2024 – Aug 2024\n"
        "• Built internal Python utilities.\n"
    )
    res_dated_intern = extract_experience_from_text(dated_intern_only)
    assert res_dated_intern["yoe"] == 0
    assert res_dated_intern["level"] == "intern"
    assert "4 mos" in res_dated_intern["label"]

    experienced_mixed = (
        "EXPERIENCE\n"
        "Backend Engineer — Alpha Corp\n"
        "Jan 2021 – Dec 2023\n"
        "• Built FastAPI microservices.\n"
        "Data Intern — Beta Labs\n"
        "May 2020 – Aug 2020\n"
        "• Cleaned ETL pipelines.\n"
        "EDUCATION\n"
        "B.Tech Computer Science 2016 – 2020\n"
    )
    res_exp = extract_experience_from_text(experienced_mixed)
    assert res_exp["yoe"] == 3
    assert res_exp["level"] == "experienced"
    assert res_exp["label"] == "3+ years exp"

    explicit_summary = (
        "SUMMARY\n"
        "Software Engineer with 4+ years of experience building distributed Python backends.\n"
        "SKILLS\n"
        "Python, FastAPI, PostgreSQL, Docker\n"
    )
    res_explicit = extract_experience_from_text(explicit_summary)
    assert res_explicit["yoe"] == 4
    assert res_explicit["level"] == "experienced"
    assert res_explicit["label"] == "4+ years exp"


def test_universal_skill_matching_and_sparse_custom_jobs():
    from app.modules.matching.service import compute_job_scores
    from app.modules.resumes.models import Resume

    # 1. Sparse custom ML job matches broad AI/ML skills from fresher resume
    ml_resume = Resume(
        title="Smita_AIML_Resume",
        raw_text=(
            "CORE SKILLS\n"
            "Programming: Python, SQL, OOP, Data Structures & Algorithms\n"
            "AI/ML & Deep Learning: TensorFlow, Keras, Scikit-learn, Deep Learning, LSTM, GRU, Time-Series Modeling\n"
            "Tools: Git, GitHub, Streamlit, REST APIs\n"
        ),
        parsed_json={},
    )
    sparse_ml_scores = compute_job_scores(
        "Machine Learning Engineer",
        "Target role: machine learning engineer at Infosys.",
        "Bengaluru, India",
        False,
        0,
        None,
        ml_resume,
        use_neural=False,
    )
    assert len(sparse_ml_scores["matched_skills"]) >= 5
    assert "Python" in sparse_ml_scores["matched_skills"]
    assert "TensorFlow" in sparse_ml_scores["matched_skills"]
    assert "PyTorch" in sparse_ml_scores["missing_skills"]

    # 2. DevOps resume matches Cloud/SRE role cleanly including Monitoring / Observability
    devops_resume = Resume(
        title="Vivek_DevOps",
        raw_text="AWS (EC2, S3) • Linux • Docker • Jenkins • Git • CI/CD • Bash • Python • Terraform • Monitoring",
        parsed_json={},
    )
    devops_scores = compute_job_scores(
        "DevOps & Site Reliability Engineer",
        "Manage Kubernetes clusters, Terraform IaC, Prometheus/Grafana observability, CI/CD pipelines, AWS, Docker, and Linux.",
        "Bengaluru, India",
        True,
        2,
        None,
        devops_resume,
        use_neural=False,
    )
    assert len(devops_scores["matched_skills"]) >= 5
    assert "Monitoring" in devops_scores["matched_skills"]
    assert "Kubernetes" in devops_scores["missing_skills"]

    # 3. Non-coding domain (UI/UX Designer) extracts Figma/UI/UX instead of falling back to arbitrary candidate skills
    ux_scores = compute_job_scores(
        "UI/UX Product Designer",
        "Design intuitive B2B SaaS workflows, interactive prototypes in Figma, user research studies, and design systems.",
        "Remote",
        True,
        1,
        None,
        ml_resume,
        use_neural=False,
    )
    assert "Figma" in ux_scores["missing_skills"]
    assert "Machine Learning" not in ux_scores["matched_skills"]


def test_multi_industry_and_table_docx_support():
    import io
    from docx import Document
    from app.modules.resumes.service import parse_resume_bytes
    from app.modules.matching.service import compute_job_scores
    from app.modules.resumes.models import Resume

    # 1. Multi-column table-based DOCX (Finance / SAP / Excel / Accounting)
    doc = Document()
    tbl = doc.add_table(rows=2, cols=2)
    tbl.cell(0, 0).text = "Financial Analyst"
    tbl.cell(0, 1).text = "Skills: SAP FICO, Tally ERP, Financial Modeling, Excel, Forecasting"
    tbl.cell(1, 0).text = "EXPERIENCE"
    tbl.cell(1, 1).text = "Senior Financial Analyst | Acme Finance | Jan 2021 - Dec 2024"
    buf = io.BytesIO()
    doc.save(buf)
    parsed = parse_resume_bytes("finance_table.docx", buf.getvalue())
    assert "SAP FICO" in parsed["parsed_json"]["skills"]
    assert "Tally ERP" in parsed["parsed_json"]["skills"]
    assert parsed["parsed_json"]["experience_years"] == 4

    # 2. Custom niche tool matching via labeled skills in both resume & JD
    designer_resume = Resume(
        title="Designer",
        raw_text="SKILLS\nFigma, Adobe Illustrator, InDesign, Typography, Canva",
        parsed_json={},
    )
    scores = compute_job_scores(
        "Brand & Visual Designer",
        "Required Skills: Figma, Adobe Illustrator, InDesign, After Effects, Typography",
        "Remote",
        True,
        1,
        None,
        designer_resume,
        use_neural=False,
    )
    assert "Adobe Illustrator" in scores["matched_skills"]
    assert "InDesign" in scores["matched_skills"]
    assert "Typography" in scores["matched_skills"]
    assert "After Effects" in scores["missing_skills"]


def test_truthful_customizer_scores_no_synthetic_skill_boost():
    from app.modules.customizer.router import _compute_truthful_custom_scores
    from app.modules.profiles.models import Profile
    from app.modules.resumes.models import Resume

    profile = Profile(
        target_role="Backend Engineer",
        location="Bengaluru, India",
        yoe=3,
        skills=["Python", "FastAPI"],
    )
    base_raw = (
        "SUMMARY\nBackend engineer building Python REST services.\n"
        "SKILLS\nPython, FastAPI, PostgreSQL\n"
        "EXPERIENCE\n- Built Python microservices (2021 - Present)\n"
    )
    resume = Resume(
        title="Backend Resume",
        file_url="/tmp/base.pdf",
        raw_text=base_raw,
        parsed_json={
            "skills": ["Python", "FastAPI", "PostgreSQL"],
            "bullets": ["Built Python microservices"],
            "ats": {"ats_score": 68.0},
        },
    )
    jd = "Need Python, FastAPI, PostgreSQL, Kubernetes, Terraform, and Kafka in Bengaluru."

    # 1. Unchanged resume yields exact same before and after score
    b_same, a_same = _compute_truthful_custom_scores(
        profile=profile,
        resume=resume,
        tailored_raw_text=base_raw,
        tailored_skills=["Python", "FastAPI", "PostgreSQL"],
        tailored_bullets=["Built Python microservices"],
        job_title="Backend Engineer",
        job_description=jd,
        job_location="Bengaluru, India",
        job_is_remote=False,
        job_min_yoe=2,
    )
    assert b_same == a_same

    # 2. Adding unrelated/non-JD skills must NOT inflate score via synthetic +4.5*N
    unrelated_raw = f"{base_raw}\nTarget Role Skills: Photoshop, Figma, Canva, Tally ERP, SEO"
    b_unrel, a_unrel = _compute_truthful_custom_scores(
        profile=profile,
        resume=resume,
        tailored_raw_text=unrelated_raw,
        tailored_skills=["Python", "FastAPI", "PostgreSQL", "Photoshop", "Figma", "Canva", "Tally ERP", "SEO"],
        tailored_bullets=["Built Python microservices"],
        job_title="Backend Engineer",
        job_description=jd,
        job_location="Bengaluru, India",
        job_is_remote=False,
        job_min_yoe=2,
    )
    assert a_unrel <= b_unrel

    # 3. Adding real missing JD skills increases score genuinely based on compute_job_scores
    relevant_raw = f"{base_raw}\nTarget Role Skills: Kubernetes, Terraform, Kafka"
    b_rel, a_rel = _compute_truthful_custom_scores(
        profile=profile,
        resume=resume,
        tailored_raw_text=relevant_raw,
        tailored_skills=["Python", "FastAPI", "PostgreSQL", "Kubernetes", "Terraform", "Kafka"],
        tailored_bullets=["Built Python microservices"],
        job_title="Backend Engineer",
        job_description=jd,
        job_location="Bengaluru, India",
        job_is_remote=False,
        job_min_yoe=2,
    )
    assert a_rel > b_rel

    # 4. General mode (no target job): uses real ATS score change, not +4.5*len
    g_b0, g_a0 = _compute_truthful_custom_scores(
        profile=profile,
        resume=resume,
        tailored_raw_text=base_raw,
        tailored_skills=["Python", "FastAPI", "PostgreSQL"],
        tailored_bullets=["Built Python microservices"],
        job_title=None,
        job_description="",
        job_location=None,
        job_is_remote=False,
        job_min_yoe=0,
    )
    assert g_b0 == g_a0 == 6.8

    # Adding 1 skill shifts skill_score by +6.5*0.20 = +1.3% (still ~6.9), NOT +4.5% (7.3)
    g_b1, g_a1 = _compute_truthful_custom_scores(
        profile=profile,
        resume=resume,
        tailored_raw_text=f"{base_raw}\nTarget Role Skills: Kubernetes",
        tailored_skills=["Python", "FastAPI", "PostgreSQL", "Kubernetes"],
        tailored_bullets=["Built Python microservices"],
        job_title=None,
        job_description="",
        job_location=None,
        job_is_remote=False,
        job_min_yoe=0,
    )
    assert g_b1 <= g_a1 < 7.2


def test_customizer_endpoints_rescore_and_tweak_truthfully():
    import asyncio
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
    from app.core.database import Base
    from app.modules.auth.models import User
    from app.modules.customizer.router import (
        CustomizeRequest,
        RescoreRequest,
        TweakRequest,
        customize_resume,
        rescore_customized_resume,
        tweak_customized_resume,
    )
    from app.modules.jobs.models import Job
    from app.modules.profiles.models import Profile
    from app.modules.resumes.models import Resume

    async def _run():
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        sm = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

        async with sm() as db:
            user = User(email="custtruth@example.in", password_hash="h")
            db.add(user)
            await db.commit()
            await db.refresh(user)

            profile = Profile(user_id=user.user_id, target_role="Backend Engineer", location="Bengaluru, India", yoe=3)
            db.add(profile)
            await db.commit()
            await db.refresh(profile)

            resume = Resume(
                profile_id=profile.profile_id,
                title="CV.pdf",
                file_url="/tmp/cv.pdf",
                raw_text="SUMMARY\nBackend developer.\nSKILLS\nPython, FastAPI\nEXPERIENCE\n- Built APIs",
                parsed_json={"skills": ["Python", "FastAPI"], "bullets": ["Built APIs"], "ats": {"ats_score": 70.0}},
                is_primary=True,
            )
            db.add(resume)
            job = Job(
                title="Senior Backend Engineer",
                company_name="PayCo",
                description="Looking for Python, FastAPI, Kubernetes, Terraform, Kafka.",
                location="Bengaluru, India",
                min_yoe=2,
                source_url="https://example.in/payco",
                source_platform="Naukri",
                deduplication_hash="a" * 32,
                status="ACTIVE",
            )
            db.add(job)
            await db.commit()
            await db.refresh(resume)
            await db.refresh(job)

            # Adding unrelated skills does NOT inflate after_score
            cust_resp = await customize_resume(
                CustomizeRequest(
                    job_id=str(job.job_id),
                    resume_id=str(resume.resume_id),
                    confirmed_skills=["Figma", "Photoshop", "Canva"],
                ),
                current_user=user,
                db=db,
            )
            c_data = cust_resp["data"]
            assert c_data["after_score"] <= c_data["before_score"]

            # Live /rescore with real required missing JD skills reflects real jump
            rescore_resp = await rescore_customized_resume(
                c_data["cust_id"],
                RescoreRequest(
                    skills=["Python", "FastAPI", "Kubernetes", "Terraform", "Kafka"],
                    bullets=["Built APIs"],
                    raw_text=resume.raw_text + "\nTarget Role Skills: Kubernetes, Terraform, Kafka",
                    job_title=job.title,
                ),
                current_user=user,
                db=db,
            )
            assert rescore_resp["data"]["after_score"] > c_data["before_score"]

            # Live /tweak adding Kubernetes returns updated before_score & after_score
            tweak_resp = await tweak_customized_resume(
                c_data["cust_id"],
                TweakRequest(
                    prompt="add Kubernetes, Terraform to my skills",
                    skills=["Python", "FastAPI"],
                    bullets=["Built APIs"],
                    raw_text=resume.raw_text,
                    original_raw_text=resume.raw_text,
                    job_title=job.title,
                    job_skills=["Python", "FastAPI", "Kubernetes", "Terraform", "Kafka"],
                ),
                current_user=user,
                db=db,
            )
            assert tweak_resp["data"]["after_score"] > tweak_resp["data"]["before_score"]

        await engine.dispose()

    asyncio.run(_run())


def test_custom_tweak_non_edit_prompts_never_mutate_summary():
    from app.modules.customizer.router import _apply_custom_tweak_logic

    long_summary = (
        "Experienced Python & DevOps engineer who built automated CI/CD pipelines using Jenkins, Docker, "
        "Terraform, and AWS across production microservices, improving deployment consistency and reliability "
        "for backend services and infrastructure workflows across multiple cross-functional engineering teams."
    )
    raw = (
        "ALEX DEV\n"
        "PROFESSIONAL SUMMARY\n"
        f"{long_summary}\n"
        "CORE SKILLS\n"
        "Python, Docker, AWS\n"
    )

    for non_edit in ("hsi", "hi", "thanks", "What skills am I missing?", "xyzq"):
        out = _apply_custom_tweak_logic(
            prompt=non_edit,
            summary=long_summary,
            skills=["Python", "Docker", "AWS"],
            bullets=["Built CI/CD pipelines with Jenkins and Docker."],
            added_skills=[],
            job_title="Senior DevOps Engineer",
            job_skills=["Python", "Docker", "AWS", "Kubernetes", "Terraform"],
            raw_text=raw,
            layout_rows=[],
        )
        assert out["changed"] is False
        assert out["tailored_summary"] == long_summary
        assert out["tailored_raw_text"] == raw
        assert "Aligned for Senior DevOps Engineer" not in out["tailored_summary"]

    # Missing-skills question specifically surfaces the missing skills
    q_out = _apply_custom_tweak_logic(
        prompt="What skills am I missing?",
        summary=long_summary,
        skills=["Python", "Docker", "AWS"],
        bullets=[],
        added_skills=[],
        job_title="Senior DevOps Engineer",
        job_skills=["Python", "Docker", "AWS", "Kubernetes", "Terraform"],
        raw_text=raw,
        layout_rows=[],
    )
    assert "Kubernetes" in q_out["assistant_note"]
    assert "Terraform" in q_out["assistant_note"]

    # Polite question phrased with an explicit edit verb still applies the edit
    polite_edit = _apply_custom_tweak_logic(
        prompt="Could you add Kubernetes and Terraform?",
        summary=long_summary,
        skills=["Python", "Docker", "AWS"],
        bullets=[],
        added_skills=[],
        job_title="Senior DevOps Engineer",
        job_skills=["Python", "Docker", "AWS", "Kubernetes", "Terraform"],
        raw_text=raw,
        layout_rows=[],
    )
    assert polite_edit["changed"] is True
    assert "Kubernetes" in polite_edit["tailored_skills"]
    assert "Terraform" in polite_edit["tailored_skills"]
