"""
Page 15 – AI Mock Interview System
Conducts Technical, HR/Behavioral, or Mixed mock interviews tailored to the
student's skills and chosen job role. Each answer is evaluated by Gemini AI
(with deterministic fallback). Scores, feedback, and reports are persisted in SQLite.
"""

import os
import sys
import streamlit as st
import plotly.graph_objects as go
import plotly.express as px
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from database.db_setup import setup_database
setup_database()

css_path = os.path.join(ROOT, "assets", "styles", "style.css")
if os.path.exists(css_path):
    with open(css_path, "r", encoding="utf-8", errors="replace") as f:
        st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)

from assets.premium_ui import inject_premium_ui, premium_header, neon_divider, render_futuristic_footer
inject_premium_ui("interview")

from modules.student_registration import get_student_by_id, get_student_skills
from modules.ai_chatbot import get_api_credentials
from ml.data_preprocessing import load_or_create_processed_data
from modules.mock_interview import (
    INTERVIEW_TYPES,
    generate_interview_questions,
    evaluate_interview_answer,
    save_interview_session,
    get_interview_history,
)

premium_header(
    "AI Mock Interview System",
    "Practice Technical, HR, or Mixed interviews. Gemini AI evaluates every answer with scores, feedback, strengths & weaknesses.",
    "🎤"
)
neon_divider()

student_id = st.session_state.get("student_id")
student = get_student_by_id(student_id) if student_id else None
student_skills_rows = get_student_skills(student_id) if student_id else []
student_skills = [s["skill_name"] for s in student_skills_rows]

career_df, _ = load_or_create_processed_data()
career_titles = sorted(career_df["career_title"].dropna().unique().tolist()) if not career_df.empty else [
    "Data Scientist", "Software Engineer", "Machine Learning Engineer", "Cloud Architect", "Web Developer"
]
default_role = st.session_state.get("selected_career") or career_titles[0]
default_idx = career_titles.index(default_role) if default_role in career_titles else 0

creds = get_api_credentials()
gemini_key = creds.get("gemini_key")

# Session-state keys for the interview flow
_QS_KEY = "interview_questions"
_RS_KEY = "interview_responses"
_IDX_KEY = "interview_q_index"
_DONE_KEY = "interview_done"
_SESSION_KEY = "interview_session_config"

with st.sidebar:
    st.markdown("### 🎤 Interview AI Engine")
    if gemini_key:
        st.success("🟢 Gemini Live Evaluation Active")
    else:
        st.info("⚡ Built-in Evaluator Active (Add Gemini key for live AI scoring)")
    if student:
        st.caption(f"👤 Active Profile: **{student['name']}**")
        if student_skills:
            st.caption(f"🧰 Skills: {', '.join(student_skills[:5])}{'…' if len(student_skills) > 5 else ''}")
    else:
        st.warning("Log in to save interview sessions to your profile.")

tab_interview, tab_history = st.tabs(["🎤 Start Mock Interview", "📊 Interview History"])

# ══════════════════════════════════════════════════════════════════════════════
# TAB 1: MOCK INTERVIEW FLOW
# ══════════════════════════════════════════════════════════════════════════════
with tab_interview:
    # Setup panel (shown when no active interview)
    if not st.session_state.get(_QS_KEY):
        st.markdown("""
        <div class="glass-card" style="padding:1.2rem 1.5rem; border-left:4px solid #00D4FF; margin-bottom:1.4rem;">
            <h4 style="color:#00D4FF !important; margin:0 0 0.4rem 0;">How It Works</h4>
            <p style="color:#B0C4DE; margin:0; font-size:0.92rem;">
                1. Choose your target job role and interview type.<br>
                2. Answer each question at your own pace in the text area.<br>
                3. Get instant AI-powered scores, strengths, and improvement tips per question.<br>
                4. Receive a full performance report at the end.
            </p>
        </div>
        """, unsafe_allow_html=True)

        c1, c2, c3 = st.columns(3)
        with c1:
            selected_role = st.selectbox("🎯 Job Role", career_titles, index=default_idx)
        with c2:
            interview_type = st.selectbox("📋 Interview Type", INTERVIEW_TYPES)
        with c3:
            num_q = st.slider("Number of Questions", min_value=3, max_value=10, value=5)

        st.markdown(f"""
        <div style="background:rgba(0,212,255,0.04); border:1px solid rgba(0,212,255,0.15);
                    border-radius:8px; padding:0.8rem 1rem; margin:0.8rem 0;">
            <span style="color:#7B8FA3; font-size:0.85rem;">
                🎯 Role: <strong style="color:#E0F7FA;">{selected_role}</strong> &nbsp;|&nbsp;
                📋 Type: <strong style="color:#E0F7FA;">{interview_type}</strong> &nbsp;|&nbsp;
                ❓ Questions: <strong style="color:#E0F7FA;">{num_q}</strong>
                {"&nbsp;|&nbsp; 🤖 <strong style='color:#00F5D4;'>Gemini Live Evaluation</strong>" if gemini_key else "&nbsp;|&nbsp; ⚡ <strong style='color:#7B8FA3;'>Built-in Evaluator</strong>"}
            </span>
        </div>
        """, unsafe_allow_html=True)

        if st.button("🚀 Start Interview", type="primary", use_container_width=True):
            with st.spinner("Generating personalised interview questions…"):
                questions = generate_interview_questions(
                    job_role=selected_role,
                    interview_type=interview_type,
                    skills=student_skills,
                    count=num_q,
                    api_key=gemini_key,
                )
            st.session_state[_QS_KEY] = questions
            st.session_state[_RS_KEY] = []
            st.session_state[_IDX_KEY] = 0
            st.session_state[_DONE_KEY] = False
            st.session_state[_SESSION_KEY] = {
                "role": selected_role,
                "type": interview_type,
                "num_q": num_q,
            }
            st.rerun()

    # Active interview flow
    elif not st.session_state.get(_DONE_KEY):
        questions = st.session_state[_QS_KEY]
        responses = st.session_state[_RS_KEY]
        idx = st.session_state[_IDX_KEY]
        config = st.session_state.get(_SESSION_KEY, {})
        total = len(questions)

        # Progress bar
        progress = idx / total
        st.progress(progress, text=f"Question {idx + 1} of {total} — {config.get('type','')} Interview for **{config.get('role','')}**")

        if idx < total:
            q_data = questions[idx]
            question_text = q_data.get("question", "")
            q_type = q_data.get("type", "")
            difficulty = q_data.get("difficulty", "Medium")

            diff_color = {"Easy": "#00F5D4", "Medium": "#FFD700", "Hard": "#FF5252"}.get(difficulty, "#7B8FA3")
            st.markdown(f"""
            <div class="glass-card" style="padding:1.2rem 1.5rem; border-left:4px solid {diff_color}; margin-bottom:1rem;">
                <div style="display:flex; gap:0.8rem; align-items:center; margin-bottom:0.6rem; flex-wrap:wrap;">
                    <span style="background:rgba(0,212,255,0.1); color:#00D4FF; font-size:0.75rem;
                                 font-weight:700; padding:2px 10px; border-radius:20px; border:1px solid rgba(0,212,255,0.3);">
                        Q{idx+1}/{total}
                    </span>
                    <span style="background:rgba(123,47,255,0.1); color:#A78BFA; font-size:0.75rem;
                                 font-weight:700; padding:2px 10px; border-radius:20px; border:1px solid rgba(123,47,255,0.3);">
                        {q_type}
                    </span>
                    <span style="color:{diff_color}; font-size:0.75rem; font-weight:700;">● {difficulty}</span>
                </div>
                <p style="color:#FFFFFF; font-size:1.05rem; margin:0; line-height:1.55;">{question_text}</p>
            </div>
            """, unsafe_allow_html=True)

            answer = st.text_area(
                "✍️ Your Answer",
                placeholder="Type your answer here. Be as detailed as possible — use examples, explain your thinking, and quantify results where you can.",
                height=160,
                key=f"answer_{idx}",
            )

            c_sub, c_skip = st.columns([3, 1])
            with c_sub:
                submitted = st.button("✅ Submit Answer & Get Feedback", type="primary", use_container_width=True)
            with c_skip:
                skipped = st.button("⏭️ Skip", use_container_width=True)

            if submitted or skipped:
                final_answer = answer.strip() if (submitted and answer.strip()) else "(No answer provided)"
                with st.spinner("Evaluating your answer…"):
                    evaluation = evaluate_interview_answer(
                        job_role=config.get("role", "Software Engineer"),
                        question=question_text,
                        answer=final_answer,
                        skills=student_skills,
                        api_key=gemini_key,
                    )

                response_record = {
                    "question": question_text,
                    "type": q_type,
                    "difficulty": difficulty,
                    "answer": final_answer,
                    **evaluation,
                }
                st.session_state[_RS_KEY].append(response_record)

                # Show inline feedback
                score = evaluation["score"]
                score_color = "#00F5D4" if score >= 7 else "#FFD700" if score >= 4 else "#FF5252"
                st.markdown(f"""
                <div style="background:rgba(0,0,0,0.3); border:1px solid rgba(0,212,255,0.2);
                            border-radius:10px; padding:1rem 1.2rem; margin:0.8rem 0;">
                    <div style="display:flex; align-items:center; gap:1rem; margin-bottom:0.6rem;">
                        <span style="font-size:1.8rem; font-weight:800; color:{score_color};">{score}/10</span>
                        <span style="color:#E0ECF8; font-size:0.9rem;">{evaluation['feedback']}</span>
                    </div>
                    <div style="display:grid; grid-template-columns:1fr 1fr; gap:0.8rem; margin-top:0.4rem;">
                        <div style="background:rgba(0,245,212,0.06); border-radius:8px; padding:0.6rem 0.8rem;">
                            <p style="color:#00F5D4; margin:0; font-size:0.78rem; font-weight:700;">💪 STRENGTHS</p>
                            <p style="color:#E0ECF8; margin:0.2rem 0 0 0; font-size:0.85rem;">{evaluation['strengths']}</p>
                        </div>
                        <div style="background:rgba(255,82,82,0.06); border-radius:8px; padding:0.6rem 0.8rem;">
                            <p style="color:#FF8A80; margin:0; font-size:0.78rem; font-weight:700;">🔧 IMPROVE</p>
                            <p style="color:#E0ECF8; margin:0.2rem 0 0 0; font-size:0.85rem;">{evaluation['weaknesses']}</p>
                        </div>
                    </div>
                    <p style="color:#7B8FA3; margin:0.6rem 0 0 0; font-size:0.82rem;">
                        💡 <strong>Ideal answer tip:</strong> {evaluation['ideal_answer_tip']}
                    </p>
                </div>
                """, unsafe_allow_html=True)

                st.session_state[_IDX_KEY] = idx + 1
                if st.session_state[_IDX_KEY] >= total:
                    st.session_state[_DONE_KEY] = True

                if not st.session_state.get(_DONE_KEY):
                    if st.button("➡️ Next Question", type="primary", use_container_width=True):
                        st.rerun()
                else:
                    st.rerun()

    # Interview complete — show report
    else:
        responses = st.session_state[_RS_KEY]
        config = st.session_state.get(_SESSION_KEY, {})

        if not responses:
            st.warning("No responses recorded.")
        else:
            scores = [r.get("score", 0) for r in responses]
            overall = round(sum(scores) / len(scores), 1)
            overall_color = "#00F5D4" if overall >= 7 else "#FFD700" if overall >= 4 else "#FF5252"
            grade = "Excellent" if overall >= 8 else "Good" if overall >= 6 else "Needs Improvement"

            # Save to SQLite
            if student_id and not st.session_state.get("interview_saved"):
                save_interview_session(
                    student_id=student_id,
                    job_role=config.get("role", ""),
                    interview_type=config.get("type", ""),
                    overall_score=overall,
                    responses=responses,
                )
                st.session_state["interview_saved"] = True

            st.markdown(f"""
            <div class="glass-card" style="padding:1.4rem 1.6rem; border-left:4px solid {overall_color}; margin-bottom:1.4rem;">
                <h3 style="color:#FFFFFF !important; margin:0 0 0.5rem 0;">
                    🏆 Interview Complete — {config.get('role','')} | {config.get('type','')}
                </h3>
                <div style="display:flex; gap:2rem; flex-wrap:wrap; align-items:center; margin-top:0.5rem;">
                    <div>
                        <p style="color:#7B8FA3; margin:0; font-size:0.78rem; text-transform:uppercase;">Overall Score</p>
                        <p style="color:{overall_color}; font-size:2.4rem; font-weight:800; margin:0;">{overall}/10</p>
                    </div>
                    <div>
                        <p style="color:#7B8FA3; margin:0; font-size:0.78rem; text-transform:uppercase;">Grade</p>
                        <p style="color:{overall_color}; font-size:1.4rem; font-weight:700; margin:0;">{grade}</p>
                    </div>
                    <div>
                        <p style="color:#7B8FA3; margin:0; font-size:0.78rem; text-transform:uppercase;">Questions Answered</p>
                        <p style="color:#E0ECF8; font-size:1.4rem; font-weight:700; margin:0;">{len(responses)}</p>
                    </div>
                </div>
            </div>
            """, unsafe_allow_html=True)

            # Plotly per-question score chart
            df_scores = pd.DataFrame({
                "Question": [f"Q{i+1}" for i in range(len(responses))],
                "Score": [r.get("score", 0) for r in responses],
                "Type": [r.get("type", "?") for r in responses],
            })
            fig_bar = px.bar(
                df_scores, x="Question", y="Score", color="Type",
                color_discrete_map={"Technical": "#00D4FF", "HR": "#7B2FFF"},
                range_y=[0, 10], text="Score",
                title="Per-Question Performance",
            )
            fig_bar.update_layout(
                paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                font={"color": "#E0ECF8"}, title_font_color="#E0ECF8",
                legend_bgcolor="rgba(0,0,0,0)",
                margin=dict(l=10, r=10, t=40, b=10),
            )
            fig_bar.update_traces(textfont_color="#FFFFFF")
            st.plotly_chart(fig_bar, use_container_width=True)

            # Per-question review accordion
            st.markdown("### 📋 Detailed Question Review")
            for i, r in enumerate(responses):
                score = r.get("score", 0)
                sc = "#00F5D4" if score >= 7 else "#FFD700" if score >= 4 else "#FF5252"
                with st.expander(f"Q{i+1}: {r['question'][:80]}… | Score: {score}/10"):
                    st.markdown(f"**Your Answer:** {r.get('answer','(No answer)')}")
                    st.markdown(f"**AI Feedback:** {r.get('feedback','')}")
                    st.markdown(f"**💪 Strengths:** {r.get('strengths','')}")
                    st.markdown(f"**🔧 Weaknesses:** {r.get('weaknesses','')}")
                    st.markdown(f"**💡 Ideal Tip:** {r.get('ideal_answer_tip','')}")

            c_restart, _ = st.columns([1, 2])
            with c_restart:
                if st.button("🔄 Start New Interview", type="primary", use_container_width=True):
                    for key in [_QS_KEY, _RS_KEY, _IDX_KEY, _DONE_KEY, _SESSION_KEY, "interview_saved"]:
                        st.session_state.pop(key, None)
                    st.rerun()


# ══════════════════════════════════════════════════════════════════════════════
# TAB 2: INTERVIEW HISTORY
# ══════════════════════════════════════════════════════════════════════════════
with tab_history:
    if not student_id:
        st.info("Log in to view your past interview sessions and performance trends.")
    else:
        history = get_interview_history(student_id)
        if not history:
            st.info("No past interview sessions found. Complete your first interview above!")
        else:
            # Trend chart
            session_labels = [f"#{s['id']} {s['job_role'][:18]}" for s in reversed(history[:8])]
            session_scores = [s["overall_score"] for s in reversed(history[:8])]
            fig_trend = go.Figure(go.Scatter(
                x=session_labels, y=session_scores,
                mode="lines+markers+text", text=[f"{s:.1f}" for s in session_scores],
                textposition="top center",
                line=dict(color="#00D4FF", width=2),
                marker=dict(color="#00F5D4", size=10),
            ))
            fig_trend.update_layout(
                title="Interview Score Trend",
                yaxis=dict(range=[0, 10], title="Score/10"),
                paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                font={"color": "#E0ECF8"}, title_font_color="#E0ECF8",
                margin=dict(l=10, r=10, t=40, b=10),
            )
            st.plotly_chart(fig_trend, use_container_width=True)

            for s in history[:5]:
                score_c = "#00F5D4" if s["overall_score"] >= 7 else "#FFD700" if s["overall_score"] >= 4 else "#FF5252"
                with st.expander(
                    f"{'🟢' if s['overall_score'] >= 7 else '🟡' if s['overall_score'] >= 4 else '🔴'} "
                    f"{s['job_role']} | {s['interview_type']} | Score: {s['overall_score']:.1f}/10 | {s.get('created_at','')[:16]}"
                ):
                    for r in s.get("responses", []):
                        st.markdown(f"**Q:** {r.get('question','')}")
                        st.caption(f"Score: {r.get('score',0)}/10 — {r.get('feedback','')}")
                        st.markdown("---")

render_futuristic_footer()
