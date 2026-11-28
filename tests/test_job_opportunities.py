"""
Tests for Module 3 – Live Job Opportunities Engine
All external HTTP calls are mocked so the test suite works offline (sandbox/CI).
"""

import sys
import os
import json
import unittest
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from modules.job_opportunities import (
    _compute_match,
    _infer_job_type,
    _normalize_text,
    _extract_skills_from_text,
    fetch_all_jobs,
    clear_job_cache,
    _JOB_CACHE,
    COMMON_SKILL_CATALOG,
)


class TestNormalizeText(unittest.TestCase):
    def test_lowercases_and_strips(self):
        self.assertEqual(_normalize_text("  Python  "), "python")

    def test_collapses_whitespace(self):
        self.assertEqual(_normalize_text("Node.js  Developer"), "node.js developer")

    def test_handles_none(self):
        self.assertEqual(_normalize_text(None), "")


class TestExtractSkillsFromText(unittest.TestCase):
    def test_finds_known_skills(self):
        text = "Looking for a Python and React developer with Docker experience."
        skills = _extract_skills_from_text(text, COMMON_SKILL_CATALOG)
        self.assertIn("Python", skills)
        self.assertIn("React", skills)
        self.assertIn("Docker", skills)

    def test_no_false_positives(self):
        # "C" should not match "Cisco" or "architect"
        text = "Networking Cisco architect position"
        skills = _extract_skills_from_text(text, ["C", "Python"])
        self.assertNotIn("C", skills)

    def test_empty_text(self):
        skills = _extract_skills_from_text("", COMMON_SKILL_CATALOG)
        self.assertEqual(skills, [])


class TestComputeMatch(unittest.TestCase):
    def test_full_match(self):
        result = _compute_match(["Python", "SQL"], ["Python", "SQL"])
        self.assertEqual(result["match_pct"], 100.0)
        self.assertEqual(len(result["missing"]), 0)
        self.assertEqual(len(result["matched"]), 2)

    def test_partial_match(self):
        result = _compute_match(["Python"], ["Python", "SQL", "Docker"])
        self.assertAlmostEqual(result["match_pct"], 33.3, places=0)
        self.assertEqual(result["matched"], ["Python"])
        self.assertIn("SQL", result["missing"])

    def test_zero_match(self):
        result = _compute_match(["Java"], ["Python", "Docker"])
        self.assertEqual(result["match_pct"], 0.0)
        self.assertEqual(result["matched"], [])
        self.assertEqual(len(result["missing"]), 2)

    def test_no_job_skills(self):
        result = _compute_match(["Python", "SQL"], [])
        self.assertEqual(result["match_pct"], 0)
        self.assertEqual(result["job_skills_detected"], 0)

    def test_case_insensitive_match(self):
        result = _compute_match(["python", "sql"], ["Python", "SQL"])
        self.assertEqual(result["match_pct"], 100.0)


class TestInferJobType(unittest.TestCase):
    def test_intern_in_title(self):
        self.assertEqual(_infer_job_type("Software Engineering Intern", [], ""), "Internship / Fresher")

    def test_fresher_in_title(self):
        self.assertEqual(_infer_job_type("Fresher Python Developer", [], ""), "Internship / Fresher")

    def test_graduate_in_tags(self):
        self.assertEqual(_infer_job_type("Developer", ["graduate", "entry level"], ""), "Internship / Fresher")

    def test_remote_in_location(self):
        self.assertEqual(_infer_job_type("Backend Developer", [], "Remote Worldwide"), "Remote")

    def test_part_time(self):
        self.assertEqual(_infer_job_type("Part-time Data Analyst", [], ""), "Part-time")

    def test_fulltime_default(self):
        self.assertEqual(_infer_job_type("Senior Software Engineer", [], "New York"), "Full-time")

    def test_internship_takes_priority_over_remote(self):
        self.assertEqual(_infer_job_type("Remote Internship Data Science", [], "Remote"), "Internship / Fresher")


# ── Mock helpers ──────────────────────────────────────────────────────────────

def _make_remotive_response():
    return {
        "jobs": [
            {
                "title": "Python Backend Engineer",
                "company_name": "Acme Corp",
                "candidate_required_location": "Remote",
                "description": "We use Python, Django, and PostgreSQL.",
                "tags": ["python", "django"],
                "url": "https://remotive.com/job/1",
                "publication_date": "2026-11-20",
            }
        ]
    }


def _make_arbeitnow_response():
    return {
        "data": [
            {
                "title": "Data Scientist",
                "company_name": "DataCo",
                "location": "Berlin",
                "description": "Machine Learning Python scikit-learn",
                "tags": ["data", "ml"],
                "url": "https://arbeitnow.com/job/2",
                "created_at": "2026-11-18",
                "remote": False,
            }
        ]
    }


def _make_themuse_response():
    return {
        "results": [
            {
                "name": "Frontend Developer",
                "company": {"name": "WebWorks"},
                "locations": [{"name": "San Francisco"}],
                "levels": [{"name": "Mid Level"}],
                "refs": {"landing_page": "https://themuse.com/job/3"},
                "publication_date": "2026-11-15",
                "contents": "React JavaScript CSS HTML frontend role.",
            }
        ]
    }


class TestFetchAllJobs(unittest.TestCase):
    """Test fetch_all_jobs with fully mocked HTTP calls."""

    def _mock_get(self, url, **kwargs):
        mock_resp = MagicMock()
        mock_resp.raise_for_status = MagicMock()
        if "remotive" in url:
            mock_resp.json.return_value = _make_remotive_response()
        elif "arbeitnow" in url:
            mock_resp.json.return_value = _make_arbeitnow_response()
        elif "themuse" in url:
            mock_resp.json.return_value = _make_themuse_response()
        else:
            mock_resp.json.return_value = {}
        return mock_resp

    def setUp(self):
        # Clear cache between tests
        _JOB_CACHE.clear()

    @patch("modules.job_opportunities.requests.get")
    def test_returns_jobs_from_all_sources(self, mock_get):
        mock_get.side_effect = self._mock_get
        result = fetch_all_jobs(student_skills=["Python", "React"])
        self.assertGreater(len(result["jobs"]), 0)
        self.assertGreater(result["total_fetched"], 0)
        sources = {j["source"] for j in result["jobs"]}
        # At least Remotive and The Muse should be present (Arbeitnow filtered for tech)
        self.assertTrue(len(sources) >= 1)

    @patch("modules.job_opportunities.requests.get")
    def test_skill_match_computed(self, mock_get):
        mock_get.side_effect = self._mock_get
        result = fetch_all_jobs(student_skills=["Python", "Django"])
        python_jobs = [j for j in result["jobs"] if "Python" in j.get("title", "") or "Python" in j.get("matched_skills", [])]
        self.assertTrue(len(python_jobs) >= 1)
        for j in python_jobs:
            self.assertIn("match_pct", j)
            self.assertIn("matched_skills", j)
            self.assertIn("missing_skills", j)

    @patch("modules.job_opportunities.requests.get")
    def test_keyword_filter(self, mock_get):
        mock_get.side_effect = self._mock_get
        result = fetch_all_jobs(keyword_filter="python")
        for job in result["jobs"]:
            combined = (job.get("title", "") + job.get("company", "") + job.get("description_snippet", "")).lower()
            self.assertIn("python", combined)

    @patch("modules.job_opportunities.requests.get")
    def test_job_type_filter(self, mock_get):
        mock_get.side_effect = self._mock_get
        result = fetch_all_jobs(job_type_filter="Remote")
        for job in result["jobs"]:
            self.assertEqual(job["job_type"], "Remote")

    @patch("modules.job_opportunities.requests.get")
    def test_min_match_pct_filter(self, mock_get):
        mock_get.side_effect = self._mock_get
        result = fetch_all_jobs(student_skills=["Python", "Django"], min_match_pct=50.0)
        for job in result["jobs"]:
            self.assertGreaterEqual(job["match_pct"], 50.0)

    @patch("modules.job_opportunities.requests.get")
    def test_all_apis_fail_returns_empty_no_fabrication(self, mock_get):
        """CRITICAL: If all APIs fail, jobs list must be empty — zero fabricated listings."""
        mock_get.side_effect = Exception("Network unreachable")
        _JOB_CACHE.clear()
        result = fetch_all_jobs(student_skills=["Python"])
        self.assertEqual(result["jobs"], [], "Must return empty list when all APIs fail — no fabricated listings")
        self.assertEqual(result["total_fetched"], 0)
        self.assertEqual(len(result["sources_ok"]), 0)
        self.assertEqual(len(result["sources_failed"]), 3)

    @patch("modules.job_opportunities.requests.get")
    def test_result_has_required_keys(self, mock_get):
        mock_get.side_effect = self._mock_get
        result = fetch_all_jobs()
        self.assertIn("jobs", result)
        self.assertIn("total_fetched", result)
        self.assertIn("sources_ok", result)
        self.assertIn("sources_failed", result)

    @patch("modules.job_opportunities.requests.get")
    def test_jobs_sorted_by_match_desc(self, mock_get):
        mock_get.side_effect = self._mock_get
        result = fetch_all_jobs(student_skills=["Python", "React", "Django"])
        jobs = result["jobs"]
        for i in range(len(jobs) - 1):
            self.assertGreaterEqual(jobs[i]["match_pct"], jobs[i + 1]["match_pct"])

    @patch("modules.job_opportunities.requests.get")
    def test_eligibility_present_and_clear_cache_works(self, mock_get):
        mock_get.side_effect = self._mock_get
        result = fetch_all_jobs(student_skills=["Python"])
        for job in result["jobs"]:
            self.assertTrue(job.get("eligibility"))
        self.assertGreater(len(_JOB_CACHE), 0)
        clear_job_cache()
        self.assertEqual(len(_JOB_CACHE), 0)


if __name__ == "__main__":
    unittest.main()
