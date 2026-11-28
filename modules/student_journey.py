"""
SkillMatch – Sequential 8-Step Student Journey & Achievement Engine
Tracks step completion persistently in SQLite (`student_journey_progress`),
reconciles completion automatically from existing student records,
and computes unlocked achievements for Dashboard and Progress Tracking.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from database.db_connection import execute_query, get_connection

JOURNEY_STEPS: List[Dict[str, Any]] = [
    {
        "step_num": 1,
        "key": "registration",
        "title": "Student Registration",
        "short_title": "Register",
        "icon": "📝",
        "page": "pages/2_Registration.py",
        "description": "Create academic profile, branch & initial skills",
    },
    {
        "step_num": 2,
        "key": "assessment",
        "title": "Skill Assessment",
        "short_title": "Assess",
        "icon": "📊",
        "page": "pages/3_Skill_Assessment.py",
        "description": "Complete MCQ diagnostic & competency sliders",
    },
    {
        "step_num": 3,
        "key": "profile",
        "title": "Learner Profile",
        "short_title": "Profile",
        "icon": "👤",
        "page": "pages/4_Learner_Profile.py",
        "description": "Review & edit skills, analytics radar & strengths",
    },
    {
        "step_num": 4,
        "key": "recommendations",
        "title": "Career Recommendations",
        "short_title": "Careers",
        "icon": "🎯",
        "page": "pages/5_Career_Recommendations.py",
        "description": "Explore ML-matched O*NET roles & fit scores",
    },
    {
        "step_num": 5,
        "key": "gap_analysis",
        "title": "Skill Gap Analysis",
        "short_title": "Gaps",
        "icon": "📉",
        "page": "pages/6_Skill_Gap_Analysis.py",
        "description": "Inspect competent, low-proficiency & missing skills",
    },
    {
        "step_num": 6,
        "key": "pathway",
        "title": "Learning Pathway",
        "short_title": "Pathway",
        "icon": "🗺️",
        "page": "pages/8_Learning_Pathway.py",
        "description": "Follow 3-tier personalized curriculum & resources",
    },
    {
        "step_num": 7,
        "key": "progress",
        "title": "Progress Tracking",
        "short_title": "Progress",
        "icon": "✅",
        "page": "pages/9_Progress_Tracking.py",
        "description": "Track completed topics & unlock milestones",
    },
    {
        "step_num": 8,
        "key": "report",
        "title": "Career Report",
        "short_title": "Report",
        "icon": "📄",
        "page": "pages/10_Career_Report.py",
        "description": "Download official PDF career readiness dossier",
    },
]

STEP_BY_NUM: Dict[int, Dict[str, Any]] = {s["step_num"]: s for s in JOURNEY_STEPS}
STEP_BY_KEY: Dict[str, Dict[str, Any]] = {s["key"]: s for s in JOURNEY_STEPS}


def _ensure_table() -> None:
    """Create student_journey_progress if missing (safe for legacy DB fixtures)."""
    execute_query(
        """
        CREATE TABLE IF NOT EXISTS student_journey_progress (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id      INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
            step_num        INTEGER NOT NULL,
            step_key        TEXT NOT NULL,
            completed       INTEGER DEFAULT 0,
            completed_at    TIMESTAMP,
            updated_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(student_id, step_num)
        )
        """
    )


def mark_step_complete(student_id: int, step_num: int, completed: bool = True) -> None:
    """Persist completion state of a journey step (1..8) in SQLite."""
    if not student_id or step_num not in STEP_BY_NUM:
        return
    _ensure_table()
    step_key = STEP_BY_NUM[step_num]["key"]
    now_iso = datetime.now().isoformat()
    comp_int = 1 if completed else 0
    comp_at = now_iso if completed else None
    execute_query(
        """
        INSERT INTO student_journey_progress (student_id, step_num, step_key, completed, completed_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(student_id, step_num) DO UPDATE SET
            completed = CASE WHEN excluded.completed = 1 THEN 1 ELSE student_journey_progress.completed END,
            completed_at = COALESCE(student_journey_progress.completed_at, excluded.completed_at),
            updated_at = excluded.updated_at
        """,
        (student_id, step_num, step_key, comp_int, comp_at, now_iso),
    )


def set_step_status(student_id: int, step_num: int, completed: bool) -> None:
    """Explicitly overwrite completion flag (used when resetting/updating steps)."""
    if not student_id or step_num not in STEP_BY_NUM:
        return
    _ensure_table()
    step_key = STEP_BY_NUM[step_num]["key"]
    now_iso = datetime.now().isoformat()
    execute_query(
        """
        INSERT INTO student_journey_progress (student_id, step_num, step_key, completed, completed_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(student_id, step_num) DO UPDATE SET
            completed = excluded.completed,
            completed_at = excluded.completed_at,
            updated_at = excluded.updated_at
        """,
        (student_id, step_num, step_key, 1 if completed else 0, now_iso if completed else None, now_iso),
    )


def get_journey_state(student_id: Optional[int], current_step: Optional[int] = None) -> Dict[str, Any]:
    """
    Build the full 8-step journey state for a student by merging explicit journey rows
    with inferred completion from core SQLite tables so existing profiles resume seamlessly.
    """
    if not student_id:
        active_num = current_step or 1
        steps = []
        for s in JOURNEY_STEPS:
            st_item = dict(s)
            st_item["completed"] = False
            st_item["status"] = "current" if s["step_num"] == active_num else "upcoming"
            steps.append(st_item)
        return {
            "steps": steps,
            "completed_count": 0,
            "total_steps": len(JOURNEY_STEPS),
            "progress_pct": 0.0,
            "next_step": dict(JOURNEY_STEPS[0]),
            "active_step": dict(STEP_BY_NUM.get(active_num, JOURNEY_STEPS[0])),
            "is_complete": False,
        }

    _ensure_table()
    conn = get_connection()
    try:
        cur = conn.cursor()
        explicit_rows = cur.execute(
            "SELECT step_num, completed FROM student_journey_progress WHERE student_id = ?",
            (student_id,),
        ).fetchall()
        completed_map: Dict[int, bool] = {
            int(r["step_num"]): bool(r["completed"]) for r in explicit_rows
        }

        # Reconcile automatically from authoritative tables
        has_student = bool(
            cur.execute("SELECT 1 FROM students WHERE id = ?", (student_id,)).fetchone()
        )
        has_assess = bool(
            cur.execute("SELECT 1 FROM skill_assessments WHERE student_id = ? LIMIT 1", (student_id,)).fetchone()
        )
        has_recs = bool(
            cur.execute("SELECT 1 FROM career_recommendations WHERE student_id = ? LIMIT 1", (student_id,)).fetchone()
        )
        prog_done = cur.execute(
            "SELECT COUNT(*) as c FROM learning_progress WHERE student_id = ? AND is_completed = 1",
            (student_id,),
        ).fetchone()
        has_prog_done = bool(prog_done and prog_done["c"] > 0)

        if has_student:
            completed_map[1] = True
        if has_assess:
            completed_map[2] = True
        if has_recs:
            completed_map[4] = True
        if has_prog_done:
            completed_map[6] = True
    finally:
        conn.close()

    next_step_dict = None
    for s in JOURNEY_STEPS:
        if not completed_map.get(s["step_num"], False):
            next_step_dict = dict(s)
            break
    if next_step_dict is None:
        next_step_dict = dict(JOURNEY_STEPS[-1])

    focus_num = current_step if current_step in STEP_BY_NUM else next_step_dict["step_num"]

    steps_out: List[Dict[str, Any]] = []
    completed_cnt = 0
    for s in JOURNEY_STEPS:
        done = bool(completed_map.get(s["step_num"], False))
        if done:
            completed_cnt += 1
        item = dict(s)
        item["completed"] = done
        if s["step_num"] == focus_num:
            item["status"] = "current"
        elif done:
            item["status"] = "completed"
        else:
            item["status"] = "upcoming"
        steps_out.append(item)

    total = len(JOURNEY_STEPS)
    pct = round((completed_cnt / total) * 100.0, 1)
    return {
        "steps": steps_out,
        "completed_count": completed_cnt,
        "total_steps": total,
        "progress_pct": pct,
        "next_step": next_step_dict,
        "active_step": dict(STEP_BY_NUM[focus_num]),
        "is_complete": completed_cnt == total,
    }


def get_step_neighbors(step_num: int) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """Return (prev_step_dict, next_step_dict) for sequential navigation buttons."""
    prev_s = dict(STEP_BY_NUM[step_num - 1]) if (step_num - 1) in STEP_BY_NUM else None
    next_s = dict(STEP_BY_NUM[step_num + 1]) if (step_num + 1) in STEP_BY_NUM else None
    return prev_s, next_s


def get_student_achievements(student_id: Optional[int]) -> List[Dict[str, Any]]:
    """Compute real SQLite-backed achievement badges for a student."""
    if not student_id:
        return []

    conn = get_connection()
    try:
        cur = conn.cursor()
        sk_cnt = cur.execute("SELECT COUNT(*) FROM student_skills WHERE student_id = ?", (student_id,)).fetchone()[0]
        as_cnt = cur.execute("SELECT COUNT(*) FROM skill_assessments WHERE student_id = ?", (student_id,)).fetchone()[0]
        rec_cnt = cur.execute("SELECT COUNT(*) FROM career_recommendations WHERE student_id = ?", (student_id,)).fetchone()[0]
        lp_done = cur.execute(
            "SELECT COUNT(*) FROM learning_progress WHERE student_id = ? AND is_completed = 1",
            (student_id,),
        ).fetchone()[0]

        def _safe_count(table: str) -> int:
            try:
                return int(cur.execute(f"SELECT COUNT(*) FROM {table} WHERE student_id = ?", (student_id,)).fetchone()[0])
            except Exception:
                return 0

        res_cnt = _safe_count("resume_analyses")
        int_cnt = _safe_count("interview_sessions")
        voice_cnt = _safe_count("voice_interactions")
    finally:
        conn.close()

    journey = get_journey_state(student_id)
    j_done = journey["completed_count"]

    return [
        {
            "icon": "🚀",
            "title": "Launchpad Explorer",
            "desc": "Registered & activated profile",
            "unlocked": True,
            "color": "#00D4FF",
        },
        {
            "icon": "🧠",
            "title": "Diagnostic Scholar",
            "desc": f"{as_cnt} skills assessed & synced",
            "unlocked": as_cnt > 0,
            "color": "#7B2FFF",
        },
        {
            "icon": "🧰",
            "title": "Skill Collector",
            "desc": f"{sk_cnt} competencies tracked (5+ goal)",
            "unlocked": sk_cnt >= 5,
            "color": "#00F5D4",
        },
        {
            "icon": "🎯",
            "title": "Career Navigator",
            "desc": "Generated ML career recommendations",
            "unlocked": rec_cnt > 0,
            "color": "#FFD700",
        },
        {
            "icon": "📚",
            "title": "Roadmap Finisher",
            "desc": f"{lp_done} learning topics completed",
            "unlocked": lp_done >= 1,
            "color": "#FF006E",
        },
        {
            "icon": "🤖",
            "title": "AI Power User",
            "desc": "Used Resume, Interview, or Voice AI",
            "unlocked": (res_cnt + int_cnt + voice_cnt) >= 1,
            "color": "#00F5D4",
        },
        {
            "icon": "🏆",
            "title": "Journey Master",
            "desc": f"{j_done}/8 guided journey steps completed",
            "unlocked": j_done >= 8,
            "color": "#FFD700",
        },
    ]
