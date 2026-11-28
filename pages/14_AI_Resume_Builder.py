"""
Page 14 – AI Resume Builder & ATS Analyzer
Allows students to upload PDF resumes for section extraction and Gemini ATS feedback,
or build and download multi-template PDF resumes pre-filled from their SQLite profile.
"""

import os
import sys
import streamlit as st
import plotly.graph_objects as go

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from database.db_setup import setup_database
setup_database()

css_path = os.path.join(ROOT, "assets", "styles", "style.css")
if os.path.exists(css_path):
    with open(css_path, "r", encoding="utf-8", errors="replace") as f:
        st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)

from assets.premium_ui import inject_premium_ui, premium_header, neon_divider, queue_sound, render_futuristic_footer
inject_premium_ui("resume")

from modules.student_registration import get_student_by_id, get_student_skills
from modules.ai_chatbot import get_api_credentials
from ml.data_preprocessing import load_or_create_processed_data
from modules.resume_engine import (
    RESUME_TEMPLATES,
    extract_text_from_pdf,
    parse_resume_sections,
    analyze_resume_ats,
    generate_resume_pdf,
    save_resume_analysis,
    get_resume_history,
)

premium_header(
    "AI Resume Builder & ATS Analyzer",
    "Upload your PDF resume for Gemini AI ATS scoring & feedback, or generate a polished multi-template PDF resume.",
    "📄"
)
neon_divider()

student_id = st.session_state.get("student_id")
student = get_student_by_id(student_id) if student_id else None
student_skills_rows = get_student_skills(student_id) if student_id else []
student_skill_names = [s["skill_name"] for s in student_skills_rows]

career_df, _ = load_or_create_processed_data()
career_titles = sorted(career_df["career_title"].dropna().unique().tolist()) if not career_df.empty else [
    "Data Scientist", "Software Engineer", "Machine Learning Engineer", "Cloud Architect", "Web Developer"
]
default_role = st.session_state.get("selected_career") or (career_titles[0] if career_titles else "Software Engineer")
default_idx = career_titles.index(default_role) if default_role in career_titles else 0

creds = get_api_credentials()
gemini_key = creds.get("gemini_key")

# Sidebar status & target role
with st.sidebar:
    st.markdown("### 📄 Resume AI Engine")
    if gemini_key:
        st.success("🟢 Gemini Live ATS Analysis Active")
    else:
        st.info("⚡ Built-in ATS Engine Active (Add Gemini key in Secrets or AI Assistant for LLM review)")
    if student:
        st.caption(f"👤 Active Profile: **{student['name']}**")
    else:
        st.warning("Log in via Registration or Demo button on Home to save analyses to your profile.")

tab_analyze, tab_build, tab_history = st.tabs([
    "🔍 Upload & ATS Analyzer",
    "🛠️ AI Resume Builder (PDF)",
    "🗂️ Saved Analyses",
])

# ══════════════════════════════════════════════════════════════════════════════
# TAB 1: UPLOAD & ATS ANALYZER
# ══════════════════════════════════════════════════════════════════════════════
with tab_analyze:
    c_up, c_role = st.columns([2, 1])
    with c_up:
        uploaded_pdf = st.file_uploader(
            "Upload your resume (PDF format)",
            type=["pdf"],
            help="Extracts Education, Skills, Experience, and Projects for ATS & Gemini review.",
        )
    with c_role:
        target_role = st.selectbox("Target Job Role", career_titles, index=default_idx, key="ats_target_role")

    role_keywords = list(student_skill_names)
    if not career_df.empty and target_role in career_df["career_title"].values:
        skill_col = "skills_list" if "skills_list" in career_df.columns else "required_skills"
        if skill_col in career_df.columns:
            raw_req = str(career_df.loc[career_df["career_title"] == target_role, skill_col].iloc[0])
            role_keywords = [k.strip() for k in raw_req.split(",") if k.strip()]

    if uploaded_pdf is not None:
        pdf_bytes = uploaded_pdf.read()
        with st.spinner("Extracting PDF text & analyzing sections..."):
            raw_text = extract_text_from_pdf(pdf_bytes)

        if not raw_text:
            st.error("Could not extract readable text from this PDF. Make sure it is text-based rather than a scanned image.")
        else:
            if st.button("🚀 Run AI ATS Analysis", type="primary", use_container_width=True):
                with st.spinner("Analyzing structure, keywords, and ATS compatibility..."):
                    extracted = parse_resume_sections(raw_text, api_key=gemini_key)
                    analysis = analyze_resume_ats(
                        extracted,
                        raw_text,
                        target_role=target_role,
                        target_keywords=role_keywords,
                        api_key=gemini_key,
                    )
                    st.session_state["last_resume_extracted"] = extracted
                    st.session_state["last_resume_analysis"] = analysis
                    st.session_state["last_resume_filename"] = uploaded_pdf.name
                    if student_id:
                        save_resume_analysis(
                            student_id=student_id,
                            filename=uploaded_pdf.name,
                            target_role=target_role,
                            extracted=extracted,
                            ats_score=analysis["ats_score"],
                            feedback=analysis,
                            template_name="Uploaded PDF",
                        )

            extracted = st.session_state.get("last_resume_extracted")
            analysis = st.session_state.get("last_resume_analysis")

            if extracted and analysis:
                st.markdown("---")
                col_g, col_s = st.columns([1, 1.5])
                with col_g:
                    fig = go.Figure(go.Indicator(
                        mode="gauge+number",
                        value=analysis["ats_score"],
                        title={"text": f"ATS Score ({analysis['engine']})", "font": {"color": "#E0F7FA", "size": 14}},
                        number={"suffix": "%", "font": {"color": "#00F5D4", "size": 36}},
                        gauge={
                            "axis": {"range": [0, 100], "tickcolor": "#7B8FA3"},
                            "bar": {"color": "#00D4FF"},
                            "bgcolor": "#132238",
                            "steps": [
                                {"range": [0, 50], "color": "rgba(255,82,82,0.2)"},
                                {"range": [50, 75], "color": "rgba(255,193,7,0.2)"},
                                {"range": [75, 100], "color": "rgba(0,245,212,0.2)"},
                            ],
                        },
                    ))
                    fig.update_layout(
                        paper_bgcolor="rgba(0,0,0,0)",
                        font={"color": "#FFFFFF"},
                        height=250,
                        margin=dict(l=20, r=20, t=40, b=10),
                    )
                    st.plotly_chart(fig, use_container_width=True)

                with col_s:
                    st.markdown(f"""
                    <div class="glass-card" style="padding:1rem 1.2rem;">
                        <h4 style="color:#00D4FF !important; margin:0 0 0.5rem 0;">AI ATS Summary</h4>
                        <p style="color:#E0ECF8; margin:0 0 0.6rem 0;">{analysis['summary']}</p>
                        <p style="color:#00F5D4; margin:0; font-size:0.88rem;">
                            <strong>Keyword Match:</strong> {analysis['keyword_match_pct']}% &nbsp;|&nbsp;
                            <strong>Detected Skills:</strong> {len(extracted.get('skills', []))}
                        </p>
                    </div>
                    """, unsafe_allow_html=True)

                    c_m1, c_m2 = st.columns(2)
                    with c_m1:
                        st.markdown("**✅ Matched Keywords**")
                        st.write(", ".join(analysis["matched_keywords"]) or "None detected")
                    with c_m2:
                        st.markdown("**⚠️ Missing Target Keywords**")
                        st.write(", ".join(analysis["missing_keywords"][:8]) or "Great coverage!")

                c_str, c_imp = st.columns(2)
                with c_str:
                    st.markdown("### 💪 Strengths")
                    for item in analysis.get("strengths", []):
                        st.success(item)
                with c_imp:
                    st.markdown("### 🛠️ Improvement Suggestions")
                    for item in analysis.get("suggestions", []):
                        st.warning(item)

                with st.expander("📋 Extracted Resume Sections (Education, Skills, Experience, Projects)", expanded=False):
                    e1, e2 = st.columns(2)
                    with e1:
                        st.markdown("**🎓 Education**")
                        st.write(extracted.get("education") or ["Not clearly detected"])
                        st.markdown("**🧰 Skills**")
                        st.write(", ".join(extracted.get("skills", [])) or "None detected")
                    with e2:
                        st.markdown("**💼 Experience**")
                        st.write(extracted.get("experience") or ["Not clearly detected"])
                        st.markdown("**🚀 Projects**")
                        st.write(extracted.get("projects") or ["Not clearly detected"])
    else:
        st.info("👆 Upload a PDF resume above to run ATS keyword matching and Gemini AI feedback.")


# ══════════════════════════════════════════════════════════════════════════════
# TAB 2: AI RESUME BUILDER (MULTI-TEMPLATE PDF)
# ══════════════════════════════════════════════════════════════════════════════
with tab_build:
    st.markdown("Customize your details below (auto-filled from your SkillMatch profile) and export a clean, ATS-friendly PDF.")

    c_t1, c_t2 = st.columns([1.2, 1])
    with c_t1:
        selected_template = st.selectbox("🎨 Choose Resume Template", RESUME_TEMPLATES)
    with c_t2:
        builder_role = st.selectbox("🎯 Target Headline / Role", career_titles, index=default_idx, key="builder_role")

    default_edu = ""
    if student:
        default_edu = f"{student.get('degree') or ''} — {student.get('department') or ''} ({student.get('education_level') or ''}, {student.get('year_of_study') or ''})"

    with st.form("resume_builder_form"):
        b1, b2 = st.columns(2)
        with b1:
            r_name = st.text_input("Full Name", value=student["name"] if student else "Arjun Sharma")
            r_email = st.text_input("Email", value=student["email"] if student else "student@example.com")
            r_phone = st.text_input("Phone", value="+91 98765 43210")
        with b2:
            r_location = st.text_input("Location", value="Hyderabad, India")
            r_links = st.text_input("GitHub / LinkedIn / Portfolio", value="github.com/student | linkedin.com/in/student")
            r_skills = st.text_input(
                "Skills (comma-separated)",
                value=", ".join(student_skill_names) if student_skill_names else "Python, SQL, Machine Learning, Git, Problem Solving",
            )

        r_summary = st.text_area(
            "Professional Summary",
            value=f"Motivated {builder_role} candidate with hands-on skills in {(', '.join(student_skill_names[:4]) if student_skill_names else 'Python, SQL, and ML')} seeking impactful engineering opportunities.",
            height=80,
        )
        r_education = st.text_area("Education (one entry per line)", value=default_edu or "B.Tech Computer Science & Engineering (2022–2026)", height=70)
        r_experience = st.text_area(
            "Experience / Internships (one bullet per line)",
            value="Software Engineering Intern — Built REST APIs and automated data validation pipelines using Python and SQL.",
            height=90,
        )
        r_projects = st.text_area(
            "Key Projects (one bullet per line)",
            value="SkillMatch AI Platform — Built a career recommendation and skill-gap engine using Python, Scikit-learn TF-IDF, SQLite, and Streamlit.",
            height=90,
        )
        r_certs = st.text_area(
            "Certifications & Achievements (one per line)",
            value="Python for Data Science & Machine Learning Bootcamp",
            height=65,
        )

        build_submitted = st.form_submit_button("✨ Generate Resume PDF", type="primary", use_container_width=True)

    if build_submitted:
        profile_payload = {
            "name": r_name,
            "target_role": builder_role,
            "email": r_email,
            "phone": r_phone,
            "location": r_location,
            "links": r_links,
            "summary": r_summary,
            "education": [ln.strip() for ln in r_education.splitlines() if ln.strip()],
            "skills": [s.strip() for s in r_skills.split(",") if s.strip()],
            "experience": [ln.strip() for ln in r_experience.splitlines() if ln.strip()],
            "projects": [ln.strip() for ln in r_projects.splitlines() if ln.strip()],
            "certifications": [ln.strip() for ln in r_certs.splitlines() if ln.strip()],
        }
        pdf_out = generate_resume_pdf(profile_payload, template_name=selected_template)
        st.session_state["built_resume_pdf"] = pdf_out
        st.session_state["built_resume_name"] = f"{r_name.replace(' ', '_')}_{selected_template.replace(' ', '_')}_Resume.pdf"

        if student_id:
            save_resume_analysis(
                student_id=student_id,
                filename=st.session_state["built_resume_name"],
                target_role=builder_role,
                extracted=profile_payload,
                ats_score=90.0,
                feedback={"summary": f"Generated via {selected_template} template"},
                template_name=selected_template,
            )
        queue_sound("success")
        st.success(f"✅ Generated **{selected_template}** resume PDF ({len(pdf_out):,} bytes)!")

    if st.session_state.get("built_resume_pdf"):
        st.download_button(
            label="⬇️ Download Generated Resume PDF",
            data=st.session_state["built_resume_pdf"],
            file_name=st.session_state.get("built_resume_name", "SkillMatch_Resume.pdf"),
            mime="application/pdf",
            use_container_width=True,
        )


# ══════════════════════════════════════════════════════════════════════════════
# TAB 3: SAVED ANALYSES HISTORY
# ══════════════════════════════════════════════════════════════════════════════
with tab_history:
    if not student_id:
        st.info("Log in to view your saved resume analyses and generated PDFs.")
    else:
        history = get_resume_history(student_id)
        if not history:
            st.info("No saved resume records yet. Upload a PDF or generate a resume to store history.")
        else:
            for item in history[:10]:
                with st.expander(f"📄 {item['filename']} | {item.get('target_role') or 'General'} | ATS: {item.get('ats_score', 0):.0f}% ({item.get('template_name') or 'Uploaded'})"):
                    st.caption(f"Saved at: {item.get('created_at')}")
                    fb = item.get("feedback", {})
                    if fb.get("summary"):
                        st.write(fb["summary"])
                    if fb.get("suggestions"):
                        st.markdown("**Suggestions:**")
                        for s in fb["suggestions"]:
                            st.write(f"- {s}")

render_futuristic_footer()
