"""
SkillMatch – Live Job Opportunities Engine
Fetches REAL job listings from verified public APIs (Remotive, Arbeitnow, The Muse).
Computes transparent skill-match scores against the student's SQLite profile.
ZERO fabricated listings – if all APIs fail, an honest network-error notice is shown.
"""

import re
import time
from typing import Dict, List, Optional
from datetime import datetime, timezone

import requests

# Cache so the app doesn't hammer the APIs on every Streamlit rerun
_JOB_CACHE: Dict[str, dict] = {}  # key → {"ts": float, "jobs": list}
_CACHE_TTL_SECONDS = 300  # 5 minutes


SUPPORTED_JOB_TYPES = ["All", "Internship / Fresher", "Remote", "Full-time", "Part-time"]

_TECH_CATEGORY_TAGS = {
    "engineering", "software", "data", "developer", "devops", "cloud",
    "machine learning", "ai", "backend", "frontend", "fullstack", "android",
    "ios", "mobile", "security", "cybersecurity", "qa", "testing",
    "database", "analyst", "scientist",
}


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "").strip().lower())


def _extract_skills_from_text(text: str, skill_catalog: List[str]) -> List[str]:
    """Find which skills from catalog appear in job description/title text."""
    low = _normalize_text(text)
    found = []
    for sk in skill_catalog:
        pattern = r"(?<![a-z0-9])" + re.escape(sk.lower()) + r"(?![a-z0-9])"
        if re.search(pattern, low):
            found.append(sk)
    return found


def _compute_match(student_skills: List[str], job_skills: List[str]) -> Dict:
    """
    Compute a transparent skill-match between student skills and detected job skills.
    Returns match_pct and matched/missing lists.
    """
    if not job_skills:
        # No detectable skills → estimate a base score for general tech roles
        return {"match_pct": 0, "matched": [], "missing": [], "job_skills_detected": 0}
    s_set = {s.lower() for s in student_skills}
    matched = [sk for sk in job_skills if sk.lower() in s_set]
    missing = [sk for sk in job_skills if sk.lower() not in s_set]
    pct = round(len(matched) / len(job_skills) * 100, 1)
    return {
        "match_pct": pct,
        "matched": matched,
        "missing": missing,
        "job_skills_detected": len(job_skills),
    }


def _infer_job_type(title: str, tags: List[str], candidate_required: str) -> str:
    """Infer the job type from title, tags, and candidate requirements."""
    combined = _normalize_text(f"{title} {' '.join(tags)} {candidate_required}")
    if any(w in combined for w in ("intern", "internship", "fresher", "graduate", "entry level", "0-1 year")):
        return "Internship / Fresher"
    if "remote" in combined:
        return "Remote"
    if "part-time" in combined or "part time" in combined:
        return "Part-time"
    return "Full-time"


def clear_job_cache() -> None:
    """Clear the in-memory live job listing cache."""
    _JOB_CACHE.clear()


def _format_date(raw_val) -> str:
    """Format ISO date strings or Unix epoch timestamps cleanly as YYYY-MM-DD."""
    if raw_val is None or raw_val == "":
        return ""
    if isinstance(raw_val, (int, float)) or str(raw_val).isdigit():
        try:
            ts = int(raw_val)
            return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d")
        except Exception:
            return str(raw_val)[:10]
    return str(raw_val)[:10]


def _infer_eligibility(title: str, tags: List[str], job_type: str, level: str = "") -> str:
    """Derive a factual eligibility label from the listing title, tags, and level."""
    combined = _normalize_text(f"{title} {' '.join(tags)} {level}")
    if job_type == "Internship / Fresher" or any(
        w in combined for w in ("intern", "fresher", "graduate", "junior", "entry", "trainee")
    ):
        return "Students / Freshers / Entry-Level"
    if "senior" in combined or "lead" in combined or "principal" in combined:
        return "Experienced / Senior"
    if level and level.lower() != "not specified":
        return level
    return "Open (All Eligible Candidates)"


# ── Remotive API ──────────────────────────────────────────────────────────────

def _fetch_remotive(skill_catalog: List[str], timeout: int = 10) -> List[Dict]:
    """Fetch remote tech jobs from Remotive public API."""
    cache_key = "remotive"
    if cache_key in _JOB_CACHE and time.time() - _JOB_CACHE[cache_key]["ts"] < _CACHE_TTL_SECONDS:
        return _JOB_CACHE[cache_key]["jobs"]

    url = "https://remotive.com/api/remote-jobs?category=software-dev&limit=50"
    try:
        resp = requests.get(url, timeout=timeout, headers={"Accept": "application/json"})
        resp.raise_for_status()
        raw_jobs = resp.json().get("jobs", [])
    except Exception:
        return []

    jobs = []
    for j in raw_jobs:
        title = str(j.get("title", ""))
        company = str(j.get("company_name", ""))
        location = str(j.get("candidate_required_location") or "Remote")
        description = str(j.get("description", ""))
        tags = [str(t) for t in (j.get("tags") or [])]
        url_link = str(j.get("url", ""))
        pub_date = _format_date(j.get("publication_date", ""))

        job_skills = _extract_skills_from_text(f"{title} {description} {' '.join(tags)}", skill_catalog)
        job_type = _infer_job_type(title, tags, location)
        eligibility = _infer_eligibility(title, tags, job_type)

        jobs.append({
            "title": title,
            "company": company,
            "location": location,
            "job_type": job_type,
            "eligibility": eligibility,
            "skills_detected": job_skills,
            "apply_url": url_link,
            "source": "Remotive",
            "posted": pub_date,
            "description_snippet": re.sub(r"<[^>]+>", "", description)[:300].strip(),
        })

    _JOB_CACHE[cache_key] = {"ts": time.time(), "jobs": jobs}
    return jobs


# ── Arbeitnow Job Board API ───────────────────────────────────────────────────

def _fetch_arbeitnow(skill_catalog: List[str], timeout: int = 10) -> List[Dict]:
    """Fetch jobs from Arbeitnow public job board API."""
    cache_key = "arbeitnow"
    if cache_key in _JOB_CACHE and time.time() - _JOB_CACHE[cache_key]["ts"] < _CACHE_TTL_SECONDS:
        return _JOB_CACHE[cache_key]["jobs"]

    url = "https://www.arbeitnow.com/api/job-board-api?page=1"
    try:
        resp = requests.get(url, timeout=timeout, headers={"Accept": "application/json"})
        resp.raise_for_status()
        raw_jobs = resp.json().get("data", [])
    except Exception:
        return []

    jobs = []
    for j in raw_jobs[:50]:
        title = str(j.get("title", ""))
        company = str(j.get("company_name", ""))
        location = str(j.get("location", "Remote"))
        description = str(j.get("description", ""))
        tags = [str(t) for t in (j.get("tags") or [])]
        url_link = str(j.get("url", ""))
        pub_date = _format_date(j.get("created_at", ""))
        remote = bool(j.get("remote"))

        low_title = _normalize_text(title)
        is_tech = any(tag in low_title for tag in _TECH_CATEGORY_TAGS) or any(
            tag in _normalize_text(t) for t in tags for tag in _TECH_CATEGORY_TAGS
        )
        if not is_tech:
            continue

        job_skills = _extract_skills_from_text(f"{title} {description} {' '.join(tags)}", skill_catalog)
        job_type = _infer_job_type(title, tags, "Remote" if remote else location)
        if not remote and job_type == "Full-time":
            pass
        elif remote and job_type == "Full-time":
            job_type = "Remote"
        eligibility = _infer_eligibility(title, tags, job_type)

        jobs.append({
            "title": title,
            "company": company,
            "location": "Remote" if remote else location,
            "job_type": job_type,
            "eligibility": eligibility,
            "skills_detected": job_skills,
            "apply_url": url_link,
            "source": "Arbeitnow",
            "posted": pub_date,
            "description_snippet": re.sub(r"<[^>]+>", "", description)[:300].strip(),
        })

    _JOB_CACHE[cache_key] = {"ts": time.time(), "jobs": jobs}
    return jobs


# ── The Muse API ──────────────────────────────────────────────────────────────

def _fetch_the_muse(skill_catalog: List[str], timeout: int = 10) -> List[Dict]:
    """Fetch tech jobs from The Muse public API."""
    cache_key = "themuse"
    if cache_key in _JOB_CACHE and time.time() - _JOB_CACHE[cache_key]["ts"] < _CACHE_TTL_SECONDS:
        return _JOB_CACHE[cache_key]["jobs"]

    url = "https://www.themuse.com/api/public/jobs?category=Computer%20and%20IT&page=0&descending=true"
    try:
        resp = requests.get(url, timeout=timeout, headers={"Accept": "application/json"})
        resp.raise_for_status()
        raw_jobs = resp.json().get("results", [])
    except Exception:
        return []

    jobs = []
    for j in raw_jobs[:50]:
        title = str(j.get("name", ""))
        company = str((j.get("company") or {}).get("name", ""))
        locations = j.get("locations") or []
        location = locations[0].get("name", "Various") if locations else "Various"
        levels = [str(lv.get("name", "")) for lv in (j.get("levels") or [])]
        ref_url = str(j.get("refs", {}).get("landing_page", ""))
        pub_date = _format_date(j.get("publication_date", ""))
        contents = str(j.get("contents", ""))

        job_skills = _extract_skills_from_text(f"{title} {contents}", skill_catalog)
        job_type = _infer_job_type(title, levels, location)
        level_str = ", ".join(levels) if levels else "Not specified"
        eligibility = _infer_eligibility(title, levels, job_type, level_str)

        jobs.append({
            "title": title,
            "company": company,
            "location": location,
            "job_type": job_type,
            "level": level_str,
            "eligibility": eligibility,
            "skills_detected": job_skills,
            "apply_url": ref_url,
            "source": "The Muse",
            "posted": pub_date,
            "description_snippet": re.sub(r"<[^>]+>", "", contents)[:300].strip(),
        })

    _JOB_CACHE[cache_key] = {"ts": time.time(), "jobs": jobs}
    return jobs


# ── Unified Fetch + Match ─────────────────────────────────────────────────────

COMMON_SKILL_CATALOG = [
    "Python", "Java", "C", "C++", "JavaScript", "TypeScript", "SQL", "NoSQL",
    "HTML", "CSS", "React", "Angular", "Vue", "Node.js", "Django", "Flask",
    "FastAPI", "Streamlit", "Machine Learning", "Deep Learning", "NLP", "TensorFlow",
    "PyTorch", "Scikit-learn", "Pandas", "NumPy", "Matplotlib", "Plotly",
    "Tableau", "Power BI", "Excel", "Statistics", "AWS", "Azure", "GCP",
    "Docker", "Kubernetes", "Git", "GitHub", "Linux", "CI/CD", "REST API",
    "GraphQL", "MongoDB", "PostgreSQL", "MySQL", "Redis", "Kafka", "Spark",
    "Hadoop", "Cybersecurity", "Networking", "Agile", "Scrum", "DevOps",
    "Android", "iOS", "Flutter", "Kotlin", "Swift", "R", "Scala", "Go",
]


def fetch_all_jobs(
    student_skills: Optional[List[str]] = None,
    keyword_filter: str = "",
    job_type_filter: str = "All",
    min_match_pct: float = 0.0,
    timeout: int = 10,
) -> Dict:
    """
    Fetch real jobs from all 3 sources, compute skill-match scores, and return
    filtered + sorted results.

    Returns:
        {
            "jobs": List[Dict],       # matched & filtered job cards
            "total_fetched": int,
            "sources_ok": List[str],
            "sources_failed": List[str],
            "cache_hit": bool,
        }
    """
    catalog = list(set(COMMON_SKILL_CATALOG + (student_skills or [])))
    s_skills = student_skills or []

    sources_ok, sources_failed = [], []
    all_raw: List[Dict] = []

    for fetch_fn, source_name in [
        (_fetch_remotive, "Remotive"),
        (_fetch_arbeitnow, "Arbeitnow"),
        (_fetch_the_muse, "The Muse"),
    ]:
        try:
            results = fetch_fn(catalog, timeout=timeout)
            if results:
                all_raw.extend(results)
                sources_ok.append(source_name)
            else:
                sources_failed.append(source_name)
        except Exception:
            sources_failed.append(source_name)

    # Annotate with skill-match data
    annotated = []
    for job in all_raw:
        match = _compute_match(s_skills, job.get("skills_detected", []))
        job["match_pct"] = match["match_pct"]
        job["matched_skills"] = match["matched"]
        job["missing_skills"] = match["missing"]
        annotated.append(job)

    # Apply filters
    filtered = annotated
    if keyword_filter.strip():
        kw = _normalize_text(keyword_filter)
        filtered = [
            j for j in filtered
            if kw in _normalize_text(j.get("title", ""))
            or kw in _normalize_text(j.get("company", ""))
            or kw in _normalize_text(j.get("description_snippet", ""))
        ]
    if job_type_filter != "All":
        filtered = [j for j in filtered if j.get("job_type") == job_type_filter]
    if min_match_pct > 0:
        filtered = [j for j in filtered if j.get("match_pct", 0) >= min_match_pct]

    # Sort: student skill-match desc, then by posted date desc
    filtered.sort(key=lambda j: (-(j.get("match_pct") or 0), -(len(j.get("matched_skills") or []))))

    return {
        "jobs": filtered,
        "total_fetched": len(all_raw),
        "sources_ok": sources_ok,
        "sources_failed": sources_failed,
        "cache_hit": False,
    }
