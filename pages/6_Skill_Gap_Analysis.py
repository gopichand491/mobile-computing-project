"""
Page 6 – Skill Gap Analysis (Journey Step 5)
Compares student skills against career requirements to detect competent,
low-proficiency, and missing competencies, with Journey navigation.
"""

from collections import Counter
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
    render_journey_nav_buttons,
)
inject_premium_ui("gap_analysis")

from ml.recommendation_model import get_recommender
from modules.career_recommendation import save_recommendations
from modules.skill_assessment import get_assessment
from modules.skill_gap_analysis import gap_summary_table, priority_skills
from modules.student_journey import mark_step_complete
from modules.student_registration import get_student_by_id, get_student_skills

premium_header(
    "Skill Gap Analysis & Diagnosis",
    "Step 5 of your guided journey — pinpoint missing requirements and priority areas for growth.",
    "📉",
)

if not st.session_state.get("student_id"):
    render_journey_bar(current_step=5, student_id=None, show_nav_buttons=False)
    neon_divider()
    st.warning("⚠️ Please register or log in first (**Step 1: Registration**).")
    if st.button("⬅️ Go to Step 1: Registration", type="primary"):
        queue_sound("navigate")
        st.switch_page("pages/2_Registration.py")
    render_futuristic_footer()
    st.stop()

student_id = st.session_state.student_id
render_journey_bar(current_step=5, student_id=student_id, show_nav_buttons=False)
neon_divider()

student = get_student_by_id(student_id)
skills = get_student_skills(student_id)
assessment = get_assessment(student_id)

prof_dict = {}
for s in skills:
    prof_dict[s["skill_name"].lower()] = float(s.get("proficiency", 3))
for sname, sc in assessment.items():
    prof_dict[sname.lower()] = float(sc)

all_skill_names = list(set([s["skill_name"] for s in skills] + list(assessment.keys())))
recs = st.session_state.get("recommendations", [])
if not recs and all_skill_names:
    try:
        recommender = get_recommender()
        recs = recommender.recommend(
            all_skill_names,
            top_n=5,
            student_interests=student.get("interests", "") if student else "",
        )
        st.session_state["recommendations"] = recs
        save_recommendations(student_id, recs)
    except Exception:
        recs = []

if not recs:
    st.warning("⚠️ Please add skills and run Career Recommendations (**Step 4**) first.")
    render_journey_nav_buttons(current_step=5, student_id=student_id, key_prefix="gap_empty_foot", mark_current_on_continue=False)
    render_futuristic_footer()
    st.stop()

mark_step_complete(student_id, 5)

# ── Summary ───────────────────────────────────────────────────────
st.markdown("### 📊 Overall Competency Gap Matrix")
summary_df = gap_summary_table(recs)
st.dataframe(summary_df.style.background_gradient(subset=["Match %"], cmap="Blues"), use_container_width=True)

# ── Multi-Bar ─────────────────────────────────────────────────────
st.markdown("### 📊 Matching vs Missing Skills Distribution")
fig = go.Figure()
fig.add_trace(go.Bar(
    name="Matching", x=summary_df["Career"], y=summary_df["Matching Skills"],
    marker_color="#00F5D4", text=summary_df["Matching Skills"], textposition="outside",
))
fig.add_trace(go.Bar(
    name="Missing Gap", x=summary_df["Career"], y=summary_df["Missing Skills"],
    marker_color="#FF2E93", text=summary_df["Missing Skills"], textposition="outside",
))
fig.update_layout(
    barmode="group",
    xaxis=dict(color="#B8CBE6", tickangle=-15),
    yaxis=dict(title="Skill Count", color="#7B8FA8", gridcolor="rgba(255,255,255,0.06)"),
    paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    font=dict(color="#B8CBE6"),
    legend=dict(bgcolor="rgba(0,0,0,0)", bordercolor="rgba(255,255,255,0.06)"),
    height=340, margin=dict(l=20, r=20, t=20, b=80),
)
st.plotly_chart(fig, use_container_width=True)

# ── Priority Skills ──────────────────────────────────────────────
st.markdown("### 🏆 Highest Priority Skills to Learn")
st.caption("Skills missing most frequently across all recommended careers:")
missing_map = {r["career_title"]: r["missing_skills"] for r in recs}
priority = priority_skills(missing_map)

if priority:
    counter = Counter()
    for skl in missing_map.values():
        counter.update([s.strip().title() for s in skl])

    top_skills = [{"Skill": k, "Missing In": v} for k, v in counter.most_common(12)]
    pdf = pd.DataFrame(top_skills)

    fig2 = px.bar(
        pdf, x="Missing In", y="Skill", orientation="h",
        color="Missing In", color_continuous_scale=[[0, "#7B2FFF"], [1, "#FF2E93"]],
        title="Cross-Career Missing Skill Frequency",
    )
    fig2.update_layout(
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#B8CBE6"), height=380, coloraxis_showscale=False,
        margin=dict(l=20, r=20, t=40, b=20), yaxis=dict(autorange="reversed"),
    )
    st.plotly_chart(fig2, use_container_width=True)

# ── Deep-Dive ─────────────────────────────────────────────────────
neon_divider()
st.markdown("### 🔍 3-Tier Skill Analysis for Specific Career")

career_select = st.selectbox("Select target career:", [r["career_title"] for r in recs])
sel_rec = next(r for r in recs if r["career_title"] == career_select)
st.session_state["selected_career"] = career_select

competent_skills = []
low_prof_skills = []
for sk in sel_rec["matching_skills"]:
    score = prof_dict.get(sk.lower(), 3.0)
    if score >= 3.0:
        competent_skills.append((sk, score))
    else:
        low_prof_skills.append((sk, score))

missing_skills = sel_rec["missing_skills"]

c1, c2, c3 = st.columns(3)
with c1:
    st.markdown("#### 🟢 Competent (>= 3.0)")
    for sk, sc in competent_skills:
        st.markdown(f"✅ **{sk}** ({sc:.1f}/5)")
    if not competent_skills:
        st.write("None meeting >= 3.0")
with c2:
    st.markdown("#### 🟡 Low Proficiency (< 3.0)")
    for sk, sc in low_prof_skills:
        st.markdown(f"⚠️ **{sk}** ({sc:.1f}/5)")
    if not low_prof_skills:
        st.write("No low-proficiency skills.")
with c3:
    st.markdown("#### 🔴 Missing Skills")
    for sk in missing_skills:
        st.markdown(f"❌ **{sk}** (Not possessed)")
    if not missing_skills:
        st.success("Full coverage!")

fig3 = go.Figure(go.Pie(
    labels=["Competent (>=3)", "Low Proficiency (<3)", "Completely Missing"],
    values=[len(competent_skills), len(low_prof_skills), len(missing_skills)],
    hole=0.6,
    marker=dict(colors=["#00F5D4", "#FFD166", "#FF2E93"]),
    textfont=dict(color="#FFFFFF"),
))
fig3.update_layout(
    paper_bgcolor="rgba(0,0,0,0)", font=dict(color="#B8CBE6"),
    height=300, margin=dict(l=20, r=20, t=20, b=20),
    annotations=[dict(
        text=f"{sel_rec['match_pct']}%<br><span style='font-size:11px'>Match</span>",
        x=0.5, y=0.5, font_size=20, showarrow=False, font_color="#FFFFFF",
    )],
)
st.plotly_chart(fig3, use_container_width=True)

neon_divider()
render_journey_nav_buttons(current_step=5, student_id=student_id, key_prefix="gap_foot")
render_futuristic_footer()
