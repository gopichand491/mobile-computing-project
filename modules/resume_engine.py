"""
SkillMatch – AI Resume Builder & ATS Analyzer Engine
Extracts text & structured sections from uploaded PDF resumes, analyzes ATS
compatibility using Gemini AI (with deterministic fallback), persists analyses
to SQLite, and generates multi-template PDF resumes via ReportLab.
"""

import io
import os
import re
import json
import html
from typing import Dict, List, Any, Optional

from pypdf import PdfReader
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT

from database.db_connection import execute_query
from modules.ai_chatbot import call_gemini_api, is_plausible_gemini_key


RESUME_TEMPLATES = ["Modern Tech", "Executive Classic", "Minimalist Creative"]

COMMON_SKILLS_CATALOG = [
    "Python", "Java", "C", "C++", "JavaScript", "TypeScript", "SQL", "NoSQL",
    "HTML", "CSS", "React", "Node.js", "Django", "Flask", "FastAPI", "Streamlit",
    "Machine Learning", "Deep Learning", "Data Science", "NLP", "TensorFlow",
    "PyTorch", "Scikit-learn", "Pandas", "NumPy", "Matplotlib", "Plotly",
    "Tableau", "Power BI", "Excel", "Statistics", "AWS", "Azure", "GCP",
    "Docker", "Kubernetes", "Git", "GitHub", "Linux", "CI/CD", "REST API",
    "Cybersecurity", "Networking", "Agile", "Scrum", "Communication",
    "Leadership", "Problem Solving", "Teamwork", "Project Management",
]


def _safe(text: Any) -> str:
    """Escape XML entities for safe ReportLab Paragraph rendering."""
    if text is None:
        return ""
    return html.escape(str(text).strip())


def _extract_json_block(text: str) -> Optional[Dict[str, Any]]:
    """Extract JSON object from an LLM response (handles ```json fences)."""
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


def extract_text_from_pdf(pdf_bytes: bytes) -> str:
    """Extract plain text from uploaded PDF bytes using pypdf."""
    if not pdf_bytes:
        return ""
    reader = PdfReader(io.BytesIO(pdf_bytes))
    pages_text: List[str] = []
    for page in reader.pages:
        txt = page.extract_text() or ""
        if txt.strip():
            pages_text.append(txt.strip())
    return "\n\n".join(pages_text).strip()


def _fallback_parse_resume(raw_text: str) -> Dict[str, Any]:
    """Deterministic fallback parser for education, skills, experience, and projects."""
    lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
    email_m = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", raw_text)
    phone_m = re.search(r"(?:\+?\d[\d\s\-()]{8,15}\d)", raw_text)

    found_skills: List[str] = []
    low_text = raw_text.lower()
    for sk in COMMON_SKILLS_CATALOG:
        pattern = r"(?<![a-z0-9])" + re.escape(sk.lower()) + r"(?![a-z0-9])"
        if re.search(pattern, low_text):
            found_skills.append(sk)

    sections: Dict[str, List[str]] = {
        "education": [],
        "experience": [],
        "projects": [],
        "certifications": [],
    }
    current = None
    header_map = {
        "education": ("education", "academic", "qualification"),
        "experience": ("experience", "internship", "employment", "work history"),
        "projects": ("project", "projects"),
        "certifications": ("certification", "certifications", "achievements", "awards"),
    }

    for ln in lines:
        low_ln = ln.lower().rstrip(":")
        matched_header = None
        if len(low_ln) <= 40:
            for sec, keys in header_map.items():
                if any(low_ln == k or low_ln.startswith(k) for k in keys):
                    matched_header = sec
                    break
        if matched_header:
            current = matched_header
            continue
        if current:
            sections[current].append(ln)

    return {
        "name": lines[0] if lines else "Candidate",
        "email": email_m.group(0) if email_m else "",
        "phone": phone_m.group(0) if phone_m else "",
        "education": sections["education"][:8],
        "skills": found_skills,
        "experience": sections["experience"][:10],
        "projects": sections["projects"][:10],
        "certifications": sections["certifications"][:6],
    }


def parse_resume_sections(raw_text: str, api_key: Optional[str] = None) -> Dict[str, Any]:
    """
    Parse resume text into structured sections (education, skills, experience, projects).
    Uses Gemini AI when a valid key is provided, falling back to deterministic extraction.
    """
    fallback = _fallback_parse_resume(raw_text)
    if not raw_text.strip():
        return fallback

    if api_key and is_plausible_gemini_key(api_key):
        prompt = (
            "Extract structured information from the following resume text. "
            "Return ONLY valid JSON with keys: "
            '"name" (string), "email" (string), "phone" (string), '
            '"education" (list of strings), "skills" (list of strings), '
            '"experience" (list of strings), "projects" (list of strings), '
            '"certifications" (list of strings).\n\n'
            f"RESUME TEXT:\n{raw_text[:6000]}"
        )
        try:
            reply = call_gemini_api(
                api_key,
                [{"role": "user", "content": prompt}],
                "You are an expert ATS resume parser. Always output strict valid JSON only."
            )
            parsed = _extract_json_block(reply)
            if parsed:
                for key in ("education", "skills", "experience", "projects", "certifications"):
                    val = parsed.get(key)
                    if not isinstance(val, list):
                        parsed[key] = fallback[key]
                parsed.setdefault("name", fallback["name"])
                parsed.setdefault("email", fallback["email"])
                parsed.setdefault("phone", fallback["phone"])
                return parsed
        except Exception:
            pass

    return fallback


def analyze_resume_ats(
    resume_data: Dict[str, Any],
    raw_text: str,
    target_role: str,
    target_keywords: List[str],
    api_key: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Compute ATS compatibility score, matched/missing keywords, and improvement feedback.
    Uses Gemini AI when available, with deterministic ATS scoring fallback.
    """
    extracted_skills = [str(s).strip() for s in resume_data.get("skills", []) if str(s).strip()]
    low_raw = (raw_text or "").lower()
    low_skills = {s.lower() for s in extracted_skills}

    clean_targets = [k.strip() for k in target_keywords if k and k.strip()]
    matched_kw = [
        kw for kw in clean_targets
        if kw.lower() in low_skills or kw.lower() in low_raw
    ]
    missing_kw = [kw for kw in clean_targets if kw not in matched_kw]

    kw_ratio = (len(matched_kw) / len(clean_targets)) if clean_targets else (
        min(len(extracted_skills) / 8.0, 1.0)
    )

    section_points = 0
    if resume_data.get("education"):
        section_points += 25
    if extracted_skills:
        section_points += 25
    if resume_data.get("experience"):
        section_points += 25
    if resume_data.get("projects"):
        section_points += 25

    contact_bonus = 10 if (resume_data.get("email") or resume_data.get("phone")) else 0
    base_score = round(min(100.0, (kw_ratio * 45.0) + (section_points * 0.45) + contact_bonus), 1)

    suggestions: List[str] = []
    if missing_kw:
        suggestions.append(
            f"Add or demonstrate missing {target_role or 'target role'} keywords: {', '.join(missing_kw[:6])}."
        )
    if not resume_data.get("projects"):
        suggestions.append("Include 2-3 technical projects with measurable outcomes and tech stacks.")
    if not resume_data.get("experience"):
        suggestions.append("Add internships, academic lab work, or open-source experience with action verbs.")
    if not re.search(r"\d+%|\d+\+", raw_text or ""):
        suggestions.append("Quantify impact using metrics (e.g., 'Improved query latency by 35%').")
    if len(extracted_skills) < 5:
        suggestions.append("Expand your dedicated Technical Skills section so ATS parsers index them clearly.")

    strengths: List[str] = []
    if matched_kw:
        strengths.append(f"Strong keyword alignment with {target_role or 'target role'}: {', '.join(matched_kw[:5])}.")
    if resume_data.get("education"):
        strengths.append("Education section is clearly structured and detectable.")
    if resume_data.get("projects"):
        strengths.append("Hands-on project experience detected.")

    ai_source = "Built-in ATS Analyzer"
    summary_text = (
        f"Your resume scored {base_score}/100 for {target_role or 'General Tech'}. "
        f"Matched {len(matched_kw)}/{len(clean_targets) if clean_targets else len(extracted_skills)} key competencies."
    )

    if api_key and is_plausible_gemini_key(api_key) and raw_text.strip():
        prompt = (
            f"Analyze this resume for the target role '{target_role or 'Software / Data Engineer'}'.\n"
            f"Matched keywords: {matched_kw}\nMissing keywords: {missing_kw}\n"
            "Return ONLY valid JSON with keys:\n"
            '"ats_score" (number 0-100), "summary" (2-sentence assessment), '
            '"strengths" (list of 3 short bullet strings), '
            '"suggestions" (list of 4 specific actionable improvement strings).\n\n'
            f"RESUME TEXT:\n{raw_text[:5500]}"
        )
        try:
            reply = call_gemini_api(
                api_key,
                [{"role": "user", "content": prompt}],
                "You are an expert technical recruiter and ATS optimization specialist. Output valid JSON only."
            )
            parsed = _extract_json_block(reply)
            if parsed:
                ai_score = parsed.get("ats_score")
                if isinstance(ai_score, (int, float)) and 0 <= float(ai_score) <= 100:
                    base_score = round((float(ai_score) * 0.6) + (base_score * 0.4), 1)
                if parsed.get("summary"):
                    summary_text = str(parsed["summary"])
                if isinstance(parsed.get("strengths"), list) and parsed["strengths"]:
                    strengths = [str(x) for x in parsed["strengths"][:5]]
                if isinstance(parsed.get("suggestions"), list) and parsed["suggestions"]:
                    suggestions = [str(x) for x in parsed["suggestions"][:6]]
                ai_source = "Gemini AI + ATS Engine"
        except Exception:
            pass

    return {
        "ats_score": base_score,
        "keyword_match_pct": round(kw_ratio * 100, 1),
        "matched_keywords": matched_kw,
        "missing_keywords": missing_kw,
        "strengths": strengths,
        "suggestions": suggestions,
        "summary": summary_text,
        "engine": ai_source,
    }


def generate_resume_pdf(profile: Dict[str, Any], template_name: str = "Modern Tech") -> bytes:
    """
    Generate a clean, professional PDF resume in one of 3 templates:
    'Modern Tech', 'Executive Classic', or 'Minimalist Creative'.
    """
    if template_name not in RESUME_TEMPLATES:
        template_name = "Modern Tech"

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        rightMargin=40,
        leftMargin=40,
        topMargin=36,
        bottomMargin=36,
    )
    styles = getSampleStyleSheet()

    if template_name == "Modern Tech":
        primary = colors.HexColor("#0D47A1")
        accent = colors.HexColor("#00ACC1")
        header_bg = colors.HexColor("#E3F2FD")
    elif template_name == "Minimalist Creative":
        primary = colors.HexColor("#0F766E")
        accent = colors.HexColor("#14B8A6")
        header_bg = colors.HexColor("#F0FDFA")
    else:  # Executive Classic
        primary = colors.HexColor("#1F2937")
        accent = colors.HexColor("#4B5563")
        header_bg = colors.HexColor("#F9FAFB")

    name_style = ParagraphStyle(
        "ResName", parent=styles["Title"], fontSize=20, textColor=primary,
        alignment=TA_CENTER if template_name == "Executive Classic" else TA_LEFT,
        spaceAfter=4,
    )
    contact_style = ParagraphStyle(
        "ResContact", parent=styles["Normal"], fontSize=9.5, textColor=colors.HexColor("#374151"),
        alignment=TA_CENTER if template_name == "Executive Classic" else TA_LEFT,
        spaceAfter=8,
    )
    sec_style = ParagraphStyle(
        "ResSec", parent=styles["Heading2"], fontSize=12, textColor=primary,
        spaceBefore=10, spaceAfter=4,
    )
    body_style = ParagraphStyle(
        "ResBody", parent=styles["Normal"], fontSize=10, leading=14,
        textColor=colors.HexColor("#111827"), spaceAfter=4,
    )
    bullet_style = ParagraphStyle(
        "ResBullet", parent=body_style, leftIndent=14, firstLineIndent=-8, spaceAfter=3,
    )

    story: List[Any] = []

    full_name = _safe(profile.get("name") or "Student Name")
    headline = _safe(profile.get("target_role") or profile.get("degree") or "Aspiring Engineer")
    email = _safe(profile.get("email") or "")
    phone = _safe(profile.get("phone") or "")
    location = _safe(profile.get("location") or "")
    links = _safe(profile.get("links") or "")

    contact_parts = [p for p in [email, phone, location, links] if p]
    contact_line = "  |  ".join(contact_parts) if contact_parts else "SkillMatch Verified Profile"

    if template_name in ("Modern Tech", "Minimalist Creative"):
        header_tbl = Table(
            [[Paragraph(f"<b>{full_name}</b>", name_style)],
             [Paragraph(f"<b>{headline}</b>", ParagraphStyle("Sub", parent=body_style, textColor=accent, fontSize=11))],
             [Paragraph(contact_line, contact_style)]],
            colWidths=[530],
        )
        header_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), header_bg),
            ("LEFTPADDING", (0, 0), (-1, -1), 14),
            ("RIGHTPADDING", (0, 0), (-1, -1), 14),
            ("TOPPADDING", (0, 0), (0, 0), 10),
            ("BOTTOMPADDING", (0, -1), (-1, -1), 8),
            ("LINEBEFORE", (0, 0), (0, -1), 4, accent),
        ]))
        story.append(header_tbl)
    else:
        story.append(Paragraph(f"<b>{full_name}</b>", name_style))
        story.append(Paragraph(headline, ParagraphStyle("SubC", parent=contact_style, textColor=accent, fontSize=11)))
        story.append(Paragraph(contact_line, contact_style))
        story.append(HRFlowable(width="100%", thickness=1.5, color=primary))

    story.append(Spacer(1, 8))

    def add_section(title: str, items: List[str], as_bullets: bool = True):
        clean_items = [str(i).strip() for i in items if str(i).strip()]
        if not clean_items:
            return
        story.append(Paragraph(f"<b>{_safe(title)}</b>", sec_style))
        story.append(HRFlowable(width="100%", thickness=0.8, color=accent, spaceAfter=5))
        for item in clean_items:
            if as_bullets:
                story.append(Paragraph(f"• {_safe(item)}", bullet_style))
            else:
                story.append(Paragraph(_safe(item), body_style))

    if profile.get("summary"):
        add_section("PROFESSIONAL SUMMARY", [str(profile["summary"])], as_bullets=False)

    education_items = profile.get("education") or []
    if isinstance(education_items, str):
        education_items = [ln for ln in education_items.splitlines() if ln.strip()]
    add_section("EDUCATION", education_items, as_bullets=False)

    skills_list = profile.get("skills") or []
    if isinstance(skills_list, str):
        skills_list = [s.strip() for s in skills_list.split(",") if s.strip()]
    if skills_list:
        add_section("TECHNICAL & CORE SKILLS", [", ".join(skills_list)], as_bullets=False)

    exp_items = profile.get("experience") or []
    if isinstance(exp_items, str):
        exp_items = [ln for ln in exp_items.splitlines() if ln.strip()]
    add_section("EXPERIENCE & INTERNSHIPS", exp_items, as_bullets=True)

    proj_items = profile.get("projects") or []
    if isinstance(proj_items, str):
        proj_items = [ln for ln in proj_items.splitlines() if ln.strip()]
    add_section("KEY PROJECTS", proj_items, as_bullets=True)

    cert_items = profile.get("certifications") or []
    if isinstance(cert_items, str):
        cert_items = [ln for ln in cert_items.splitlines() if ln.strip()]
    add_section("CERTIFICATIONS & ACHIEVEMENTS", cert_items, as_bullets=True)

    doc.build(story)
    return buffer.getvalue()


def save_resume_analysis(
    student_id: int,
    filename: str,
    target_role: str,
    extracted: Dict[str, Any],
    ats_score: float,
    feedback: Dict[str, Any],
    template_name: str = "",
) -> int:
    """Persist a resume analysis or generated resume record in SQLite."""
    return execute_query(
        """
        INSERT INTO resume_analyses
            (student_id, filename, target_role, extracted_json, ats_score, feedback_json, template_name)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            student_id,
            filename,
            target_role,
            json.dumps(extracted),
            float(ats_score),
            json.dumps(feedback),
            template_name,
        ),
    )


def get_resume_history(student_id: int) -> List[Dict[str, Any]]:
    """Retrieve saved resume analyses for a student ordered by most recent."""
    rows = execute_query(
        """
        SELECT id, filename, target_role, extracted_json, ats_score, feedback_json, template_name, created_at
        FROM resume_analyses
        WHERE student_id = ?
        ORDER BY id DESC
        """,
        (student_id,),
        fetch="all",
    )
    results: List[Dict[str, Any]] = []
    for r in rows or []:
        d = dict(r)
        try:
            d["extracted"] = json.loads(d.get("extracted_json") or "{}")
        except Exception:
            d["extracted"] = {}
        try:
            d["feedback"] = json.loads(d.get("feedback_json") or "{}")
        except Exception:
            d["feedback"] = {}
        results.append(d)
    return results
