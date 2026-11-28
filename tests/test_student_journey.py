"""
Tests – Sequential 8-Step Student Journey Persistence & Reconciliation
"""

import os
import sys
import tempfile
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import database.db_connection as dbc
from database.db_setup import setup_database
from modules.student_registration import create_student
from modules.skill_assessment import save_assessment
from modules.career_recommendation import save_recommendations
from modules.learning_pathway import get_learning_path, save_pathway
from modules.progress_tracking import mark_topic_complete
from modules.student_journey import (
    JOURNEY_STEPS,
    get_journey_state,
    get_step_neighbors,
    get_student_achievements,
    mark_step_complete,
    set_step_status,
)

TEST_DB = os.path.join(tempfile.gettempdir(), "skillmatch_journey_test.db")
_orig_db_path = dbc.DB_PATH


@pytest.fixture(autouse=True)
def fresh_db():
    dbc.DB_PATH = TEST_DB
    for ext in ["", "-wal", "-shm"]:
        f = TEST_DB + ext
        if os.path.exists(f):
            try:
                os.remove(f)
            except OSError:
                pass
    setup_database(seed_demo=False)
    yield
    for ext in ["", "-wal", "-shm"]:
        f = TEST_DB + ext
        if os.path.exists(f):
            try:
                os.remove(f)
            except OSError:
                pass
    dbc.DB_PATH = _orig_db_path


def test_journey_steps_ordered_1_to_8():
    assert len(JOURNEY_STEPS) == 8
    assert [s["step_num"] for s in JOURNEY_STEPS] == list(range(1, 9))
    assert JOURNEY_STEPS[0]["key"] == "registration"
    assert JOURNEY_STEPS[1]["key"] == "assessment"
    assert JOURNEY_STEPS[2]["key"] == "profile"
    assert JOURNEY_STEPS[7]["key"] == "report"


def test_step_neighbors():
    p1, n1 = get_step_neighbors(1)
    assert p1 is None and n1["step_num"] == 2
    p4, n4 = get_step_neighbors(4)
    assert p4["step_num"] == 3 and n4["step_num"] == 5
    p8, n8 = get_step_neighbors(8)
    assert p8["step_num"] == 7 and n8 is None


def test_reconciles_existing_records_and_resumes_incomplete_step():
    sid = create_student("Priya Rao", "priya@college.edu", "B.Tech", "CSE", "CSE", "3rd Year", "AI")
    # Step 1 auto-completed because student row exists -> resumes at Step 2
    st1 = get_journey_state(sid)
    assert st1["completed_count"] == 1
    assert st1["next_step"]["step_num"] == 2

    # Completing assessment auto-completes Step 2 -> resumes at Step 3 (Learner Profile)
    save_assessment(sid, {"Python": 4.0, "SQL": 3.5})
    st2 = get_journey_state(sid)
    assert st2["completed_count"] == 2
    assert st2["next_step"]["step_num"] == 3

    # Marking Step 3 complete -> resumes at Step 4
    mark_step_complete(sid, 3)
    save_recommendations(sid, [{"career_title": "Data Analyst", "match_score": 0.85, "onet_code": "15-2051"}])
    st3 = get_journey_state(sid)
    assert st3["steps"][2]["completed"] is True
    assert st3["steps"][3]["completed"] is True
    assert st3["next_step"]["step_num"] == 5


def test_complete_all_8_steps_and_achievements():
    sid = create_student("Kiran Verma", "kiran@college.edu", "B.Tech", "IT", "IT", "4th Year", "Cloud")
    for n in range(1, 9):
        mark_step_complete(sid, n)

    path = get_learning_path("Cloud Architect")
    save_pathway(sid, "Cloud Architect", path)
    mark_topic_complete(sid, "Cloud Architect", path[0]["topic"], True)

    state = get_journey_state(sid)
    assert state["completed_count"] == 8
    assert state["progress_pct"] == 100.0
    assert state["is_complete"] is True

    set_step_status(sid, 8, False)
    assert get_journey_state(sid)["next_step"]["step_num"] == 8

    badges = get_student_achievements(sid)
    unlocked_titles = {b["title"] for b in badges if b["unlocked"]}
    assert "Launchpad Explorer" in unlocked_titles
    assert "Roadmap Finisher" in unlocked_titles
