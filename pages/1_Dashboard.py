"""
Page 1 – Interactive Career Intelligence Command Center (Dashboard)
Displays animated welcome hero, readiness gauge, KPI telemetry, skills overview,
ML career recommendation cards, learning progress charts, recent achievements,
and quick navigation across the 8-step student journey and Advanced AI suite.
"""

import html
import os
import sys
import pandas as pd
import plotly.express as px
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
    inject_premium_ui,
    neon_divider,
    premium_header,
    queue_sound,
    render_futuristic_footer,
    render_journey_bar,
)
inject_premium_ui("dashboard")

from database.db_connection import execute_query
from ml.data_preprocessing import load_or_create_processed_data
from ml.recommendation_model import get_recommender
from modules.learning_pathway import get_learning_path, get_pathway, save_pathway
from modules.progress_tracking import get_overall_progress, get_progress, mark_topic_complete
from modules.skill_assessment import get_assessment
from modules.student_journey import get_journey_state, get_student_achievements, mark_step_complete
from modules.student_registration import get_student_by_id, get_student_skills

premium_header(
    "Career Intelligence Command Center",
    "Animated career readiness telemetry, skill analytics, ML matches, learning roadmaps & achievements.",
    "📊",
)
neon_divider()

student_id = st.session_state.get("student_id")
career_df, data_source = load_or_create_processed_data()

# ══════════════════════════════════════════════════════════════════════════════
# GUEST VIEW (LOGGED OUT)
# ══════════════════════════════════════════════════════════════════════════════
if not student_id:
    st.markdown("""
    <div class="sm-hero-card" style="margin-bottom:1.4rem;">
        <span style="display:inline-block;padding:3px 10px;border-radius:999px;background:rgba(0,212,255,0.16);
                     color:#00D4FF;font-size:0.75rem;font-weight:700;letter-spacing:0.06em;">
            🚀 WELCOME TO SKILLMATCH AI
        </span>
        <h2 style="color:#FFFFFF !important; margin:0.5rem 0 0.4rem 0;">Unlock Your Personalized Career Command Center</h2>
        <p style="color:#B8CBE6 !important; margin:0; font-size:0.94rem; line-height:1.55;">
            Register your profile or load the 1-click demo account to unlock live readiness scoring,
            8-step sequential journey tracking, O*NET ML career recommendations, and AI Career tools.
        </p>
    </div>
    """, unsafe_allow_html=True)

    c_demo, c_reg, c_login = st.columns([1.5, 1, 1])
    with c_demo:
        if st.button("⚡ Quick Load Demo Profile (Arjun Sharma)", type="primary", use_container_width=True):
            from modules.student_registration import create_student, delete_student_skills, save_student_skills
            from modules.skill_assessment import save_assessment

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
                {"skill_name": "Communication", "skill_type": "soft", "proficiency": 4},
                {"skill_name": "Problem Solving", "skill_type": "soft", "proficiency": 5},
                {"skill_name": "Teamwork", "skill_type": "soft", "proficiency": 4},
            ]
            delete_student_skills(demo_id)
            save_student_skills(demo_id, demo_skills)
            save_assessment(demo_id, {
                "Python": 4.5, "SQL": 4.0, "Git": 4.0, "Machine Learning": 3.5,
                "Statistics": 3.0, "Communication": 4.0, "Problem Solving": 5.0, "Teamwork": 4.0,
            })
            mark_step_complete(demo_id, 1)
            mark_step_complete(demo_id, 2)
            st.session_state.student_id = demo_id
            st.session_state.student_name = "Arjun Sharma"
            st.session_state.recommendations = []
            st.session_state.selected_career = "Data Analyst"
            queue_sound("success")
            st.rerun()

    with c_reg:
        if st.button("📝 Start Step 1: Register", use_container_width=True):
            queue_sound("navigate")
            st.switch_page("pages/2_Registration.py")
    with c_login:
        if st.button("🔑 Existing Student Login", use_container_width=True):
            queue_sound("navigate")
            st.switch_page("pages/2_Registration.py")

    st.markdown("<br>", unsafe_allow_html=True)
    st_res = execute_query("SELECT COUNT(*) as cnt FROM students", fetch="one")
    registered_students = st_res["cnt"] if st_res else 0
    g1, g2, g3, g4 = st.columns(4)
    with g1:
        st.metric("🎯 Occupational Profiles", f"{len(career_df)}" if career_df is not None else "60+", "O*NET Standard")
    with g2:
        st.metric("📂 Career Domains", f"{career_df['category'].nunique()}" if career_df is not None else "7", "Categories")
    with g3:
        st.metric("👥 Registered Students", str(registered_students), "In SQLite")
    with g4:
        st.metric("🤖 ML + AI Stack", "TF-IDF + Gemini", "Interactive Engine")

    render_futuristic_footer()
    st.stop()


# ══════════════════════════════════════════════════════════════════════════════
# AUTHENTICATED DASHBOARD
# ══════════════════════════════════════════════════════════════════════════════
student = get_student_by_id(student_id)
if not student:
    st.error("Student profile not found in database. Please log in again.")
    st.session_state.student_id = None
    st.stop()

student_name = student["name"]
st.session_state.student_name = student_name

skills = get_student_skills(student_id)
tech_skills = [s for s in skills if s.get("skill_type") == "technical"]
soft_skills = [s for s in skills if s.get("skill_type") == "soft"]
assessment = get_assessment(student_id)
all_skill_names = list(set([s["skill_name"] for s in skills] + list(assessment.keys())))

recs = st.session_state.get("recommendations", [])
if not recs and all_skill_names:
    try:
        recommender = get_recommender()
        recs = recommender.recommend(
            all_skill_names,
            top_n=5,
            student_interests=student.get("interests", ""),
        )
        st.session_state["recommendations"] = recs
    except Exception:
        recs = []

top_career = recs[0]["career_title"] if recs else "Data Analyst"
top_match_pct = recs[0]["match_pct"] if recs else 70.0
target_career = st.session_state.get("selected_career") or top_career
st.session_state["selected_career"] = target_career

pathway = get_pathway(student_id, target_career)
if not pathway:
    target_rec = next((r for r in recs if r["career_title"].lower() == target_career.lower()), None)
    missing_for_target = target_rec.get("missing_skills", []) if target_rec else []
    pathway = get_learning_path(target_career, missing_for_target)
    save_pathway(student_id, target_career, pathway)

status_map = get_progress(student_id, target_career)
overall_progress = get_overall_progress(student_id)
target_stat = next(
    (o for o in overall_progress if o["career_title"].strip().lower() == target_career.strip().lower()),
    None,
)
total_topics = target_stat["total_topics"] if target_stat else len(pathway)
completed_topics = target_stat["completed_topics"] if target_stat else sum(1 for v in status_map.values() if v)
progress_pct = target_stat["progress_pct"] if target_stat else (round(completed_topics / total_topics * 100, 1) if total_topics else 0.0)
progress_data = {
    "total_topics": total_topics,
    "completed_topics": completed_topics,
    "progress_pct": progress_pct,
    "status_map": status_map,
}

avg_assess_score = (sum(assessment.values()) / len(assessment)) if assessment else 3.0
assess_pct = (avg_assess_score / 5.0) * 100.0
career_readiness_score = round((0.45 * top_match_pct) + (0.35 * progress_pct) + (0.20 * assess_pct), 1)

if career_readiness_score >= 80:
    readiness_badge, readiness_color = "🌟 Highly Market-Ready", "#00F5D4"
elif career_readiness_score >= 60:
    readiness_badge, readiness_color = "🚀 Job Ready / Advancing", "#00D4FF"
elif career_readiness_score >= 40:
    readiness_badge, readiness_color = "📈 Core Developing", "#FFD166"
else:
    readiness_badge, readiness_color = "🌱 Foundational Phase", "#FF2E93"

jstate = get_journey_state(student_id)
nxt_step = jstate["next_step"]
safe_name = html.escape(student_name)
interests_str = html.escape(student.get("interests") or "Technology & Software Development")

# ── ANIMATED HERO + READINESS SCORE PANEL ────────────────────────────────────
h_left, h_right = st.columns([2.2, 1.0])
with h_left:
    st.markdown(f"""
    <div class="sm-hero-card" style="height:100%;">
        <span style="display:inline-block;padding:3px 10px;border-radius:999px;
                     background:rgba(0,245,212,0.14);color:#00F5D4;border:1px solid rgba(0,245,212,0.35);
                     font-size:0.74rem;font-weight:700;letter-spacing:0.05em;">
            👋 PERSONALIZED WORKSPACE · {jstate['completed_count']}/8 STEPS DONE
        </span>
        <h2 style="color:#FFFFFF !important; margin:0.55rem 0 0.3rem 0; font-size:1.75rem;">
            Hello, {safe_name}! Ready for your next breakthrough?
        </h2>
        <p style="color:#B8CBE6 !important; margin:0 0 0.7rem 0; font-size:0.9rem;">
            🎓 <b>{html.escape(student.get('education_level', 'B.Tech'))}</b> &nbsp;|&nbsp;
            🏛️ <b>{html.escape(student.get('department', 'Engineering'))}</b> &nbsp;|&nbsp;
            📅 <b>{html.escape(student.get('year_of_study', '3rd Year'))}</b>
        </p>
        <p style="color:#8BA0BD !important; margin:0 0 0.85rem 0; font-size:0.84rem;">
            🎯 <b>Interests:</b> {interests_str}
        </p>
        <div style="display:flex; gap:10px; flex-wrap:wrap;">
            <span style="background:rgba(0,212,255,0.14); color:#00D4FF; border:1px solid rgba(0,212,255,0.34);
                         padding:4px 12px; border-radius:14px; font-size:0.8rem; font-weight:700;">
                Target Career: {html.escape(target_career)}
            </span>
            <span style="background:rgba(255,46,147,0.12); color:{readiness_color}; border:1px solid rgba(255,46,147,0.3);
                         padding:4px 12px; border-radius:14px; font-size:0.8rem; font-weight:700;">
                {readiness_badge}
            </span>
        </div>
    </div>
    """, unsafe_allow_html=True)

with h_right:
    fig_gauge = go.Figure(go.Indicator(
        mode="gauge+number",
        value=career_readiness_score,
        number={"suffix": "%", "font": {"size": 32, "color": "#FFFFFF", "family": "Orbitron"}},
        title={"text": "Career Readiness", "font": {"size": 14, "color": "#00D4FF"}},
        gauge={
            "axis": {"range": [0, 100], "tickcolor": "#7B8FA8"},
            "bar": {"color": "#00F5D4"},
            "bgcolor": "rgba(255,255,255,0.04)",
            "bordercolor": "rgba(0,212,255,0.25)",
            "steps": [
                {"range": [0, 40], "color": "rgba(255,46,147,0.18)"},
                {"range": [40, 70], "color": "rgba(123,47,255,0.20)"},
                {"range": [70, 100], "color": "rgba(0,245,212,0.18)"},
            ],
        },
    ))
    fig_gauge.update_layout(
        paper_bgcolor="rgba(12,22,48,0.55)",
        font=dict(color="#B8CBE6"),
        height=230,
        margin=dict(l=18, r=18, t=42, b=10),
    )
    st.plotly_chart(fig_gauge, use_container_width=True)

# ── ANIMATED KPI METRIC CARDS ────────────────────────────────────────────────
m1, m2, m3, m4, m5 = st.columns(5)
with m1:
    st.metric("👤 Academic Status", student.get("year_of_study", "3rd Year"), student.get("degree", "B.Tech"))
with m2:
    st.metric("🛠️ Skills Overview", f"{len(skills)} Total", f"{len(tech_skills)} Tech • {len(soft_skills)} Soft")
with m3:
    st.metric("🎯 Top ML Match", top_career[:16] + ("..." if len(top_career) > 16 else ""), f"{top_match_pct}% Match")
with m4:
    st.metric("📚 Pathway Topics", f"{completed_topics}/{total_topics} Done", f"{progress_pct}%")
with m5:
    st.metric("🚀 Journey Step", f"{jstate['completed_count']}/8 Done", f"Next: {nxt_step['short_title']}")

st.markdown("<br>", unsafe_allow_html=True)

# ── 8-STEP JOURNEY TRACKER + RESUME CTA ──────────────────────────────────────
render_journey_bar(current_step=nxt_step["step_num"], student_id=student_id, show_nav_buttons=False)
if st.button(f"▶️ Continue Journey at Step {nxt_step['step_num']}: {nxt_step['title']} →", type="primary", use_container_width=True):
    queue_sound("navigate")
    st.switch_page(nxt_step["page"])

neon_divider()

# ── QUICK NAVIGATION GRID ────────────────────────────────────────────────────
st.markdown("### ⚡ Quick Launch Navigation")
qn1, qn2, qn3, qn4, qn5, qn6 = st.columns(6)
quick_links = [
    (qn1, "📊 Skill Quiz", "pages/3_Skill_Assessment.py"),
    (qn2, "🎯 Top Careers", "pages/5_Career_Recommendations.py"),
    (qn3, "🗺️ Learning Path", "pages/8_Learning_Pathway.py"),
    (qn4, "📄 PDF Report", "pages/10_Career_Report.py"),
    (qn5, "💼 Resume ATS", "pages/14_AI_Resume_Builder.py"),
    (qn6, "🎙️ Voice AI", "pages/17_AI_Voice_Assistant.py"),
]
for idx, (col, lbl, pg) in enumerate(quick_links):
    with col:
        if st.button(lbl, key=f"dash_qn_{idx}", use_container_width=True):
            queue_sound("navigate")
            st.switch_page(pg)

neon_divider()

# ── CAREER RECOMMENDATION CARDS ──────────────────────────────────────────────
st.markdown("### 🎯 Top Career Recommendation Cards")
if recs:
    rec_cols = st.columns(min(3, len(recs)))
    for i, rec in enumerate(recs[:3]):
        accent = "#00F5D4" if rec["match_pct"] >= 65 else "#00D4FF" if rec["match_pct"] >= 45 else "#FFD166"
        with rec_cols[i]:
            st.markdown(f"""
            <div class="career-card" style="min-height:190px;">
                <div style="display:flex;justify-content:space-between;align-items:center;">
                    <span style="color:#00D4FF;font-size:0.75rem;font-weight:700;">RANK #{i+1}</span>
                    <span style="color:{accent};font-size:1.35rem;font-weight:800;">{rec['match_pct']}%</span>
                </div>
                <h4 style="color:#FFFFFF;margin:0.35rem 0;font-size:1.06rem;">{html.escape(rec['career_title'])}</h4>
                <p style="color:#8BA0BD;font-size:0.8rem;margin:0 0 0.5rem 0;">📂 {html.escape(rec.get('category', 'Tech'))}</p>
                <p style="color:#00F5D4;font-size:0.78rem;margin:0;">✓ Matched: {len(rec.get('matching_skills', []))} &nbsp;|&nbsp;
                   <span style="color:#FF2E93;">! Gaps: {len(rec.get('missing_skills', []))}</span></p>
            </div>
            """, unsafe_allow_html=True)
            st.progress(min(1.0, max(0.0, rec["match_pct"] / 100.0)))
            if st.button(f"🗺️ Open {rec['career_title'][:16]}", key=f"dash_rec_open_{i}", use_container_width=True):
                st.session_state["selected_career"] = rec["career_title"]
                queue_sound("navigate")
                st.switch_page("pages/8_Learning_Pathway.py")
else:
    st.info("Complete the Skill Assessment and run Career Recommendations to see live matches.")

neon_divider()

# ── ANALYTICS TABS ───────────────────────────────────────────────────────────
tab_charts, tab_gaps, tab_pathway, tab_achieve = st.tabs([
    "📈 Skills & Career Charts",
    "📉 Live Skill Gap Diagnosis",
    "🗺️ Learning Pathway Progress",
    "🏆 Achievements & Next Steps",
])

with tab_charts:
    col_chart1, col_chart2 = st.columns(2)
    with col_chart1:
        st.markdown("#### 🏆 Recommended Career Match %")
        if recs:
            rec_df = pd.DataFrame(recs[:5])
            fig_bar = px.bar(
                rec_df, x="match_pct", y="career_title", orientation="h",
                text="match_pct", color="match_pct",
                color_continuous_scale=[[0, "#7B2FFF"], [0.5, "#00D4FF"], [1, "#00F5D4"]],
            )
            fig_bar.update_layout(
                paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                font=dict(color="#B8CBE6"), height=320,
                xaxis=dict(title="Match %", range=[0, 105], gridcolor="rgba(255,255,255,0.06)"),
                yaxis=dict(title="", autorange="reversed"),
                coloraxis_showscale=False, margin=dict(l=10, r=20, t=10, b=30),
            )
            fig_bar.update_traces(texttemplate="%{text:.1f}%", textposition="outside")
            st.plotly_chart(fig_bar, use_container_width=True)
        else:
            st.info("Run Career Recommendations to visualize matches.")

    with col_chart2:
        st.markdown("#### 📊 Learning Pathway Completion")
        fig_pie = go.Figure(data=[go.Pie(
            labels=["Completed Topics", "Pending Topics"],
            values=[completed_topics, max(0, total_topics - completed_topics)],
            hole=0.65,
            marker=dict(colors=["#00F5D4", "rgba(255,255,255,0.1)"]),
            textinfo="value",
        )])
        fig_pie.update_layout(
            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
            font=dict(color="#B8CBE6"), height=320,
            legend=dict(orientation="h", yanchor="bottom", y=-0.15, xanchor="center", x=0.5),
            margin=dict(l=10, r=10, t=10, b=10),
            annotations=[dict(text=f"<b>{progress_pct}%</b><br>Done", x=0.5, y=0.5, font_size=18, font_color="#00F5D4", showarrow=False)],
        )
        st.plotly_chart(fig_pie, use_container_width=True)

    if assessment:
        st.markdown("#### 🧠 Assessed Competency Overview")
        assess_items = sorted(assessment.items(), key=lambda x: x[1], reverse=True)[:8]
        as_df = pd.DataFrame({"Skill": [k for k, _ in assess_items], "Score": [v for _, v in assess_items]})
        fig_as = px.bar(
            as_df, x="Score", y="Skill", orientation="h", text="Score", color="Score",
            color_continuous_scale=[[0, "#FF2E93"], [0.5, "#00D4FF"], [1, "#00F5D4"]],
            range_x=[0, 5.5],
        )
        fig_as.update_layout(
            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
            font=dict(color="#B8CBE6"), height=280,
            xaxis=dict(title="Proficiency Rating (1 - 5)", gridcolor="rgba(255,255,255,0.06)"),
            yaxis=dict(title="", autorange="reversed"),
            coloraxis_showscale=False, margin=dict(l=10, r=20, t=10, b=30),
        )
        fig_as.update_traces(texttemplate="%{text:.1f}/5", textposition="outside")
        st.plotly_chart(fig_as, use_container_width=True)

with tab_gaps:
    st.markdown(f"### 📉 Skill Gap Diagnosis for **{target_career}**")
    matching_skills, missing_skills = [], []
    if career_df is not None:
        match_row = career_df[career_df["career_title"].str.strip().str.lower() == target_career.strip().lower()]
        if not match_row.empty:
            req_list = [s.strip() for s in str(match_row.iloc[0]["skills_list"]).split(",") if s.strip()]
            student_skill_set = {s.lower() for s in all_skill_names}
            matching_skills = [s for s in req_list if s.lower() in student_skill_set]
            missing_skills = [s for s in req_list if s.lower() not in student_skill_set]

    c_match, c_missing = st.columns(2)
    with c_match:
        st.markdown("#### ✅ Matching Competencies")
        for s in matching_skills or []:
            st.markdown(f"🟢 **{s}** — Validated in your profile")
        if not matching_skills:
            st.info("No direct skill matches yet.")
    with c_missing:
        st.markdown("#### ❌ Missing Skill Gaps")
        for s in missing_skills or []:
            st.markdown(f"🔴 **{s}** — Priority competency to learn")
        if not missing_skills:
            st.success("🎉 You possess all primary prerequisites!")

    if st.button("📉 Open Full Skill Gap Analysis →", use_container_width=True):
        queue_sound("navigate")
        st.switch_page("pages/6_Skill_Gap_Analysis.py")

with tab_pathway:
    st.markdown(f"### 🗺️ Target Learning Pathway: **{target_career}**")
    st.caption(f"Progress: {completed_topics} of {total_topics} topics completed ({progress_pct}%)")
    st.progress(progress_pct / 100.0)

    if pathway:
        for step in pathway:
            topic_name = step.get("topic", "")
            step_num = step.get("step_number", step.get("step", 1))
            level = step.get("level", "Beginner")
            is_done = progress_data["status_map"].get(topic_name, False)
            level_color = "#00F5D4" if level == "Beginner" else "#00D4FF" if level == "Intermediate" else "#FF2E93"
            status_icon = "✅" if is_done else "⏳"

            c_check, c_body = st.columns([1, 8])
            with c_check:
                new_done = st.checkbox(
                    "Done", value=is_done, key=f"dash_topic_{step_num}_{topic_name}", label_visibility="collapsed"
                )
                if new_done != is_done:
                    mark_topic_complete(student_id, target_career, topic_name, new_done)
                    queue_sound("achievement" if new_done else "click")
                    st.rerun()
            with c_body:
                st.markdown(f"""
                <div style="background:rgba(255,255,255,0.03); border:1px solid rgba(255,255,255,0.08);
                            border-radius:10px; padding:0.5rem 0.85rem; margin-bottom:0.4rem;">
                    <span style="color:{level_color}; font-weight:700; font-size:0.74rem; text-transform:uppercase;">[{html.escape(level)}]</span>
                    <span style="color:white; font-weight:600; margin-left:6px; font-size:0.92rem;">{status_icon} Step {step_num}: {html.escape(topic_name)}</span>
                    <p style="color:#8BA0BD; margin:0.2rem 0 0 0; font-size:0.8rem;">{html.escape(step.get('description', ''))}</p>
                </div>
                """, unsafe_allow_html=True)

    if st.button("🗺️ Manage Full Learning Pathway →", use_container_width=True):
        queue_sound("navigate")
        st.switch_page("pages/8_Learning_Pathway.py")

with tab_achieve:
    st.markdown("### 🏆 Recent Achievements & Readiness Summary")
    badges = get_student_achievements(student_id)
    if badges:
        cols = st.columns(min(4, len(badges)))
        for idx, badge in enumerate(badges):
            cls = "unlocked" if badge["unlocked"] else "locked"
            st_lbl = "✅ UNLOCKED" if badge["unlocked"] else "🔒 LOCKED"
            with cols[idx % len(cols)]:
                st.markdown(f"""
                <div class="sm-badge-card {cls}" style="margin-bottom:0.75rem;">
                    <div style="display:flex;justify-content:space-between;align-items:center;">
                        <span style="font-size:1.7rem;">{badge['icon']}</span>
                        <span style="font-size:0.68rem;font-weight:700;color:{badge['color']};">{st_lbl}</span>
                    </div>
                    <p style="color:#FFFFFF;font-weight:700;margin:0.35rem 0 0.1rem 0;font-size:0.92rem;">{html.escape(badge['title'])}</p>
                    <p style="color:#8BA0BD;margin:0;font-size:0.78rem;">{html.escape(badge['desc'])}</p>
                </div>
                """, unsafe_allow_html=True)

    c_b1, c_b2, c_b3 = st.columns(3)
    with c_b1:
        if st.button("📄 Download Career Report (PDF)", key="dash_bot_pdf", use_container_width=True):
            queue_sound("navigate")
            st.switch_page("pages/10_Career_Report.py")
    with c_b2:
        if st.button("🤖 Ask AI Career Mentor", key="dash_bot_ai", use_container_width=True):
            queue_sound("navigate")
            st.switch_page("pages/13_AI_Career_Assistant.py")
    with c_b3:
        if st.button("🔮 Open Career Prediction Hub", key="dash_bot_pred", use_container_width=True):
            queue_sound("navigate")
            st.switch_page("pages/18_AI_Career_Prediction.py")

render_futuristic_footer()
