"""
Page 4 – Learner Profile (Journey Step 3)
Displays comprehensive student profile, interactive Plotly analytics,
inline profile & skill editing saved to SQLite, and Journey navigation.
"""

import html
import os
import sys
import plotly.graph_objects as go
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
    glass_card,
    inject_premium_ui,
    neon_divider,
    premium_header,
    queue_sound,
    render_futuristic_footer,
    render_journey_bar,
    render_journey_nav_buttons,
)
inject_premium_ui("profile")

from modules.learner_profile import build_profile
from modules.skill_assessment import get_assessment, get_proficiency_label
from modules.student_journey import mark_step_complete
from modules.student_registration import (
    delete_student_skills,
    get_student_by_id,
    get_student_skills,
    save_student_skills,
    update_student,
)

premium_header(
    "Comprehensive Learner Profile",
    "Step 3 of your guided journey — inspect analytics, fine-tune skills & edit profile details.",
    "👤",
)

if not st.session_state.get("student_id"):
    render_journey_bar(current_step=3, student_id=None, show_nav_buttons=False)
    neon_divider()
    st.warning("⚠️ Please register or log in first (**Step 1: Registration**).")
    if st.button("⬅️ Go to Step 1: Registration", type="primary"):
        queue_sound("navigate")
        st.switch_page("pages/2_Registration.py")
    render_futuristic_footer()
    st.stop()

student_id = st.session_state.student_id
student = get_student_by_id(student_id)
if not student:
    st.error("Student profile not found. Please log in again.")
    st.stop()

# Celebrate transition after completing Step 2: Skill Assessment
just_ass = st.session_state.pop("just_assessed", None)
if just_ass:
    st.balloons()
    if just_ass.get("mode") == "Diagnostic Quiz":
        st.success(
            f"🏆 **Skill Assessment Complete!** Quiz Score: **{just_ass['correct']}/{just_ass['total']} ({just_ass['pct']}%)** · "
            f"**{just_ass['count']} skills** synced to your Learner Profile below."
        )
        with st.expander("🔍 Review Quiz Answers & Explanations", expanded=False):
            for item in just_ass.get("breakdown", []):
                if item["correct"]:
                    st.markdown(f"✅ **{item['skill']}**: Correct! {item['explanation']}")
                else:
                    st.markdown(f"❌ **{item['skill']}**: Selected *{item['user']}* | Correct: **{item['expected']}** — *{item['explanation']}*")
    else:
        st.success(f"🏆 **Domain Matrix Saved!** **{just_ass.get('count', 0)} skills** synced to your Learner Profile.")

render_journey_bar(current_step=3, student_id=student_id, show_nav_buttons=False)
neon_divider()

skills = get_student_skills(student_id)
assessment = get_assessment(student_id)
profile = build_profile(student, skills, assessment)

# ── Profile Header Metrics ────────────────────────────────────────
col1, col2, col3, col4 = st.columns(4)
with col1:
    st.metric("🎯 Total Skills", profile["skill_count"])
with col2:
    st.metric("⭐ Avg Proficiency", f"{profile['avg_proficiency']:.1f} / 5.0")
with col3:
    st.metric("💪 Strengths", len(profile["strong_skills"]))
with col4:
    st.metric("📚 Growth Areas", len(profile["weak_skills"]))

st.markdown("<br>", unsafe_allow_html=True)

# ── Student Card ──────────────────────────────────────────────────
glass_card(f"""
    <h2 style="color:white !important; margin:0; font-size:1.5rem;">👤 {html.escape(student['name'])}</h2>
    <p style="color:#B8CBE6 !important; margin:0.4rem 0; font-size:0.92rem;">
        🎓 <b style="color:#00D4FF;">{html.escape(student.get('education_level', 'B.Tech'))}</b> &nbsp;|&nbsp;
        📖 <b style="color:#FFFFFF;">{html.escape(student.get('degree', 'Engineering'))}</b> &nbsp;|&nbsp;
        🏛️ <b style="color:#B8CBE6;">{html.escape(student.get('department', 'Engineering'))}</b> &nbsp;|&nbsp;
        📅 <b style="color:#00F5D4;">{html.escape(student.get('year_of_study', '3rd Year'))}</b>
    </p>
    <p style="color:#8BA0BD !important; margin:0.3rem 0; font-size:0.88rem;">
        🎯 <b style="color:#00D4FF;">Interests:</b> {html.escape(student.get('interests') or 'General Technology')}
    </p>
""")

tab1, tab2, tab3, tab4 = st.tabs([
    "📊 Interactive Analytics",
    "🛠️ Technical Skills",
    "🤝 Soft Skills",
    "✏️ Edit Profile & Skills",
])

# ── Tab 1: Charts ─────────────────────────────────────────────────
with tab1:
    all_scores = profile["all_skill_scores"]
    if not all_scores:
        st.info("Complete the Skill Assessment (Step 2) to visualize your competency radar.")
    else:
        col1, col2 = st.columns(2)
        with col1:
            st.markdown("#### 🕸️ Competency Radar")
            categories = list(all_scores.keys())[:12]
            values = [all_scores[c] for c in categories]
            fig = go.Figure()
            fig.add_trace(go.Scatterpolar(
                r=values + [values[0]],
                theta=categories + [categories[0]],
                fill="toself",
                fillcolor="rgba(0,212,255,0.16)",
                line=dict(color="#00D4FF", width=2.5),
            ))
            fig.update_layout(
                polar=dict(
                    radialaxis=dict(visible=True, range=[0, 5], gridcolor="rgba(255,255,255,0.08)", color="#7B8FA8"),
                    angularaxis=dict(gridcolor="rgba(255,255,255,0.08)", color="#B8CBE6"),
                    bgcolor="rgba(0,0,0,0)",
                ),
                paper_bgcolor="rgba(0,0,0,0)",
                font=dict(color="#B8CBE6"),
                showlegend=False, height=380,
                margin=dict(l=40, r=40, t=20, b=20),
            )
            st.plotly_chart(fig, use_container_width=True)

        with col2:
            st.markdown("#### 📊 Top Skills")
            sorted_skills = sorted(all_scores.items(), key=lambda x: -x[1])[:10]
            names = [s[0] for s in sorted_skills]
            vals = [s[1] for s in sorted_skills]
            colors = ["#00F5D4" if v >= 4 else "#00D4FF" if v >= 3 else "#FFD166" if v >= 2 else "#FF2E93" for v in vals]
            fig2 = go.Figure(go.Bar(
                x=vals, y=names, orientation="h",
                marker_color=colors,
                text=[f"{v:.1f}/5" for v in vals],
                textposition="outside",
            ))
            fig2.update_layout(
                xaxis=dict(range=[0, 6], color="#7B8FA8", gridcolor="rgba(255,255,255,0.06)"),
                yaxis=dict(color="#B8CBE6", autorange="reversed"),
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                font=dict(color="#B8CBE6"),
                height=380, margin=dict(l=10, r=60, t=20, b=20),
                showlegend=False,
            )
            st.plotly_chart(fig2, use_container_width=True)

        st.markdown("#### 🥧 Proficiency Tier Distribution")
        buckets = {"Expert (5)": 0, "Advanced (4)": 0, "Intermediate (3)": 0, "Beginner (2)": 0, "Novice (1)": 0}
        for v in all_scores.values():
            if v >= 4.5: buckets["Expert (5)"] += 1
            elif v >= 3.5: buckets["Advanced (4)"] += 1
            elif v >= 2.5: buckets["Intermediate (3)"] += 1
            elif v >= 1.5: buckets["Beginner (2)"] += 1
            else: buckets["Novice (1)"] += 1

        fig3 = go.Figure(go.Pie(
            labels=list(buckets.keys()),
            values=list(buckets.values()),
            hole=0.48,
            marker=dict(colors=["#00F5D4", "#00D4FF", "#FFD166", "#FF2E93", "#7B8FA8"]),
        ))
        fig3.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",
            font=dict(color="#B8CBE6"),
            height=300, margin=dict(l=20, r=20, t=20, b=20),
        )
        st.plotly_chart(fig3, use_container_width=True)

# ── Tab 2: Technical Skills ───────────────────────────────────────
with tab2:
    tech = profile["technical_skills"]
    if not tech:
        st.info("No technical skills registered yet.")
    else:
        for skill in sorted(tech, key=lambda x: -x["proficiency"]):
            pct = skill["proficiency"] / 5.0
            label = get_proficiency_label(skill["proficiency"])
            c_badge = "🟢" if skill["proficiency"] >= 4 else "🔵" if skill["proficiency"] >= 3 else "🟡"
            st.markdown(f"{c_badge} **{skill['skill_name']}** — Level {skill['proficiency']}/5 ({label})")
            st.progress(pct)

# ── Tab 3: Soft Skills ────────────────────────────────────────────
with tab3:
    soft = profile["soft_skills"]
    if not soft:
        st.info("No soft skills registered yet.")
    else:
        for skill in sorted(soft, key=lambda x: -x["proficiency"]):
            pct = skill["proficiency"] / 5.0
            label = get_proficiency_label(skill["proficiency"])
            c_badge = "🟢" if skill["proficiency"] >= 4 else "🔵" if skill["proficiency"] >= 3 else "🟡"
            st.markdown(f"{c_badge} **{skill['skill_name']}** — Level {skill['proficiency']}/5 ({label})")
            st.progress(pct)

# ── Tab 4: Inline Profile & Skills Editor ─────────────────────────
with tab4:
    st.markdown("### ✏️ Update Academic Profile & Competencies")
    edu_opts = [
        "B.Tech (Pursuing)", "B.Tech (Completed)", "M.Tech (Pursuing)",
        "M.Tech (Completed)", "BCA", "MCA", "B.Sc", "M.Sc", "Diploma", "Other",
    ]
    dept_opts = [
        "Computer Science & Engineering", "Information Technology",
        "Electronics & Communication", "Electrical Engineering",
        "Mechanical Engineering", "Civil Engineering",
        "Data Science", "Artificial Intelligence & ML",
        "Biotechnology", "Chemical Engineering", "Other",
    ]
    yr_opts = ["1st Year", "2nd Year", "3rd Year", "4th Year", "Graduated"]
    int_opts = [
        "Software Development", "Data Science & Analytics", "Machine Learning & AI",
        "Web Development", "Mobile App Development", "Cybersecurity",
        "Cloud Computing", "DevOps & Automation", "Database Administration",
        "UI/UX Design", "Networking", "Embedded Systems & IoT",
        "Business Analysis", "Project Management", "Research & Academia",
    ]

    cur_edu = student.get("education_level") or edu_opts[0]
    cur_dept = student.get("department") or dept_opts[0]
    cur_yr = student.get("year_of_study") or yr_opts[2]
    cur_interests = [i.strip() for i in str(student.get("interests") or "").split(",") if i.strip() in int_opts]

    tech_lines = "\n".join(f"{s['skill_name']}, {s['proficiency']}" for s in profile["technical_skills"]) or "Python, 4"
    soft_lines = "\n".join(f"{s['skill_name']}, {s['proficiency']}" for s in profile["soft_skills"]) or "Communication, 4"

    with st.form("edit_profile_form"):
        ec1, ec2 = st.columns(2)
        with ec1:
            ed_name = st.text_input("Full Name", value=student.get("name", ""))
            ed_edu = st.selectbox("Education Level", edu_opts, index=edu_opts.index(cur_edu) if cur_edu in edu_opts else 0)
            ed_yr = st.selectbox("Year of Study", yr_opts, index=yr_opts.index(cur_yr) if cur_yr in yr_opts else 0)
        with ec2:
            ed_deg = st.text_input("Degree / Branch", value=student.get("degree", ""))
            ed_dept = st.selectbox("Department", dept_opts, index=dept_opts.index(cur_dept) if cur_dept in dept_opts else 0)
            ed_int = st.multiselect("Career Interests", int_opts, default=cur_interests, max_selections=5)

        sc1, sc2 = st.columns(2)
        with sc1:
            ed_tech = st.text_area("Technical Skills (`Skill, 1-5`)", value=tech_lines, height=120)
        with sc2:
            ed_soft = st.text_area("Soft Skills (`Skill, 1-5`)", value=soft_lines, height=120)

        save_prof = st.form_submit_button("💾 Save Profile Changes", use_container_width=True)

    if save_prof:
        if len(ed_name.strip()) < 2:
            queue_sound("error")
            st.error("Name must be at least 2 characters.")
        else:
            update_student(
                student_id,
                name=ed_name.strip(),
                education_level=ed_edu,
                degree=ed_deg.strip(),
                department=ed_dept,
                year_of_study=ed_yr,
                interests=", ".join(ed_int) if ed_int else student.get("interests", ""),
            )
            new_skills = []
            for raw, stype in [(ed_tech, "technical"), (ed_soft, "soft")]:
                for line in raw.strip().splitlines():
                    if not line.strip():
                        continue
                    parts = [p.strip() for p in line.split(",")]
                    sk = parts[0]
                    try:
                        pr = max(1, min(5, int(parts[1]))) if len(parts) > 1 else 3
                    except ValueError:
                        pr = 3
                    if sk:
                        new_skills.append({"skill_name": sk, "skill_type": stype, "proficiency": pr})
            if new_skills:
                delete_student_skills(student_id)
                save_student_skills(student_id, new_skills)

            mark_step_complete(student_id, 3)
            st.session_state["student_name"] = ed_name.strip()
            st.session_state["recommendations"] = []
            queue_sound("success")
            st.success("✅ Profile & skills updated in SQLite!")
            st.rerun()

# ── Sequential Navigation Footer ──────────────────────────────────
neon_divider()
mark_step_complete(student_id, 3)
render_journey_nav_buttons(current_step=3, student_id=student_id, key_prefix="prof_foot")
render_futuristic_footer()
