"""
Tests for Module 5 – AI Career Prediction & Skill Gap Analysis
Uses temp SQLite DB; no Gemini API calls (mocked).
"""

import sys
import os
import tempfile
import sqlite3
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from modules.career_prediction import (
    CAREER_SKILL_MAP,
    READINESS_DIMENSIONS,
    get_available_careers,
    compute_skill_readiness,
    generate_prediction_roadmap,
    get_career_prediction_summary,
    convert_roadmap_to_pathway_steps,
    _get_student_data,
    _get_learning_momentum,
    _suggest_resources,
)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _make_temp_db(skills=None, scores=None, completed=0, total=0):
    """Create a minimal temp SQLite DB for career prediction tests."""
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    db_path = tmp.name
    tmp.close()
    conn = sqlite3.connect(db_path)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS student_skills (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER, skill_name TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS skill_assessments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER, score REAL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS learning_progress (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER, is_completed INTEGER DEFAULT 0
        )
    """)
    conn.execute("INSERT INTO students (name) VALUES ('Test Student')")

    for sk in (skills or []):
        conn.execute("INSERT INTO student_skills (student_id, skill_name) VALUES (1, ?)", (sk,))
    for sc in (scores or []):
        conn.execute("INSERT INTO skill_assessments (student_id, score) VALUES (1, ?)", (sc,))
    for i in range(total):
        done = 1 if i < completed else 0
        conn.execute("INSERT INTO learning_progress (student_id, is_completed) VALUES (1, ?)", (done,))

    conn.commit()
    conn.close()
    return db_path


class TestCareerSkillMap(unittest.TestCase):
    def test_has_expected_careers(self):
        self.assertIn("Data Scientist", CAREER_SKILL_MAP)
        self.assertIn("Software Engineer", CAREER_SKILL_MAP)
        self.assertIn("Machine Learning Engineer", CAREER_SKILL_MAP)

    def test_all_careers_have_skills(self):
        for career, skills in CAREER_SKILL_MAP.items():
            self.assertGreater(len(skills), 0, f"{career} has no skills defined")

    def test_readiness_dimensions_count(self):
        self.assertEqual(len(READINESS_DIMENSIONS), 4)


class TestGetStudentData(unittest.TestCase):
    def setUp(self):
        self.db_path = _make_temp_db(
            skills=["Python", "SQL", "Machine Learning"],
            scores=[75.0, 85.0],
        )

    def tearDown(self):
        os.unlink(self.db_path)

    def test_returns_skills(self):
        skills, avg = _get_student_data(1, self.db_path)
        self.assertIn("Python", skills)
        self.assertIn("SQL", skills)

    def test_returns_avg_score(self):
        _, avg = _get_student_data(1, self.db_path)
        self.assertAlmostEqual(avg, 80.0, places=1)

    def test_empty_student_returns_defaults(self):
        skills, avg = _get_student_data(9999, self.db_path)
        self.assertEqual(skills, [])
        # avg defaults to 50.0 when no assessments
        self.assertEqual(avg, 50.0)


class TestGetLearningMomentum(unittest.TestCase):
    def setUp(self):
        self.db_path = _make_temp_db(completed=6, total=10)

    def tearDown(self):
        os.unlink(self.db_path)

    def test_momentum_60_percent(self):
        score = _get_learning_momentum(1, self.db_path)
        self.assertAlmostEqual(score, 60.0, places=1)

    def test_zero_progress(self):
        db = _make_temp_db(completed=0, total=0)
        score = _get_learning_momentum(1, db)
        self.assertEqual(score, 0.0)
        os.unlink(db)

    def test_full_progress(self):
        db = _make_temp_db(completed=5, total=5)
        score = _get_learning_momentum(1, db)
        self.assertEqual(score, 100.0)
        os.unlink(db)


class TestComputeSkillReadiness(unittest.TestCase):
    def setUp(self):
        self.db_path = _make_temp_db(
            skills=["Python", "Machine Learning", "SQL", "Pandas", "NumPy", "Scikit-learn"],
            scores=[80.0],
            completed=3,
            total=5,
        )

    def tearDown(self):
        os.unlink(self.db_path)

    def test_returns_required_keys(self):
        result = compute_skill_readiness(1, "Data Scientist", db_path=self.db_path)
        for key in ["career", "overall_score", "dimensions", "matched_skills", "missing_skills",
                    "required_skills", "ai_summary"]:
            self.assertIn(key, result)

    def test_career_matches_input(self):
        result = compute_skill_readiness(1, "Data Scientist", db_path=self.db_path)
        self.assertEqual(result["career"], "Data Scientist")

    def test_score_in_range(self):
        result = compute_skill_readiness(1, "Data Scientist", db_path=self.db_path)
        self.assertGreaterEqual(result["overall_score"], 0)
        self.assertLessEqual(result["overall_score"], 100)

    def test_matched_plus_missing_equals_required(self):
        result = compute_skill_readiness(1, "Data Scientist", db_path=self.db_path)
        total = len(result["matched_skills"]) + len(result["missing_skills"])
        self.assertEqual(total, len(result["required_skills"]))

    def test_student_with_all_skills_scores_high(self):
        all_skills = CAREER_SKILL_MAP["Software Engineer"]
        db = _make_temp_db(skills=all_skills, scores=[90.0], completed=10, total=10)
        result = compute_skill_readiness(1, "Software Engineer", db_path=db)
        self.assertGreater(result["overall_score"], 60)
        os.unlink(db)

    def test_student_with_no_skills_scores_low(self):
        db = _make_temp_db(skills=[], scores=[], completed=0, total=0)
        result = compute_skill_readiness(1, "Data Scientist", db_path=db)
        self.assertLess(result["overall_score"], 50)
        os.unlink(db)

    def test_dimensions_has_4_entries(self):
        result = compute_skill_readiness(1, "Data Scientist", db_path=self.db_path)
        self.assertEqual(len(result["dimensions"]), 4)

    def test_ai_summary_is_string(self):
        result = compute_skill_readiness(1, "Data Scientist", db_path=self.db_path)
        self.assertIsInstance(result["ai_summary"], str)
        self.assertGreater(len(result["ai_summary"]), 10)


class TestGeneratePredictionRoadmap(unittest.TestCase):
    def setUp(self):
        self.db_path = _make_temp_db(
            skills=["Python"],
            scores=[70.0],
        )

    def tearDown(self):
        os.unlink(self.db_path)

    def test_returns_4_stages(self):
        roadmap = generate_prediction_roadmap(1, "Data Scientist", db_path=self.db_path)
        self.assertEqual(len(roadmap), 4)

    def test_stage_has_required_keys(self):
        roadmap = generate_prediction_roadmap(1, "Software Engineer", db_path=self.db_path)
        for stage in roadmap:
            self.assertIn("stage", stage)
            self.assertIn("title", stage)
            self.assertIn("duration", stage)
            self.assertIn("skills", stage)
            self.assertIn("resources", stage)

    def test_stages_in_order(self):
        roadmap = generate_prediction_roadmap(1, "Data Scientist", db_path=self.db_path)
        for i, stage in enumerate(roadmap, start=1):
            self.assertEqual(stage["stage"], i)

    def test_resources_are_list(self):
        roadmap = generate_prediction_roadmap(1, "Data Scientist", db_path=self.db_path)
        for stage in roadmap:
            self.assertIsInstance(stage["resources"], list)


class TestGetCareerPredictionSummary(unittest.TestCase):
    def setUp(self):
        self.db_path = _make_temp_db(
            skills=["Python", "Machine Learning", "SQL", "TensorFlow", "Scikit-learn"],
            scores=[75.0],
        )

    def tearDown(self):
        os.unlink(self.db_path)

    def test_returns_top_3(self):
        top3 = get_career_prediction_summary(1, db_path=self.db_path)
        self.assertLessEqual(len(top3), 3)
        self.assertGreater(len(top3), 0)

    def test_sorted_by_score_desc(self):
        top3 = get_career_prediction_summary(1, db_path=self.db_path)
        for i in range(len(top3) - 1):
            self.assertGreaterEqual(top3[i]["overall_score"], top3[i + 1]["overall_score"])

    def test_no_skills_still_returns_list(self):
        db = _make_temp_db(skills=[], scores=[])
        top3 = get_career_prediction_summary(1, db_path=db)
        self.assertIsInstance(top3, list)
        os.unlink(db)


class TestSuggestResources(unittest.TestCase):
    def test_known_skill_returns_resource(self):
        resources = _suggest_resources(["Python", "Machine Learning"], "Data Scientist")
        self.assertGreater(len(resources), 0)

    def test_unknown_skills_returns_fallback(self):
        resources = _suggest_resources(["Obscure Skill XYZ"], "Data Scientist")
        self.assertGreater(len(resources), 0)

    def test_empty_skills_returns_fallback(self):
        resources = _suggest_resources([], "Data Scientist")
        self.assertGreater(len(resources), 0)


class TestOnetAndPathwayIntegration(unittest.TestCase):
    def test_available_careers_includes_onet_and_curated(self):
        careers = get_available_careers()
        self.assertGreater(len(careers), len(CAREER_SKILL_MAP))
        self.assertIn("Data Scientist", careers)

    def test_five_point_assessment_normalized_to_hundred(self):
        db = _make_temp_db(skills=["Python", "SQL"], scores=[4.5, 4.0], completed=1, total=2)
        try:
            readiness = compute_skill_readiness(1, "Data Scientist", db_path=db)
            self.assertAlmostEqual(readiness["dimensions"]["Assessment Score"], 85.0, places=1)
            self.assertIn("tfidf_match_pct", readiness)
            self.assertIn("interest_fit_pct", readiness)
        finally:
            os.unlink(db)

    def test_convert_roadmap_to_pathway_steps(self):
        db = _make_temp_db(skills=["Python"], scores=[4.0])
        try:
            roadmap = generate_prediction_roadmap(1, "Data Scientist", db_path=db)
            steps = convert_roadmap_to_pathway_steps(roadmap)
            self.assertGreaterEqual(len(steps), 4)
            for s in steps:
                self.assertIn(s["level"], ("Beginner", "Intermediate", "Advanced"))
                self.assertIn("topic", s)
                self.assertIn("url", s)
        finally:
            os.unlink(db)


if __name__ == "__main__":
    unittest.main()
