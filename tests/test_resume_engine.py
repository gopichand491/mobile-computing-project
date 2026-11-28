"""
Tests for Module 1: AI Resume Builder & ATS Analyzer
Covers PDF generation (all 3 templates + special chars), pypdf text extraction,
section parsing, ATS scoring, Gemini AI path (mocked), and SQLite persistence.
"""

import os
import sys
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from database.db_setup import setup_database
from modules.student_registration import create_student
from modules.resume_engine import (
    RESUME_TEMPLATES,
    extract_text_from_pdf,
    parse_resume_sections,
    analyze_resume_ats,
    generate_resume_pdf,
    save_resume_analysis,
    get_resume_history,
)


SAMPLE_PROFILE = {
    "name": "Priya & Dev <Test>",
    "target_role": "Data Scientist",
    "email": "priya.resume@skillmatch.edu",
    "phone": "+91 99999 88888",
    "location": "Hyderabad, India",
    "links": "github.com/priya",
    "summary": "Data Science student skilled in Python, SQL & Machine Learning.",
    "education": ["B.Tech Computer Science & Engineering (2022-2026)"],
    "skills": ["Python", "SQL", "Machine Learning", "Pandas", "Scikit-learn", "Git"],
    "experience": ["Data Analyst Intern — Built ETL pipelines and reduced runtime by 30%."],
    "projects": ["SkillMatch AI — Built TF-IDF career recommender using Python & SQLite."],
    "certifications": ["Google Data Analytics Certificate"],
}


def test_generate_all_resume_templates_and_extract_roundtrip():
    for tmpl in RESUME_TEMPLATES:
        pdf_bytes = generate_resume_pdf(SAMPLE_PROFILE, template_name=tmpl)
        assert pdf_bytes[:4] == b"%PDF"
        assert len(pdf_bytes) > 1000

        extracted_text = extract_text_from_pdf(pdf_bytes)
        assert "Python" in extracted_text
        assert "Data Scientist" in extracted_text
        assert "SkillMatch" in extracted_text


def test_parse_resume_sections_fallback():
    pdf_bytes = generate_resume_pdf(SAMPLE_PROFILE, template_name="Executive Classic")
    raw_text = extract_text_from_pdf(pdf_bytes)
    parsed = parse_resume_sections(raw_text, api_key=None)

    assert "Python" in parsed["skills"]
    assert "SQL" in parsed["skills"]
    assert "Machine Learning" in parsed["skills"]
    assert parsed["email"] == "priya.resume@skillmatch.edu"


def test_analyze_resume_ats_scoring_and_gaps():
    pdf_bytes = generate_resume_pdf(SAMPLE_PROFILE, template_name="Modern Tech")
    raw_text = extract_text_from_pdf(pdf_bytes)
    parsed = parse_resume_sections(raw_text, api_key=None)

    analysis = analyze_resume_ats(
        parsed,
        raw_text,
        target_role="Data Scientist",
        target_keywords=["Python", "SQL", "Machine Learning", "TensorFlow", "Docker"],
        api_key=None,
    )

    assert 0 <= analysis["ats_score"] <= 100
    assert "Python" in analysis["matched_keywords"]
    assert "TensorFlow" in analysis["missing_keywords"]
    assert "Docker" in analysis["missing_keywords"]
    assert len(analysis["suggestions"]) >= 1


def test_analyze_resume_ats_with_gemini_mock():
    mock_json = (
        '{"ats_score": 88, "summary": "Strong data science profile.", '
        '"strengths": ["Strong Python & SQL"], "suggestions": ["Add Docker project"]}'
    )
    with patch("modules.resume_engine.call_gemini_api", return_value=mock_json):
        analysis = analyze_resume_ats(
            {"skills": ["Python", "SQL"], "education": ["B.Tech"], "projects": ["ML App"], "experience": []},
            "Python SQL B.Tech ML App",
            target_role="Data Scientist",
            target_keywords=["Python", "SQL", "Docker"],
            api_key="AIzaSyDummyValidLookingKey1234567890",
        )
    assert analysis["engine"] == "Gemini AI + ATS Engine"
    assert analysis["ats_score"] > 50
    assert "Strong Python & SQL" in analysis["strengths"]
    assert "Add Docker project" in analysis["suggestions"]


def test_resume_sqlite_persistence():
    setup_database()
    sid = create_student(
        name="Resume Test Student",
        email="resume.test@skillmatch.edu",
        education_level="B.Tech",
        degree="CSE",
        department="CSE",
        year_of_study="4th Year",
        interests="Data Science",
    )
    row_id = save_resume_analysis(
        student_id=sid,
        filename="test_resume.pdf",
        target_role="Data Scientist",
        extracted={"skills": ["Python", "SQL"]},
        ats_score=84.5,
        feedback={"summary": "Solid match", "suggestions": ["Add cloud skills"]},
        template_name="Modern Tech",
    )
    assert row_id > 0
    history = get_resume_history(sid)
    assert len(history) >= 1
    assert history[0]["filename"] == "test_resume.pdf"
    assert history[0]["ats_score"] == 84.5
    assert history[0]["extracted"]["skills"] == ["Python", "SQL"]
