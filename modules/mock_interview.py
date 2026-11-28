"""
SkillMatch – AI Mock Interview Engine
Generates technical, HR/behavioral, and mixed interview questions tailored to the
student's skills and target job role using Gemini AI with a curated fallback bank.
Evaluates answers with per-question scores, feedback, strengths, and weaknesses.
Persists all sessions and responses to SQLite.
"""

import json
import re
from typing import Dict, List, Any, Optional

from database.db_connection import execute_query
from modules.ai_chatbot import call_gemini_api, is_plausible_gemini_key

INTERVIEW_TYPES = ["Technical", "HR / Behavioral", "Mixed"]

# ── Fallback question bank ────────────────────────────────────────────────────

_TECHNICAL_BANK: Dict[str, List[str]] = {
    "Data Scientist": [
        "Explain the difference between supervised and unsupervised learning with real examples.",
        "What is overfitting and how do you prevent it?",
        "Walk me through how you would handle missing values in a dataset.",
        "Explain the bias-variance tradeoff.",
        "What is cross-validation and why is it important?",
        "Describe the working of a Random Forest algorithm.",
        "How does gradient descent work?",
        "What are precision and recall, and when would you use each?",
        "Explain what regularization is and when to use L1 vs L2.",
        "How would you approach a multi-class classification problem?",
    ],
    "Software Engineer": [
        "Explain the difference between a stack and a queue. When would you use each?",
        "What is the time complexity of binary search?",
        "Explain the SOLID principles of object-oriented design.",
        "What is a RESTful API and what are its key constraints?",
        "Describe the differences between SQL and NoSQL databases.",
        "What is a deadlock and how do you prevent it?",
        "Explain how a hash table works internally.",
        "What is the difference between TCP and UDP?",
        "Walk me through the process of writing a unit test.",
        "Explain database indexing and when to use it.",
    ],
    "Machine Learning Engineer": [
        "Explain the difference between batch and online learning.",
        "What is feature engineering and why does it matter?",
        "How would you deploy a machine learning model in production?",
        "Explain the concept of transfer learning.",
        "What is the difference between model accuracy and model fairness?",
        "How do you handle class imbalance in a training dataset?",
        "Explain how a support vector machine works.",
        "What is dimensionality reduction and when would you use PCA?",
        "Walk me through MLOps and why it matters.",
        "What is a confusion matrix and how do you interpret it?",
    ],
    "_default_tech": [
        "Describe a challenging technical problem you solved and your approach.",
        "Explain the concept of object-oriented programming with examples.",
        "What is version control and why is Git important for collaboration?",
        "How would you debug a program that runs correctly locally but fails in production?",
        "Explain the difference between synchronous and asynchronous programming.",
        "What is an API and how have you used one in a project?",
        "Describe the most complex system or project you have built.",
        "What is the difference between compiled and interpreted languages?",
        "How do you ensure code quality in a team setting?",
        "Explain what containerization (Docker) is and its advantages.",
    ],
}

_HR_BANK: List[str] = [
    "Tell me about yourself and why you are interested in this role.",
    "Describe a situation where you had to work under pressure. How did you manage it?",
    "Tell me about a time you failed and what you learned from it.",
    "How do you prioritize tasks when you have multiple deadlines?",
    "Describe a situation where you had a conflict with a team member. How did you resolve it?",
    "What are your greatest professional strengths and areas for improvement?",
    "Where do you see yourself in 5 years?",
    "Why should we hire you over other candidates?",
    "Describe a project where you had to collaborate effectively with a team.",
    "How do you keep yourself updated with the latest trends in your field?",
    "Tell me about a time you took initiative without being asked.",
    "What motivates you to do your best work?",
]


def _extract_json_list(text: str) -> Optional[List[Any]]:
    """Extract a JSON array from an LLM response (handles ```json fences)."""
    if not text:
        return None
    cleaned = text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\[.*?\])\s*```", cleaned, re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1)
    else:
        arr_match = re.search(r"(\[.*\])", cleaned, re.DOTALL)
        if arr_match:
            cleaned = arr_match.group(1)
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, list) else None
    except Exception:
        return None


def _extract_json_object(text: str) -> Optional[Dict]:
    """Extract a JSON object from an LLM response."""
    if not text:
        return None
    cleaned = text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1)
    else:
        brace_match = re.search(r"(\{.*\})", cleaned, re.DOTALL)
        if brace_match:
            cleaned = brace_match.group(1)
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None


def _fallback_questions(job_role: str, interview_type: str, count: int) -> List[Dict[str, str]]:
    """Return curated fallback questions when Gemini is unavailable."""
    tech_pool = _TECHNICAL_BANK.get(job_role, _TECHNICAL_BANK["_default_tech"])
    hr_pool = _HR_BANK

    if interview_type == "Technical":
        source = tech_pool
        qtype = "Technical"
    elif interview_type == "HR / Behavioral":
        source = hr_pool
        qtype = "HR"
    else:  # Mixed
        half = count // 2
        mixed_tech = tech_pool[:half]
        mixed_hr = hr_pool[: count - half]
        result = []
        for q in mixed_tech:
            result.append({"question": q, "type": "Technical", "difficulty": "Medium"})
        for q in mixed_hr:
            result.append({"question": q, "type": "HR", "difficulty": "Medium"})
        return result[:count]

    return [
        {"question": q, "type": qtype, "difficulty": "Medium"}
        for q in source[:count]
    ]


def generate_interview_questions(
    job_role: str,
    interview_type: str,
    skills: List[str],
    count: int = 7,
    api_key: Optional[str] = None,
) -> List[Dict[str, str]]:
    """
    Generate interview questions tailored to the job role and student skills.
    Returns a list of dicts with keys: question, type, difficulty.
    Uses Gemini AI when key is available; falls back to curated question bank.
    """
    count = max(3, min(count, 10))
    fallback = _fallback_questions(job_role, interview_type, count)

    if api_key and is_plausible_gemini_key(api_key):
        skills_str = ", ".join(skills[:12]) if skills else "general programming"
        type_instruction = {
            "Technical": "technical and coding questions",
            "HR / Behavioral": "HR/behavioral and situational questions",
            "Mixed": "a mix of technical and HR/behavioral questions",
        }.get(interview_type, "technical and behavioral questions")

        prompt = (
            f"Generate {count} {type_instruction} for a '{job_role}' interview.\n"
            f"Candidate skills: {skills_str}.\n"
            f"Return ONLY a valid JSON array of objects with keys:\n"
            f'"question" (string), "type" ("Technical" or "HR"), "difficulty" ("Easy", "Medium", or "Hard").\n'
            "Make questions specific, realistic, and progressively challenging."
        )
        try:
            reply = call_gemini_api(
                api_key,
                [{"role": "user", "content": prompt}],
                "You are an expert technical interviewer and HR professional. Output strict valid JSON only.",
            )
            parsed = _extract_json_list(reply)
            if parsed and len(parsed) >= 2:
                questions = []
                for item in parsed:
                    if isinstance(item, dict) and item.get("question"):
                        questions.append({
                            "question": str(item["question"]).strip(),
                            "type": str(item.get("type", "Technical")),
                            "difficulty": str(item.get("difficulty", "Medium")),
                        })
                if len(questions) >= 2:
                    return questions[:count]
        except Exception:
            pass

    return fallback


def evaluate_interview_answer(
    job_role: str,
    question: str,
    answer: str,
    skills: List[str],
    api_key: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Evaluate a candidate's interview answer.
    Returns: score (0–10), feedback, strengths, weaknesses, ideal_answer_tip.
    Uses Gemini AI when key is available; falls back to keyword-based deterministic scoring.
    """
    # Deterministic fallback scoring
    answer_stripped = str(answer).strip()
    answer_len = len(answer_stripped.split())
    base_score = min(10.0, max(1.0, answer_len / 20.0))  # ~200 word max baseline

    kw_hits = sum(1 for sk in skills if sk.lower() in answer_stripped.lower())
    kw_bonus = min(2.0, kw_hits * 0.4)
    fallback_score = round(min(10.0, base_score + kw_bonus), 1)

    fallback_strengths = "Provided a response to the question."
    fallback_weaknesses = (
        "Could be more detailed and specific with examples and metrics."
        if answer_len < 40
        else "Ensure you clearly explain your reasoning and use the STAR method for behavioral answers."
    )
    fallback_tip = "Structure answers using STAR (Situation, Task, Action, Result) for behavioral questions and explain your thought process step by step for technical ones."
    fallback_feedback = (
        f"Your answer scored {fallback_score}/10. "
        f"{'Good start, but' if fallback_score < 7 else 'Solid answer.'} "
        f"Try to include specific examples, quantify results, and directly address each part of the question."
    )

    if not api_key or not is_plausible_gemini_key(api_key) or not answer_stripped:
        return {
            "score": fallback_score,
            "feedback": fallback_feedback,
            "strengths": fallback_strengths,
            "weaknesses": fallback_weaknesses,
            "ideal_answer_tip": fallback_tip,
            "engine": "Built-in Evaluator",
        }

    skills_str = ", ".join(skills[:10]) if skills else "general"
    prompt = (
        f"You are interviewing a candidate for '{job_role}'.\n"
        f"Question: {question}\n"
        f"Candidate Answer: {answer_stripped[:1500]}\n"
        f"Candidate Skills: {skills_str}\n\n"
        "Evaluate this answer objectively. Return ONLY valid JSON with keys:\n"
        '"score" (number 0-10, be realistic and strict), '
        '"feedback" (2-3 sentence constructive critique), '
        '"strengths" (string: what was done well), '
        '"weaknesses" (string: what could be improved), '
        '"ideal_answer_tip" (string: what a strong answer would include).'
    )
    try:
        reply = call_gemini_api(
            api_key,
            [{"role": "user", "content": prompt}],
            "You are a strict, fair, senior technical interviewer. Output strict valid JSON only.",
        )
        parsed = _extract_json_object(reply)
        if parsed:
            score_raw = parsed.get("score")
            score = round(float(score_raw), 1) if isinstance(score_raw, (int, float)) else fallback_score
            score = max(0.0, min(10.0, score))
            return {
                "score": score,
                "feedback": str(parsed.get("feedback", fallback_feedback)).strip(),
                "strengths": str(parsed.get("strengths", fallback_strengths)).strip(),
                "weaknesses": str(parsed.get("weaknesses", fallback_weaknesses)).strip(),
                "ideal_answer_tip": str(parsed.get("ideal_answer_tip", fallback_tip)).strip(),
                "engine": "Gemini AI Evaluator",
            }
    except Exception:
        pass

    return {
        "score": fallback_score,
        "feedback": fallback_feedback,
        "strengths": fallback_strengths,
        "weaknesses": fallback_weaknesses,
        "ideal_answer_tip": fallback_tip,
        "engine": "Built-in Evaluator",
    }


# ── SQLite Persistence ────────────────────────────────────────────────────────

def save_interview_session(
    student_id: int,
    job_role: str,
    interview_type: str,
    overall_score: float,
    responses: List[Dict[str, Any]],
) -> int:
    """Save a completed interview session and all responses to SQLite."""
    summary = {
        "total_questions": len(responses),
        "overall_score": overall_score,
        "avg_score": round(
            sum(r.get("score", 0) for r in responses) / len(responses), 1
        ) if responses else 0.0,
    }
    session_id = execute_query(
        """
        INSERT INTO interview_sessions (student_id, job_role, interview_type, overall_score, summary_json)
        VALUES (?, ?, ?, ?, ?)
        """,
        (student_id, job_role, interview_type, overall_score, json.dumps(summary)),
    )
    for i, r in enumerate(responses):
        execute_query(
            """
            INSERT INTO interview_responses
                (session_id, question_index, question, answer, score, feedback, strengths, weaknesses)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                i,
                r.get("question", ""),
                r.get("answer", ""),
                float(r.get("score", 0)),
                r.get("feedback", ""),
                r.get("strengths", ""),
                r.get("weaknesses", ""),
            ),
        )
    return session_id


def get_interview_history(student_id: int) -> List[Dict[str, Any]]:
    """Retrieve all interview sessions for a student, most recent first."""
    sessions = execute_query(
        """
        SELECT id, job_role, interview_type, overall_score, summary_json, created_at
        FROM interview_sessions
        WHERE student_id = ?
        ORDER BY id DESC
        """,
        (student_id,),
        fetch="all",
    )
    result = []
    for s in sessions or []:
        d = dict(s)
        try:
            d["summary"] = json.loads(d.get("summary_json") or "{}")
        except Exception:
            d["summary"] = {}
        responses = execute_query(
            "SELECT * FROM interview_responses WHERE session_id = ? ORDER BY question_index",
            (d["id"],),
            fetch="all",
        )
        d["responses"] = [dict(r) for r in (responses or [])]
        result.append(d)
    return result
