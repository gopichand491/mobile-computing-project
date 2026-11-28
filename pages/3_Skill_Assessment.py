"""
Page 3 – Skill Assessment (Journey Step 2)
Interactive MCQ quiz and domain competency sliders.
Saves answers & ratings to SQLite, displays completion progress,
and automatically navigates to Step 3: Learner Profile upon submission.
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
    inject_premium_ui,
    neon_divider,
    premium_header,
    queue_sound,
    render_futuristic_footer,
    render_journey_bar,
    render_journey_nav_buttons,
)
inject_premium_ui("assessment")

from modules.skill_assessment import (
    ASSESSMENT_DOMAINS,
    QUIZ_QUESTIONS,
    calculate_quiz_scores,
    get_assessment,
    get_proficiency_label,
    save_assessment,
)
from modules.student_journey import mark_step_complete

premium_header(
    "Interactive Skill Assessment",
    "Step 2 of your guided journey — complete diagnostics to unlock your personalized Learner Profile.",
    "📊",
)

if not st.session_state.get("student_id"):
    render_journey_bar(current_step=2, student_id=None, show_nav_buttons=False)
    neon_divider()
    st.warning("⚠️ Please complete **Step 1: Registration** or log in first.")
    if st.button("⬅️ Go to Step 1: Registration", type="primary"):
        queue_sound("navigate")
        st.switch_page("pages/2_Registration.py")
    render_futuristic_footer()
    st.stop()

student_id = st.session_state.student_id
student_name = st.session_state.student_name

# Celebrate automatic arrival from Step 1 Registration
just_reg = st.session_state.pop("just_registered", None)
if just_reg:
    st.balloons()
    st.markdown(f"""
    <div class="glass-card" style="border-left:4px solid #00F5D4; padding:1rem 1.4rem; margin-bottom:1rem;">
        <h3 style="color:#00F5D4 !important; margin:0;">🎉 Registration Complete, {html.escape(just_reg['name'])}! (Student #{just_reg['id']})</h3>
        <p style="color:#B8CBE6 !important; margin:0.35rem 0 0 0; font-size:0.9rem;">
            You have automatically advanced to <b>Step 2: Skill Assessment</b>. Complete the diagnostic test or domain matrix below to auto-proceed to your Learner Profile.
        </p>
    </div>
    """, unsafe_allow_html=True)

render_journey_bar(current_step=2, student_id=student_id, show_nav_buttons=False)
neon_divider()

existing = get_assessment(student_id)
total_domain_skills = sum(len(v) for v in ASSESSMENT_DOMAINS.values())
assessed_count = len(existing)
assess_progress = min(1.0, assessed_count / max(1, total_domain_skills))

# Completion Status Banner (Never forces repeat of completed assessment)
if existing:
    st.success(
        f"✅ **Assessment On Record** ({assessed_count} skills evaluated · "
        f"{round(assess_progress * 100)}% of full competency matrix). "
        "You can continue directly to **Step 3: Learner Profile**, or re-run / refine scores below anytime."
    )
    if st.button("➡️ Continue to Step 3: Learner Profile (Skip Repeat)", type="primary", use_container_width=True, key="assess_skip_btn"):
        mark_step_complete(student_id, 2)
        queue_sound("navigate")
        st.switch_page("pages/4_Learner_Profile.py")
else:
    st.info(f"📈 Assessment Progress: **{assessed_count}/{total_domain_skills} skills assessed** — Submit either the MCQ Quiz or Domain Rating Matrix below to complete Step 2.")

st.progress(assess_progress)
st.markdown("<br>", unsafe_allow_html=True)

tab_quiz, tab_rating = st.tabs(["🎯 Multiple-Choice Skill Quiz", "🎚️ Comprehensive Domain Rating"])

# ── TAB 1: MCQ QUIZ ───────────────────────────────────────────────
with tab_quiz:
    st.markdown("### 📝 Technical & Soft Skills Diagnostic Test")
    st.caption(f"Answer {len(QUIZ_QUESTIONS)} concise diagnostic questions. Scores sync directly to SQLite and advance you to Step 3.")

    with st.form("mcq_assessment_form"):
        quiz_answers = {}
        for idx, q in enumerate(QUIZ_QUESTIONS, start=1):
            st.markdown(f"**Q{idx}. [{q['skill']}]** {q['question']}")
            choice = st.radio(
                label=f"q_{q['id']}",
                options=q["options"],
                index=0,
                key=f"mcq_{q['id']}",
                label_visibility="collapsed",
            )
            quiz_answers[q["id"]] = choice
            st.markdown("<hr style='border-color:rgba(0,212,255,0.12); margin:0.4rem 0 1rem 0;'>", unsafe_allow_html=True)

        quiz_submitted = st.form_submit_button("🚀 Submit Quiz & Continue to Learner Profile ➡️", use_container_width=True)

    if quiz_submitted:
        calculated_scores, correct_cnt, total_cnt = calculate_quiz_scores(quiz_answers)
        merged_scores = dict(existing)
        merged_scores.update(calculated_scores)

        save_assessment(student_id, merged_scores)
        mark_step_complete(student_id, 2)
        st.session_state["assessment_scores"] = merged_scores
        st.session_state["recommendations"] = []

        pct_score = round(correct_cnt / total_cnt * 100, 1)
        breakdown = [
            {
                "skill": q["skill"],
                "correct": quiz_answers.get(q["id"]) == q["correct"],
                "user": quiz_answers.get(q["id"]),
                "expected": q["correct"],
                "explanation": q["explanation"],
            }
            for q in QUIZ_QUESTIONS
        ]
        st.session_state["just_assessed"] = {
            "mode": "Diagnostic Quiz",
            "correct": correct_cnt,
            "total": total_cnt,
            "pct": pct_score,
            "count": len(merged_scores),
            "breakdown": breakdown,
        }
        queue_sound("achievement")
        st.switch_page("pages/4_Learner_Profile.py")

# ── TAB 2: DOMAIN RATINGS ─────────────────────────────────────────
with tab_rating:
    st.markdown("### 🎚️ Self-Assessment Rating Matrix")
    st.caption("Rate your level across key domains (`1 = Novice` → `5 = Expert`). Saves directly and advances to Step 3.")

    scores = {}
    with st.form("slider_assessment_form"):
        for domain_name, skill_tuples in ASSESSMENT_DOMAINS.items():
            with st.expander(f"📌 {domain_name}", expanded=True):
                cols = st.columns(len(skill_tuples))
                for i, (sk_name, sk_desc, _sk_type) in enumerate(skill_tuples):
                    with cols[i]:
                        def_val = int(existing.get(sk_name, 3))
                        sc = st.slider(
                            sk_name, min_value=1, max_value=5, value=def_val,
                            help=sk_desc, key=f"sl_{sk_name}",
                        )
                        scores[sk_name] = sc
                        lbl = get_proficiency_label(sc)
                        c_hex = "#00F5D4" if sc >= 4 else "#00D4FF" if sc >= 3 else "#FFD166" if sc >= 2 else "#FF2E93"
                        st.markdown(
                            f'<p style="color:{c_hex}; font-size:0.75rem; text-align:center; margin:0;">{lbl}</p>',
                            unsafe_allow_html=True,
                        )

        slider_submitted = st.form_submit_button("💾 Save Domain Assessment & Continue to Learner Profile ➡️", use_container_width=True)

    if slider_submitted:
        merged_scores = dict(existing)
        merged_scores.update(scores)
        save_assessment(student_id, merged_scores)
        mark_step_complete(student_id, 2)
        st.session_state["assessment_scores"] = merged_scores
        st.session_state["recommendations"] = []
        st.session_state["just_assessed"] = {
            "mode": "Domain Matrix",
            "count": len(merged_scores),
        }
        queue_sound("achievement")
        st.switch_page("pages/4_Learner_Profile.py")

# ── CURRENT RADAR CHART ───────────────────────────────────────────
current_scores = get_assessment(student_id)
if current_scores:
    neon_divider()
    st.markdown("### 📊 Current Assessed Competency Radar")
    categories = list(current_scores.keys())[:12]
    values = [current_scores[c] for c in categories]

    fig = go.Figure()
    fig.add_trace(go.Scatterpolar(
        r=values + [values[0]],
        theta=categories + [categories[0]],
        fill="toself",
        fillcolor="rgba(0,212,255,0.16)",
        line=dict(color="#00D4FF", width=2.5),
        name="Assessed Level",
    ))
    fig.update_layout(
        polar=dict(
            radialaxis=dict(visible=True, range=[0, 5], gridcolor="rgba(255,255,255,0.08)", color="#7B8FA8"),
            angularaxis=dict(gridcolor="rgba(255,255,255,0.08)", color="#B8CBE6"),
            bgcolor="rgba(10,22,40,0.35)",
        ),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#B8CBE6"),
        showlegend=False,
        height=430,
        margin=dict(l=40, r=40, t=20, b=20),
    )
    st.plotly_chart(fig, use_container_width=True)

    c_s1, c_s2 = st.columns(2)
    strong_list = [k for k, v in current_scores.items() if v >= 3.5]
    weak_list = [k for k, v in current_scores.items() if v < 2.5]
    with c_s1:
        st.markdown("#### 💪 Key Strengths")
        for s in strong_list[:6]:
            st.markdown(f"✅ **{s}** – Level {current_scores[s]}/5 ({get_proficiency_label(current_scores[s])})")
    with c_s2:
        st.markdown("#### 📚 Growth Opportunities")
        for s in weak_list[:6]:
            st.markdown(f"⚠️ **{s}** – Level {current_scores[s]}/5 ({get_proficiency_label(current_scores[s])})")

neon_divider()
render_journey_nav_buttons(
    current_step=2,
    student_id=student_id,
    key_prefix="assess_foot",
    mark_current_on_continue=bool(existing),
)
render_futuristic_footer()
