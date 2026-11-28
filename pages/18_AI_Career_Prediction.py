"""
SkillMatch – Page 18: AI Career Prediction & Skill Gap Analysis Hub
Combines SQLite student education/interests/skills/assessments, Scikit-learn TF-IDF
career matching across 60+ roles, multi-dimensional readiness scoring, Gemini AI insights,
and 4-stage personalized learning roadmaps that sync directly to Learning Pathway.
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
inject_premium_ui("prediction")

from modules.student_registration import get_student_by_id, get_student_skills
from modules.learning_pathway import save_pathway
from modules.ai_chatbot import get_api_credentials
from modules.career_prediction import (
    get_available_careers,
    compute_skill_readiness,
    generate_prediction_roadmap,
    get_career_prediction_summary,
    convert_roadmap_to_pathway_steps,
)

# ── Header ────────────────────────────────────────────────────────────────────
premium_header(
    "AI Career Prediction & Skill Gap Hub",
    "Analyze your education, interests, and skills to predict best-fit careers, compute readiness scores, and generate roadmaps.",
    "🔮",
)
neon_divider()

student_id = st.session_state.get("student_id")
student = get_student_by_id(student_id) if student_id else None
student_skills = [s["skill_name"] for s in get_student_skills(student_id)] if student_id else []

creds = get_api_credentials()
gemini_key = creds.get("gemini_key") or ""

available_careers = sorted(get_available_careers().keys())

with st.sidebar:
    st.markdown("### 🔮 Career AI Engine")
    if gemini_key:
        st.success("🟢 Gemini Live Career Reasoning Active")
    else:
        st.info("⚡ Built-in ML + Readiness Engine Active (Add Gemini key for deeper narrative guidance)")

    if student:
        st.caption(f"👤 **{student['name']}**")
        st.caption(f"🎓 {student.get('degree') or student.get('education_level') or 'Student'}")
        st.caption(f"🧰 {len(student_skills)} tracked skills")
    else:
        st.warning("Log in via Registration or Home Demo button to evaluate your profile.")

if not student_id:
    st.warning("⚠️ Please register or click **⚡ Load Demo Profile (Arjun Sharma)** in the Home sidebar first.")
    if st.button("📝 Go to Registration / Demo Login", key="pred_goto_reg"):
        st.switch_page("pages/2_Registration.py")
    st.stop()

# ── Tabs ──────────────────────────────────────────────────────────────────────
tab_predict, tab_analyze, tab_roadmap = st.tabs([
    "🏆 Career Predictions",
    "🎯 Readiness & Skill Gap",
    "🗺️ AI Learning Roadmap",
])

# ══════════════════════════════════════════════════════════════════════════════
# TAB 1: TOP CAREER PREDICTIONS
# ══════════════════════════════════════════════════════════════════════════════
with tab_predict:
    st.markdown("### 🏆 Predicted Best-Fit Career Paths")
    st.caption("Combines your SQLite education, interests, assessment performance, learning progress, and Scikit-learn TF-IDF similarity.")

    if student:
        st.markdown(f"""
        <div class="glass-card" style="padding:0.9rem 1.2rem; margin-bottom:1rem; border-left:3px solid #00D4FF;">
            <span style="color:#B0C4DE; font-size:0.88rem;">
                🎓 <strong>Education:</strong> {student.get('education_level','')} — {student.get('degree','')} ({student.get('department','')}) &nbsp;|&nbsp;
                💡 <strong>Interests:</strong> {student.get('interests') or 'General Tech'} &nbsp;|&nbsp;
                🧰 <strong>Skills:</strong> {len(student_skills)}
            </span>
        </div>
        """, unsafe_allow_html=True)

    if st.button("🔮 Predict My Top Career Paths", type="primary", use_container_width=True):
        with st.spinner("Evaluating career readiness across O*NET & curated tracks…"):
            st.session_state["career_pred_top3"] = get_career_prediction_summary(student_id, api_key=gemini_key)

    top3 = st.session_state.get("career_pred_top3")
    if top3:
        cols = st.columns(3)
        medals = ["🥇", "🥈", "🥉"]
        for col, item, medal in zip(cols, top3, medals):
            score = item["overall_score"]
            accent = "#00F5D4" if score >= 70 else "#FFD700" if score >= 40 else "#FF5252"
            with col:
                st.markdown(f"""
                <div class="glass-card" style="padding:1.2rem; text-align:center; border-top:3px solid {accent};">
                    <div style="font-size:2rem; margin-bottom:0.3rem;">{medal}</div>
                    <h4 style="color:#FFFFFF !important; margin:0 0 0.4rem 0; font-size:1.05rem;">{item['career']}</h4>
                    <p style="color:{accent}; font-size:2.2rem; font-weight:800; margin:0;">{score}/100</p>
                    <p style="color:#7B8FA3; margin:0.2rem 0 0 0; font-size:0.78rem;">
                        Readiness Score &nbsp;|&nbsp; Interest Fit: {item.get('interest_fit_pct', 50):.0f}%
                    </p>
                </div>
                """, unsafe_allow_html=True)

        # Radar chart comparing top candidate dimensions
        top = top3[0]
        dims = list(top["dimensions"].keys())
        vals = list(top["dimensions"].values())
        fig_radar = go.Figure(go.Scatterpolar(
            r=vals + [vals[0]],
            theta=dims + [dims[0]],
            fill="toself",
            fillcolor="rgba(0, 212, 255, 0.18)",
            line=dict(color="#00D4FF", width=2.5),
            name=top["career"],
        ))
        fig_radar.update_layout(
            polar=dict(
                bgcolor="rgba(10,22,40,0.5)",
                radialaxis=dict(visible=True, range=[0, 100], gridcolor="rgba(255,255,255,0.12)", tickfont=dict(color="#90CAF9")),
                angularaxis=dict(tickfont=dict(color="#E0ECF8", size=12), gridcolor="rgba(255,255,255,0.12)"),
            ),
            paper_bgcolor="rgba(0,0,0,0)",
            font=dict(color="#E0ECF8"),
            title=f"Multi-Dimensional Readiness Radar: {top['career']}",
            title_font_color="#FFFFFF",
            height=380,
            margin=dict(t=55, b=25, l=45, r=45),
        )
        st.plotly_chart(fig_radar, use_container_width=True)

        st.markdown("#### 💡 AI Career Prediction Explanation")
        st.info(top.get("ai_summary", ""))
        st.session_state["predicted_top_career"] = top["career"]

# ══════════════════════════════════════════════════════════════════════════════
# TAB 2: DEEP READINESS & SKILL GAP ANALYSIS
# ══════════════════════════════════════════════════════════════════════════════
with tab_analyze:
    st.markdown("### 🎯 Deep Readiness & Skill Gap Diagnosis")

    default_c = st.session_state.get("predicted_top_career") or st.session_state.get("selected_career") or available_careers[0]
    default_idx = available_careers.index(default_c) if default_c in available_careers else 0
    selected_career = st.selectbox("Select Target Career Role (60+ roles available):", available_careers, index=default_idx)

    if st.button("🔍 Analyze Readiness & Missing Skills", type="primary", use_container_width=True):
        with st.spinner(f"Computing readiness breakdown for {selected_career}…"):
            st.session_state["gap_readiness_result"] = compute_skill_readiness(
                student_id, selected_career, api_key=gemini_key
            )
            st.session_state["gap_analysis_career"] = selected_career

    readiness = st.session_state.get("gap_readiness_result")
    if readiness and readiness.get("career") == selected_career:
        score = readiness["overall_score"]
        score_color = "#00F5D4" if score >= 70 else "#FFD700" if score >= 40 else "#FF5252"

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("🎯 Overall Readiness", f"{score}/100")
        m2.metric("🤖 TF-IDF ML Match", f"{readiness.get('tfidf_match_pct', 0):.1f}%")
        m3.metric("💡 Education/Interest Fit", f"{readiness.get('interest_fit_pct', 50):.0f}%")
        m4.metric("✅ Matched Skills", f"{len(readiness['matched_skills'])}/{len(readiness['required_skills'])}")
        st.progress(int(min(100, max(0, score))))

        st.markdown("#### 📊 Dimension Breakdown")
        d_cols = st.columns(4)
        icons = ["⚙️", "📚", "🚀", "📝"]
        for col, (dim, val), icon in zip(d_cols, readiness["dimensions"].items(), icons):
            with col:
                st.markdown(f"""
                <div class="glass-card" style="padding:1rem; text-align:center;">
                    <div style="font-size:1.5rem;">{icon}</div>
                    <p style="color:#B0C4DE; margin:0.2rem 0; font-size:0.84rem; font-weight:600;">{dim}</p>
                    <p style="color:{score_color}; font-size:1.7rem; font-weight:800; margin:0;">{val:.0f}<span style="font-size:0.85rem; color:#7B8FA3;">/100</span></p>
                </div>
                """, unsafe_allow_html=True)

        st.markdown("---")
        c_have, c_need = st.columns(2)
        with c_have:
            st.markdown("#### ✅ Matched Competencies")
            if readiness["matched_skills"]:
                badges = " ".join(
                    f'<span style="display:inline-block; background:rgba(0,245,212,0.12); color:#00F5D4; '
                    f'border:1px solid rgba(0,245,212,0.3); padding:4px 10px; border-radius:14px; '
                    f'font-size:0.82rem; margin:3px;">✓ {sk}</span>'
                    for sk in readiness["matched_skills"]
                )
                st.markdown(badges, unsafe_allow_html=True)
            else:
                st.info("No matching required skills registered yet.")
        with c_need:
            st.markdown("#### ❌ Missing Skill Gaps")
            if readiness["missing_skills"]:
                badges = " ".join(
                    f'<span style="display:inline-block; background:rgba(255,0,110,0.12); color:#FF8A80; '
                    f'border:1px solid rgba(255,0,110,0.3); padding:4px 10px; border-radius:14px; '
                    f'font-size:0.82rem; margin:3px;">! {sk}</span>'
                    for sk in readiness["missing_skills"]
                )
                st.markdown(badges, unsafe_allow_html=True)
            else:
                st.success("🎉 You already cover every core skill listed for this role!")

        st.markdown("#### 💡 Readiness Explanation")
        st.info(readiness.get("ai_summary", ""))

# ══════════════════════════════════════════════════════════════════════════════
# TAB 3: PERSONALIZED 4-STAGE ROADMAP + SQLITE SYNC
# ══════════════════════════════════════════════════════════════════════════════
with tab_roadmap:
    st.markdown("### 🗺️ Personalized Learning Roadmap")

    default_road = st.session_state.get("gap_analysis_career") or st.session_state.get("predicted_top_career") or available_careers[0]
    road_idx = available_careers.index(default_road) if default_road in available_careers else 0
    road_career = st.selectbox("Target Role for Roadmap:", available_careers, index=road_idx, key="pred_road_career")

    if st.button("🗺️ Generate Personalized 4-Stage Roadmap", type="primary", use_container_width=True):
        with st.spinner(f"Building personalized roadmap for {road_career}…"):
            st.session_state["pred_roadmap_data"] = {
                "career": road_career,
                "stages": generate_prediction_roadmap(student_id, road_career, api_key=gemini_key),
            }

    road_state = st.session_state.get("pred_roadmap_data")
    if road_state and road_state.get("career") == road_career:
        roadmap = road_state["stages"]
        stage_colors = ["#00D4FF", "#7B2FFF", "#00F5D4", "#FFD700"]
        stage_icons = ["🌱", "⚙️", "🚀", "🏆"]

        for stage, color, icon in zip(roadmap, stage_colors, stage_icons):
            st.markdown(f"""
            <div class="glass-card" style="padding:1rem 1.3rem; border-left:4px solid {color}; margin-bottom:0.75rem;">
                <h4 style="color:#FFFFFF !important; margin:0 0 0.4rem 0;">
                    {icon} {stage.get('title', 'Stage')} &nbsp;·&nbsp; <span style="color:{color}; font-size:0.85rem;">⏱ {stage.get('duration', '')}</span>
                </h4>
            </div>
            """, unsafe_allow_html=True)

            col_sk, col_res = st.columns(2)
            with col_sk:
                st.markdown("**🎯 Focus Skills:**")
                for sk in (stage.get("skills") or ["Consolidate core projects & practice"]):
                    st.markdown(f"- {sk}")
            with col_res:
                st.markdown("**📚 Learning Resources:**")
                for res in (stage.get("resources") or ["Explore official documentation"]):
                    st.markdown(f"- {res}")

        # Sync directly into SkillMatch's existing learning_pathways SQLite table
        st.markdown("---")
        c_sync1, c_sync2 = st.columns([2, 1])
        with c_sync1:
            if st.button("💾 Save This Roadmap to My Learning Pathway", use_container_width=True):
                steps = convert_roadmap_to_pathway_steps(roadmap)
                save_pathway(student_id, road_career, steps)
                st.session_state["selected_career"] = road_career
                queue_sound("success")
                st.success(f"✅ Saved {len(steps)} steps for '{road_career}' to SQLite Learning Pathway!")
        with c_sync2:
            if st.button("🗺️ Open Learning Pathway →", key="pred_goto_pathway", use_container_width=True):
                queue_sound("navigate")
                st.switch_page("pages/8_Learning_Pathway.py")

render_futuristic_footer()
