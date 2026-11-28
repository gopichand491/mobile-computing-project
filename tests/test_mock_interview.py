"""
Tests for Module 2: AI Mock Interview System
Covers question generation (all types, fallback bank, Gemini mock), answer evaluation
(deterministic scoring, Gemini mocked), and SQLite session persistence.
"""

import os
import sys
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from database.db_setup import setup_database
from modules.student_registration import create_student
from modules.mock_interview import (
    INTERVIEW_TYPES,
    generate_interview_questions,
    evaluate_interview_answer,
    save_interview_session,
    get_interview_history,
)


SAMPLE_SKILLS = ["Python", "SQL", "Machine Learning", "Git", "Statistics"]


def test_generate_questions_technical_fallback():
    qs = generate_interview_questions("Data Scientist", "Technical", SAMPLE_SKILLS, count=5, api_key=None)
    assert isinstance(qs, list)
    assert len(qs) == 5
    for q in qs:
        assert "question" in q
        assert len(q["question"]) > 10
        assert q["type"] == "Technical"


def test_generate_questions_hr_fallback():
    qs = generate_interview_questions("Software Engineer", "HR / Behavioral", SAMPLE_SKILLS, count=4, api_key=None)
    assert isinstance(qs, list)
    assert len(qs) == 4
    for q in qs:
        assert q["type"] == "HR"


def test_generate_questions_mixed_fallback():
    qs = generate_interview_questions("Machine Learning Engineer", "Mixed", SAMPLE_SKILLS, count=6, api_key=None)
    assert isinstance(qs, list)
    assert len(qs) == 6
    types = {q["type"] for q in qs}
    assert len(types) >= 2  # Should have both Technical and HR questions


def test_generate_questions_unknown_role_uses_default_bank():
    qs = generate_interview_questions("Quantum Physicist", "Technical", [], count=4, api_key=None)
    assert isinstance(qs, list)
    assert len(qs) == 4


def test_generate_questions_with_gemini_mock():
    mock_json = (
        '[{"question":"What is a decision tree?","type":"Technical","difficulty":"Medium"},'
        '{"question":"Tell me about yourself.","type":"HR","difficulty":"Easy"}]'
    )
    with patch("modules.mock_interview.call_gemini_api", return_value=mock_json):
        qs = generate_interview_questions(
            "Data Scientist", "Mixed", SAMPLE_SKILLS, count=2,
            api_key="AIzaSyDummyValidLookingKey1234567890",
        )
    assert len(qs) == 2
    assert qs[0]["question"] == "What is a decision tree?"


def test_evaluate_answer_deterministic_long_answer():
    result = evaluate_interview_answer(
        job_role="Data Scientist",
        question="Explain overfitting and how to prevent it.",
        answer=" ".join(["word"] * 80) + " Python scikit-learn cross-validation regularization.",
        skills=SAMPLE_SKILLS,
        api_key=None,
    )
    assert 0 <= result["score"] <= 10
    assert result["engine"] == "Built-in Evaluator"
    assert result["feedback"]
    assert result["strengths"]
    assert result["weaknesses"]
    assert result["ideal_answer_tip"]


def test_evaluate_answer_empty_answer():
    result = evaluate_interview_answer(
        job_role="Software Engineer",
        question="What is a REST API?",
        answer="",
        skills=SAMPLE_SKILLS,
        api_key=None,
    )
    assert result["score"] >= 0
    assert "Built-in Evaluator" in result["engine"]


def test_evaluate_answer_gemini_mock():
    mock_json = (
        '{"score":8.5,"feedback":"Great explanation of overfitting.",'
        '"strengths":"Used concrete examples.","weaknesses":"Could mention more techniques.",'
        '"ideal_answer_tip":"Mention dropout, L2 regularization and early stopping."}'
    )
    with patch("modules.mock_interview.call_gemini_api", return_value=mock_json):
        result = evaluate_interview_answer(
            job_role="Data Scientist",
            question="Explain overfitting.",
            answer="Overfitting is when a model learns the training data too well including noise...",
            skills=SAMPLE_SKILLS,
            api_key="AIzaSyDummyValidLookingKey1234567890",
        )
    assert result["score"] == 8.5
    assert result["engine"] == "Gemini AI Evaluator"
    assert "Great explanation" in result["feedback"]


def test_interview_sqlite_persistence():
    setup_database()
    sid = create_student(
        name="Interview Test Student",
        email="interview.test@skillmatch.edu",
        education_level="B.Tech",
        degree="CSE",
        department="CSE",
        year_of_study="3rd Year",
        interests="Software Engineering",
    )

    responses = [
        {
            "question": "What is a REST API?",
            "answer": "REST API stands for Representational State Transfer...",
            "score": 7.5,
            "feedback": "Good answer.",
            "strengths": "Clear explanation.",
            "weaknesses": "Could add examples.",
            "ideal_answer_tip": "Mention HTTP methods and statelessness.",
        },
        {
            "question": "Tell me about yourself.",
            "answer": "I am a 3rd year CSE student focused on software development...",
            "score": 8.0,
            "feedback": "Confident and structured.",
            "strengths": "Good structure.",
            "weaknesses": "Mention achievements.",
            "ideal_answer_tip": "Use the present-past-future formula.",
        },
    ]

    session_id = save_interview_session(
        student_id=sid,
        job_role="Software Engineer",
        interview_type="Mixed",
        overall_score=7.75,
        responses=responses,
    )
    assert session_id > 0

    history = get_interview_history(sid)
    assert len(history) >= 1
    assert history[0]["job_role"] == "Software Engineer"
    assert history[0]["overall_score"] == 7.75
    assert len(history[0]["responses"]) == 2
