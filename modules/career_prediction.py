"""
SkillMatch – AI Career Prediction & Skill Gap Analysis Hub
Integrates:
  - O*NET occupational dataset + Scikit-learn TF-IDF Cosine Similarity recommender
  - Student education, interests, skills, assessment scores & learning momentum from SQLite
  - Gemini AI career trajectory reasoning & 4-stage personalized roadmap
  - Sync capability to SkillMatch's learning_pathways SQLite table
"""

import json
import re
import sqlite3
from typing import Dict, List, Optional, Tuple

from database.db_connection import DB_PATH
from ml.data_preprocessing import load_or_create_processed_data
from ml.recommendation_model import get_recommender
from modules.learning_pathway import get_resource_url

# ---------------------------------------------------------------------------
# Curated Career Skill Map (supplements the 60 O*NET dataset careers)
# ---------------------------------------------------------------------------

CAREER_SKILL_MAP: Dict[str, List[str]] = {
    "Data Scientist": [
        "Python", "Machine Learning", "Deep Learning", "Statistics", "SQL",
        "Pandas", "NumPy", "Scikit-learn", "TensorFlow", "Data Visualization",
        "Matplotlib", "Plotly", "NLP", "Research", "Communication",
    ],
    "Software Engineer": [
        "Python", "Java", "C++", "Data Structures", "Algorithms", "SQL",
        "Git", "REST API", "Linux", "Docker", "CI/CD", "Agile", "Problem Solving",
    ],
    "Machine Learning Engineer": [
        "Python", "TensorFlow", "PyTorch", "Scikit-learn", "Machine Learning",
        "Deep Learning", "Docker", "Kubernetes", "SQL", "Cloud", "Git", "MLOps",
    ],
    "Web Developer": [
        "HTML", "CSS", "JavaScript", "React", "Node.js", "SQL", "REST API",
        "Git", "TypeScript", "Responsive Design", "Docker",
    ],
    "Data Analyst": [
        "SQL", "Python", "Excel", "Tableau", "Power BI", "Statistics",
        "Data Visualization", "Pandas", "Communication", "Problem Solving",
    ],
    "DevOps Engineer": [
        "Linux", "Docker", "Kubernetes", "CI/CD", "Git", "AWS", "Azure",
        "Python", "Scripting", "Monitoring", "Networking",
    ],
    "Cloud Engineer": [
        "AWS", "Azure", "GCP", "Docker", "Kubernetes", "Networking",
        "Linux", "Security", "CI/CD", "Infrastructure as Code",
    ],
    "Cybersecurity Analyst": [
        "Networking", "Linux", "Security", "Python", "Ethical Hacking",
        "SIEM", "Risk Assessment", "Cryptography", "Firewalls",
    ],
    "Android Developer": [
        "Android", "Kotlin", "Java", "REST API", "SQLite", "Git", "Agile",
        "UI/UX Design", "Firebase",
    ],
    "AI/ML Researcher": [
        "Python", "TensorFlow", "PyTorch", "Deep Learning", "NLP",
        "Research", "Statistics", "Mathematics", "LaTeX", "Publication Writing",
    ],
}

READINESS_DIMENSIONS = [
    "Technical Coverage",
    "Skill Depth",
    "Learning Momentum",
    "Assessment Score",
]


def get_available_careers() -> Dict[str, List[str]]:
    """
    Merge all O*NET processed dataset careers with curated CAREER_SKILL_MAP careers.
    Returns {career_title: [required_skills]}.
    """
    merged: Dict[str, List[str]] = {k: list(v) for k, v in CAREER_SKILL_MAP.items()}
    try:
        df, _ = load_or_create_processed_data()
        if df is not None and not df.empty:
            skill_col = "skills_list" if "skills_list" in df.columns else "required_skills"
            if skill_col in df.columns:
                for _, row in df.iterrows():
                    title = str(row.get("career_title", "")).strip()
                    raw_sk = str(row.get(skill_col, ""))
                    skills = [s.strip() for s in raw_sk.split(",") if s.strip()]
                    if title and skills and title not in merged:
                        merged[title] = skills
    except Exception:
        pass
    return merged


# ---------------------------------------------------------------------------
# Student SQLite profile helpers
# ---------------------------------------------------------------------------

def _get_student_data(student_id: int, db_path: Optional[str] = None) -> Tuple[List[str], float]:
    """Return (student_skills, raw_avg_assessment_score)."""
    target_db = db_path or DB_PATH
    skills: List[str] = []
    avg_score = 50.0
    try:
        conn = sqlite3.connect(target_db, timeout=30.0)
        conn.row_factory = sqlite3.Row

        rows = conn.execute(
            "SELECT skill_name FROM student_skills WHERE student_id = ?", (student_id,)
        ).fetchall()
        skills = [r["skill_name"] for r in rows]

        score_rows = conn.execute(
            "SELECT score FROM skill_assessments WHERE student_id = ?", (student_id,)
        ).fetchall()
        if score_rows:
            avg_score = sum(r["score"] for r in score_rows) / len(score_rows)

        conn.close()
    except Exception:
        pass
    return skills, avg_score


def _get_student_profile(student_id: int, db_path: Optional[str] = None) -> Dict[str, str]:
    """Fetch education, degree, department, year, and interests from students table."""
    target_db = db_path or DB_PATH
    profile = {
        "name": "Student",
        "education_level": "",
        "degree": "",
        "department": "",
        "year_of_study": "",
        "interests": "",
    }
    try:
        conn = sqlite3.connect(target_db, timeout=30.0)
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT * FROM students WHERE id = ?", (student_id,)
        ).fetchone()
        conn.close()
        if row:
            d = dict(row)
            for k in profile:
                if d.get(k):
                    profile[k] = str(d[k])
    except Exception:
        pass
    return profile


def _get_learning_momentum(student_id: int, db_path: Optional[str] = None) -> float:
    """Score 0-100 based on completed learning pathway steps."""
    target_db = db_path or DB_PATH
    try:
        conn = sqlite3.connect(target_db, timeout=30.0)
        total = conn.execute(
            "SELECT COUNT(*) FROM learning_progress WHERE student_id = ?", (student_id,)
        ).fetchone()[0]
        completed = conn.execute(
            "SELECT COUNT(*) FROM learning_progress WHERE student_id = ? AND is_completed = 1",
            (student_id,),
        ).fetchone()[0]
        conn.close()
        if total == 0:
            return 0.0
        return round(completed / total * 100, 1)
    except Exception:
        return 0.0


def _compute_interest_and_edu_alignment(profile: Dict[str, str], career_title: str, required_skills: List[str]) -> float:
    """Compute a transparent 0-100 alignment score between student's education/interests and role."""
    text = f"{profile.get('degree','')} {profile.get('department','')} {profile.get('interests','')}".lower()
    if not text.strip():
        return 50.0
    career_tokens = set(re.findall(r"[a-z]{3,}", career_title.lower()))
    skill_tokens = {sk.lower() for sk in required_skills}
    hits = sum(1 for tok in career_tokens if tok in text)
    hits += sum(1 for sk in skill_tokens if len(sk) > 2 and sk in text)
    if any(w in text for w in ("computer", "software", "data", "ai", "ml", "engineering", "technology")):
        hits += 1
    return round(min(100.0, 40.0 + hits * 15.0), 1)


def _compute_tfidf_similarity(student_skills: List[str], target_career: str, interests: str = "") -> float:
    """Query SkillMatch's existing Scikit-learn TF-IDF recommender for target_career."""
    if not student_skills:
        return 0.0
    try:
        rec = get_recommender()
        results = rec.recommend(student_skills, top_n=60, student_interests=interests)
        for r in results:
            if r["career_title"].strip().lower() == target_career.strip().lower():
                return float(r["match_pct"])
    except Exception:
        pass
    return 0.0


# ---------------------------------------------------------------------------
# Core readiness computation
# ---------------------------------------------------------------------------

def compute_skill_readiness(
    student_id: int,
    target_career: str,
    api_key: str = "",
    db_path: Optional[str] = None,
) -> Dict:
    """
    Compute a multi-dimensional readiness score for target_career combining:
      - Exact & normalized skill overlap
      - Student skill depth
      - Learning momentum (SQLite)
      - Skill assessment strength (normalizing 1-5 SQLite scale or 0-100 test scale)
      - Education & interests alignment
      - Existing Scikit-learn TF-IDF match %

    Returns:
        {
            "career": str,
            "overall_score": float,          # 0-100
            "dimensions": {dim: score},      # 4 radar dimensions, 0-100 each
            "matched_skills": List[str],
            "missing_skills": List[str],
            "required_skills": List[str],
            "ai_summary": str,
            "tfidf_match_pct": float,
            "interest_fit_pct": float,
            "education_context": str,
        }
    """
    target_db = db_path or DB_PATH
    career_map = get_available_careers()
    required = career_map.get(target_career, [])

    student_skills, raw_avg_assessment = _get_student_data(student_id, target_db)
    profile = _get_student_profile(student_id, target_db)

    assessment_dim = (
        round(raw_avg_assessment * 20.0, 1)
        if 0 < raw_avg_assessment <= 5.0
        else round(min(100.0, raw_avg_assessment), 1)
    )

    s_set = {s.lower() for s in student_skills}
    matched = [sk for sk in required if sk.lower() in s_set]
    missing = [sk for sk in required if sk.lower() not in s_set]
    tech_coverage = round(len(matched) / max(len(required), 1) * 100, 1)

    extra = len([s for s in student_skills if s.lower() not in {r.lower() for r in required}])
    skill_depth = round(min(100.0, tech_coverage + extra * 3.0), 1)

    momentum = _get_learning_momentum(student_id, target_db)
    interest_fit = _compute_interest_and_edu_alignment(profile, target_career, required)
    tfidf_pct = _compute_tfidf_similarity(student_skills, target_career, profile.get("interests", ""))

    overall = round(
        0.35 * tech_coverage
        + 0.25 * skill_depth
        + 0.20 * momentum
        + 0.20 * assessment_dim,
        1,
    )

    dimensions = {
        "Technical Coverage": tech_coverage,
        "Skill Depth": skill_depth,
        "Learning Momentum": momentum,
        "Assessment Score": assessment_dim,
    }

    ai_summary = _generate_ai_summary(
        student_skills, matched, missing, target_career, overall, profile, api_key
    )

    edu_parts = [p for p in [profile.get("education_level"), profile.get("degree"), profile.get("department")] if p]
    edu_ctx = " | ".join(edu_parts) if edu_parts else "Not specified"

    return {
        "career": target_career,
        "overall_score": overall,
        "dimensions": dimensions,
        "matched_skills": matched,
        "missing_skills": missing,
        "required_skills": required,
        "ai_summary": ai_summary,
        "tfidf_match_pct": tfidf_pct,
        "interest_fit_pct": interest_fit,
        "education_context": edu_ctx,
    }


def _generate_ai_summary(
    student_skills: List[str],
    matched: List[str],
    missing: List[str],
    target_career: str,
    overall_score: float,
    profile: Optional[Dict[str, str]] = None,
    api_key: str = "",
) -> str:
    """Generate a 3-sentence Gemini AI career readiness explanation (with deterministic fallback)."""
    prof = profile or {}
    edu_str = f"{prof.get('degree','')} ({prof.get('department','')})".strip(" ()") or "Engineering student"
    interests_str = prof.get("interests") or "Technology"

    prompt = (
        f"Student background: {edu_str}; Interests: {interests_str}.\n"
        f"Current skills: {', '.join(student_skills[:20]) or 'None listed'}.\n"
        f"Target career: {target_career}.\n"
        f"Already possesses: {', '.join(matched[:10]) or 'None of the required skills yet'}.\n"
        f"Missing skills: {', '.join(missing[:10]) or 'None — ready!'}.\n"
        f"Calculated readiness score: {overall_score}/100.\n\n"
        "In 3 clear sentences, explain: (1) how their education, interests, and skills fit this role, "
        "(2) the most critical missing skills to bridge first, and (3) one concrete project or next step."
    )

    if api_key:
        try:
            from modules.ai_chatbot import call_gemini_api, is_plausible_gemini_key
            if is_plausible_gemini_key(api_key):
                result = call_gemini_api(
                    api_key,
                    [{"role": "user", "content": prompt}],
                    "You are SkillMatch AI Career Predictor. Be concise, analytical, and encouraging.",
                )
                if result and not result.startswith("❌"):
                    return result
        except Exception:
            pass

    if overall_score >= 70:
        readiness = "strong readiness"
    elif overall_score >= 40:
        readiness = "moderate readiness"
    else:
        readiness = "early-stage readiness"

    top_missing = missing[:3]
    action = f"Focus on learning {top_missing[0]}" if top_missing else "build a portfolio capstone project"

    return (
        f"Based on your background ({edu_str}) and current skills, you show {readiness} "
        f"for {target_career} with a score of {overall_score}/100. "
        f"Your most critical skill gaps are: {', '.join(top_missing) if top_missing else 'none'}. "
        f"Immediate next step: {action}."
    )


# ---------------------------------------------------------------------------
# 4-stage Roadmap generation
# ---------------------------------------------------------------------------

def generate_prediction_roadmap(
    student_id: int,
    target_career: str,
    api_key: str = "",
    db_path: Optional[str] = None,
) -> List[Dict]:
    """
    Generate a personalized 4-stage learning roadmap for target_career.

    Returns list of stage dicts:
        [{"stage": int, "title": str, "duration": str, "skills": List[str], "resources": List[str]}]
    """
    target_db = db_path or DB_PATH
    readiness = compute_skill_readiness(student_id, target_career, api_key="", db_path=target_db)
    missing = readiness["missing_skills"]
    matched = readiness["matched_skills"]
    score = readiness["overall_score"]

    if api_key:
        try:
            from modules.ai_chatbot import is_plausible_gemini_key
            if is_plausible_gemini_key(api_key):
                roadmap = _gemini_roadmap(target_career, matched, missing, score, api_key)
                if roadmap:
                    return roadmap
        except Exception:
            pass

    n = max(len(missing), 1)
    per_stage = max(1, (n + 3) // 4)
    stages = []
    stage_meta = [
        ("Foundation", "2–4 weeks"),
        ("Core Skills", "4–6 weeks"),
        ("Applied Practice", "4–6 weeks"),
        ("Portfolio & Job Prep", "2–4 weeks"),
    ]
    for i, (title, duration) in enumerate(stage_meta):
        start = i * per_stage
        end = min(n, start + per_stage) if i < 3 else n
        stage_skills = missing[start:end] if start < len(missing) else []
        stages.append({
            "stage": i + 1,
            "title": f"Stage {i+1}: {title}",
            "duration": duration,
            "skills": stage_skills,
            "resources": _suggest_resources(stage_skills, target_career),
        })
    return stages


def _gemini_roadmap(
    target_career: str,
    matched: List[str],
    missing: List[str],
    score: float,
    api_key: str,
) -> List[Dict]:
    """Ask Gemini to produce a JSON 4-stage roadmap."""
    prompt = (
        f"Create a 4-stage learning roadmap for a student targeting '{target_career}'.\n"
        f"Known skills: {', '.join(matched[:8]) or 'fundamentals only'}.\n"
        f"Missing skills to learn: {', '.join(missing[:12]) or 'advanced specialization'}.\n"
        f"Current readiness score: {score}/100.\n\n"
        'Return ONLY a JSON array of exactly 4 objects with keys: '
        '"stage" (int 1..4), "title" (str), "duration" (str, e.g. "3-4 weeks"), '
        '"skills" (list of 2-4 strings), "resources" (list of 2-3 specific course/resource names). '
        "No markdown fences, just the JSON array."
    )
    from modules.ai_chatbot import call_gemini_api
    result = call_gemini_api(
        api_key,
        [{"role": "user", "content": prompt}],
        "You are an expert technical curriculum architect. Output valid JSON array only.",
    )
    if not result or result.startswith("❌"):
        return []
    match = re.search(r"\[.*\]", result, re.DOTALL)
    if not match:
        return []
    try:
        stages = json.loads(match.group())
        if isinstance(stages, list) and len(stages) == 4:
            return stages
    except Exception:
        pass
    return []


def _suggest_resources(skills: List[str], career: str) -> List[str]:
    """Return curated resource recommendations using SkillMatch's SKILL_RESOURCES + role fallbacks."""
    resource_map = {
        "Python": "Python for Everybody (Coursera) — kaggle.com/learn/python",
        "Machine Learning": "ML Specialization – Andrew Ng (Coursera)",
        "Deep Learning": "Deep Learning Specialization (deeplearning.ai)",
        "SQL": "SQL Tutorial & Practice — mode.com/sql-tutorial",
        "React": "Official React Docs — react.dev",
        "Docker": "Docker & Kubernetes Practical Guide — docs.docker.com",
        "AWS": "AWS Cloud Practitioner / Solutions Architect — aws.amazon.com/training",
        "Data Structures": "Data Structures & Algorithms — leetcode.com/explore",
        "Statistics": "Statistics & Probability — khanacademy.org",
        "TensorFlow": "TensorFlow Developer Curriculum — tensorflow.org/learn",
    }
    resources = []
    for sk in skills[:3]:
        if sk in resource_map:
            resources.append(resource_map[sk])
        else:
            resources.append(f"{sk} Documentation / Guide ({get_resource_url(sk)})")
    if not resources:
        resources.append(f"{career} Capstone & Portfolio Practice ({get_resource_url(career)})")
    return resources


def convert_roadmap_to_pathway_steps(roadmap: List[Dict]) -> List[Dict]:
    """
    Convert a 4-stage AI Career Prediction roadmap into rows compatible with
    modules.learning_pathway.save_pathway(student_id, career_title, steps).
    """
    tier_map = {1: "Beginner", 2: "Intermediate", 3: "Intermediate", 4: "Advanced"}
    steps = []
    step_num = 1
    for stg in roadmap:
        level = tier_map.get(int(stg.get("stage", 1)), "Intermediate")
        skills = stg.get("skills") or []
        resources = stg.get("resources") or []
        title = stg.get("title", f"Stage {step_num}")
        duration = stg.get("duration", "")
        if skills:
            for sk in skills:
                steps.append({
                    "level": level,
                    "step": step_num,
                    "topic": f"{sk} ({title})",
                    "description": f"Stage duration: {duration}. Recommended: {'; '.join(resources[:2])}",
                    "url": get_resource_url(sk),
                })
                step_num += 1
        else:
            steps.append({
                "level": level,
                "step": step_num,
                "topic": title,
                "description": f"Stage duration: {duration}. Recommended: {'; '.join(resources[:2])}",
                "url": get_resource_url(title),
            })
            step_num += 1
    return steps


# ---------------------------------------------------------------------------
# Top-3 career prediction (combining curated + O*NET TF-IDF candidates)
# ---------------------------------------------------------------------------

def get_career_prediction_summary(
    student_id: int,
    api_key: str = "",
    db_path: Optional[str] = None,
) -> List[Dict]:
    """
    Predict top 3 best-fit careers by evaluating curated tracks + top O*NET TF-IDF matches,
    factoring in skill coverage, depth, assessment strength, education/interests, and momentum.
    """
    target_db = db_path or DB_PATH
    career_map = get_available_careers()
    student_skills, _ = _get_student_data(student_id, target_db)
    profile = _get_student_profile(student_id, target_db)

    candidate_careers = list(CAREER_SKILL_MAP.keys())
    if student_skills:
        try:
            rec = get_recommender()
            ml_top = rec.recommend(student_skills, top_n=8, student_interests=profile.get("interests", ""))
            for r in ml_top:
                title = r["career_title"]
                if title in career_map and title not in candidate_careers:
                    candidate_careers.append(title)
        except Exception:
            pass

    results = []
    for career in candidate_careers:
        try:
            r = compute_skill_readiness(student_id, career, api_key="", db_path=target_db)
            results.append(r)
        except Exception:
            continue

    results.sort(key=lambda x: (-x["overall_score"], -x.get("tfidf_match_pct", 0.0)))
    top3 = results[:3]

    if top3 and api_key:
        top3[0]["ai_summary"] = _generate_ai_summary(
            student_skills,
            top3[0]["matched_skills"],
            top3[0]["missing_skills"],
            top3[0]["career"],
            top3[0]["overall_score"],
            profile,
            api_key,
        )
    return top3
