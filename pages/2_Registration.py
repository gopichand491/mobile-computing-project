"""
Page 2 – Student Registration & Authentication (Journey Step 1)
Validates student details, saves profile & skills in SQLite,
and automatically transitions new students to Step 2: Skill Assessment,
or resumes returning students at their last incomplete journey step.
"""

import html
import os
import sys
import streamlit as st

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from database.db_setup import setup_database
setup_database()

css_path = os.path.join(ROOT, "assets", "styles", "style.css")
if os.path.exists(css_path):
    with open(css_path, "r", encoding="utf-8", errors="replace") as f:
        st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)

from assets.premium_ui import (
    inject_premium_ui,
    neon_divider,
    premium_header,
    queue_sound,
    render_futuristic_footer,
    render_journey_bar,
    render_journey_nav_buttons,
)
inject_premium_ui("registration")

from modules.student_journey import get_journey_state, mark_step_complete
from modules.student_registration import (
    create_student,
    delete_student_skills,
    get_all_students,
    get_student_by_id,
    login_student,
    save_student_skills,
    validate_student_input,
)

premium_header(
    "Student Registration & Login",
    "Step 1 of your guided career journey — register your profile to automatically launch Skill Assessment.",
    "📝",
)

active_sid = st.session_state.get("student_id")
render_journey_bar(current_step=1, student_id=active_sid, show_nav_buttons=False)
neon_divider()

tab1, tab2, tab3 = st.tabs(["🆕 New Registration (Auto → Assessment)", "🔑 Student Login & Resume", "🚀 1-Click Demo"])

# ── TAB 1: New Registration ───────────────────────────────────────
with tab1:
    with st.form("registration_form"):
        st.markdown("### 👤 Personal & Academic Details")
        c1, c2 = st.columns(2)
        with c1:
            name = st.text_input("Full Name *", placeholder="e.g. Arjun Sharma")
            email = st.text_input("Email Address *", placeholder="arjun@college.edu")
            education_level = st.selectbox(
                "Education Level *",
                [
                    "B.Tech (Pursuing)", "B.Tech (Completed)", "M.Tech (Pursuing)",
                    "M.Tech (Completed)", "BCA", "MCA", "B.Sc", "M.Sc", "Diploma", "Other",
                ],
            )
        with c2:
            degree = st.text_input("Degree / Branch / Major *", placeholder="e.g. B.Tech Computer Science")
            department = st.selectbox(
                "Department *",
                [
                    "Computer Science & Engineering", "Information Technology",
                    "Electronics & Communication", "Electrical Engineering",
                    "Mechanical Engineering", "Civil Engineering",
                    "Data Science", "Artificial Intelligence & ML",
                    "Biotechnology", "Chemical Engineering", "Other",
                ],
            )
            year_of_study = st.selectbox("Year of Study *", ["1st Year", "2nd Year", "3rd Year", "4th Year", "Graduated"])

        st.markdown("### 🎯 Areas of Career Interest *")
        interest_options = [
            "Software Development", "Data Science & Analytics", "Machine Learning & AI",
            "Web Development", "Mobile App Development", "Cybersecurity",
            "Cloud Computing", "DevOps & Automation", "Database Administration",
            "UI/UX Design", "Networking", "Embedded Systems & IoT",
            "Business Analysis", "Project Management", "Research & Academia",
        ]
        interests = st.multiselect("Select your career interests (1–5):", interest_options, max_selections=5)

        st.markdown("### 🛠️ Initial Technical Skills")
        st.caption("One per line, format: `SkillName, Level 1-5`")
        tech_skills_input = st.text_area(
            "Technical Skills",
            value="Python, 4\nSQL, 3\nGit, 4\nMachine Learning, 3",
            height=115,
        )

        st.markdown("### 🤝 Initial Soft Skills")
        soft_skills_input = st.text_area(
            "Soft Skills",
            value="Communication, 4\nProblem Solving, 5\nTeamwork, 4",
            height=95,
        )

        submitted = st.form_submit_button("✅ Register & Proceed to Skill Assessment ➡️", use_container_width=True)

    if submitted:
        is_valid, err_msg = validate_student_input(name, email, department, education_level, year_of_study)
        if not is_valid:
            queue_sound("error")
            st.error(f"⚠️ Validation Error: {err_msg}")
        elif not degree.strip():
            queue_sound("error")
            st.error("⚠️ Validation Error: Please enter your Degree / Branch / Major.")
        elif len(interests) == 0:
            queue_sound("error")
            st.warning("⚠️ Please select at least one area of career interest.")
        else:
            def _parse_skill_lines(raw_text: str, skill_type: str):
                parsed = []
                for line in raw_text.strip().splitlines():
                    if not line.strip():
                        continue
                    parts = [p.strip() for p in line.split(",")]
                    sk_name = parts[0]
                    try:
                        prof = max(1, min(5, int(parts[1]))) if len(parts) > 1 else 3
                    except ValueError:
                        prof = 3
                    if sk_name:
                        parsed.append({"skill_name": sk_name, "skill_type": skill_type, "proficiency": prof})
                return parsed

            all_skills = _parse_skill_lines(tech_skills_input, "technical") + _parse_skill_lines(soft_skills_input, "soft")

            reg_ok = False
            try:
                student_id = create_student(
                    name=name,
                    email=email,
                    education_level=education_level,
                    degree=degree,
                    department=department,
                    year_of_study=year_of_study,
                    interests=", ".join(interests),
                )
                if all_skills:
                    delete_student_skills(student_id)
                    save_student_skills(student_id, all_skills)

                mark_step_complete(student_id, 1)
                st.session_state.student_id = student_id
                st.session_state.student_name = name.strip()
                st.session_state.recommendations = []
                st.session_state.selected_career = None
                st.session_state["just_registered"] = {"name": name.strip(), "id": student_id}
                queue_sound("success")
                reg_ok = True
            except Exception as e:
                queue_sound("error")
                st.error(f"Error registering student: {e}")

            if reg_ok:
                st.success(f"🎉 Registration complete for **{name.strip()}**! Redirecting to Step 2: Skill Assessment...")
                st.switch_page("pages/3_Skill_Assessment.py")

# ── TAB 2: Login & Auto-Resume ────────────────────────────────────
with tab2:
    st.markdown("### 🔑 Log In & Resume Your Guided Journey")
    st.caption("Returning students resume automatically at their last incomplete step without repeating finished assessments.")

    login_col1, login_col2 = st.columns(2)
    with login_col1:
        login_email = st.text_input("Enter Registered Email:", placeholder="student@college.edu")
        if st.button("🔓 Log In via Email & Resume", use_container_width=True):
            if not login_email.strip():
                queue_sound("error")
                st.warning("Please enter your email address.")
            else:
                user = login_student(login_email.strip())
                if user:
                    mark_step_complete(user["id"], 1)
                    st.session_state.student_id = user["id"]
                    st.session_state.student_name = user["name"]
                    st.session_state.recommendations = []
                    nxt = get_journey_state(user["id"])["next_step"]
                    st.session_state["just_resumed"] = {"name": user["name"], "step": nxt}
                    queue_sound("success")
                    st.switch_page(nxt["page"])
                else:
                    queue_sound("error")
                    st.error("No account found. Check spelling or register under New Registration.")

    with login_col2:
        all_students = get_all_students()
        if all_students:
            student_dict = {f"{s['name']} ({s['email']})": s["id"] for s in all_students}
            chosen_label = st.selectbox("Or select from registered accounts:", list(student_dict.keys()))
            if st.button("🚀 Load Profile & Resume Journey", use_container_width=True):
                sid = student_dict[chosen_label]
                user = get_student_by_id(sid)
                mark_step_complete(sid, 1)
                st.session_state.student_id = sid
                st.session_state.student_name = user["name"]
                st.session_state.recommendations = []
                nxt = get_journey_state(sid)["next_step"]
                st.session_state["just_resumed"] = {"name": user["name"], "step": nxt}
                queue_sound("success")
                st.switch_page(nxt["page"])

# ── TAB 3: 1-Click Demo Account ───────────────────────────────────
with tab3:
    st.markdown("### 🎓 Instant Demonstration Account")
    st.caption("Populate a complete B.Tech profile (Arjun Sharma) with pre-assessed skills and journey state.")

    if st.button("⚡ Initialize & Log In as Demo Student (Arjun Sharma)", type="primary", use_container_width=True):
        demo_id = create_student(
            name="Arjun Sharma",
            email="arjun.demo@skillmatch.edu",
            education_level="B.Tech (Pursuing)",
            degree="B.Tech Computer Science",
            department="Computer Science & Engineering",
            year_of_study="3rd Year",
            interests="Data Science & Analytics, Machine Learning & AI, Software Development",
        )
        demo_skills = [
            {"skill_name": "Python", "skill_type": "technical", "proficiency": 4},
            {"skill_name": "SQL", "skill_type": "technical", "proficiency": 4},
            {"skill_name": "Git", "skill_type": "technical", "proficiency": 4},
            {"skill_name": "Machine Learning", "skill_type": "technical", "proficiency": 3},
            {"skill_name": "Statistics", "skill_type": "technical", "proficiency": 3},
            {"skill_name": "Data Visualization", "skill_type": "technical", "proficiency": 3},
            {"skill_name": "Communication", "skill_type": "soft", "proficiency": 4},
            {"skill_name": "Problem Solving", "skill_type": "soft", "proficiency": 5},
            {"skill_name": "Teamwork", "skill_type": "soft", "proficiency": 4},
        ]
        delete_student_skills(demo_id)
        save_student_skills(demo_id, demo_skills)

        from modules.skill_assessment import save_assessment
        save_assessment(demo_id, {
            "Python": 4.5, "SQL": 4.0, "Git": 4.0, "Machine Learning": 3.5,
            "Statistics": 3.0, "Data Visualization": 3.5, "Communication": 4.0,
            "Problem Solving": 5.0, "Teamwork": 4.0,
        })
        mark_step_complete(demo_id, 1)
        mark_step_complete(demo_id, 2)

        st.session_state.student_id = demo_id
        st.session_state.student_name = "Arjun Sharma"
        st.session_state.recommendations = []
        st.session_state.selected_career = "Data Analyst"
        queue_sound("success")
        st.success("🎉 Demo Profile Active! Steps 1 & 2 already verified — continue below anytime.")
        st.rerun()

# ── Active Session Status & Navigation ────────────────────────────
neon_divider()
if st.session_state.get("student_id"):
    sid_now = st.session_state["student_id"]
    jnow = get_journey_state(sid_now, current_step=1)
    nxt_now = jnow["next_step"]
    st.success(f"✅ **Active Student**: {html.escape(str(st.session_state.student_name))} (ID: #{sid_now}) · Next Recommended: **Step {nxt_now['step_num']}: {nxt_now['title']}**")
    render_journey_nav_buttons(current_step=1, student_id=sid_now, key_prefix="reg_foot")
else:
    st.warning("⚠️ No student profile active yet. Register above or load the Demo Profile to start your journey.")

render_futuristic_footer()
