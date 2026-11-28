"""
SkillMatch – AI-Powered Career Guidance and Learning Platform
Futuristic 3D Application Entry Point & Personalized Student Command Hub
Run with: streamlit run app.py
"""

import html
import os
import sys
import streamlit as st

# ── Path setup ───────────────────────────────────────────────────
ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

# ── Page config ──────────────────────────────────────────────────
st.set_page_config(
    page_title="SkillMatch – Futuristic AI Career Intelligence",
    page_icon="🎯",
    layout="wide",
    initial_sidebar_state="expanded",
    menu_items={
        "About": "SkillMatch – AI-Powered Skill-Based Career Recommendation & Learning Platform",
    },
)

# ── Load Futuristic 3D CSS & UI Engine ───────────────────────────
css_path = os.path.join(ROOT, "assets", "styles", "style.css")
if os.path.exists(css_path):
    with open(css_path, "r", encoding="utf-8", errors="replace") as f:
        st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)

from database.db_setup import setup_database
setup_database()

from assets.premium_ui import (
    inject_premium_ui,
    neon_divider,
    queue_sound,
    render_futuristic_footer,
    render_journey_bar,
)
inject_premium_ui("home")

# ── Session state defaults ───────────────────────────────────────
for key, val in [
    ("student_id", None),
    ("student_name", None),
    ("recommendations", []),
    ("selected_career", None),
]:
    if key not in st.session_state:
        st.session_state[key] = val

from database.db_connection import execute_query
from ml.data_preprocessing import load_or_create_processed_data
from modules.student_journey import get_journey_state, get_student_achievements, mark_step_complete

career_df, data_source = load_or_create_processed_data()


def _activate_demo_student():
    """Populate Demo Student Arjun Sharma in SQLite and launch his session cleanly."""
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


# ══════════════════════════════════════════════════════════════════
# SIDEBAR – Futuristic Unified Navigation
# ══════════════════════════════════════════════════════════════════
with st.sidebar:
    st.markdown("""
    <div style="text-align:center; padding: 0.4rem 0 0.8rem 0;">
        <div style="font-size:2.4rem; animation:float 3s ease-in-out infinite;">🎯</div>
        <h2 style="font-family:'Orbitron','Inter',sans-serif; font-size:1.35rem; margin:0.2rem 0 0 0; font-weight:800;
            background:linear-gradient(135deg, #00D4FF, #7B2FFF, #FF2E93);
            -webkit-background-clip:text; -webkit-text-fill-color:transparent; background-clip:text;">SkillMatch</h2>
        <p style="color:#7B8FA8; font-size:0.74rem; margin:0.15rem 0 0 0;">Futuristic Career Intelligence</p>
    </div>
    """, unsafe_allow_html=True)

    if not st.session_state.student_id:
        if st.button("⚡ Load Demo Profile (Arjun Sharma)", key="home_sb_demo", use_container_width=True):
            _activate_demo_student()
            st.rerun()
    else:
        if st.button("🚪 Log Out", key="sidebar_logout", use_container_width=True):
            queue_sound("click")
            st.session_state.student_id = None
            st.session_state.student_name = None
            st.session_state.recommendations = []
            st.session_state.selected_career = None
            st.rerun()

    st.markdown("### 🧭 Navigation")
    st.page_link("app.py", label="🏠 Futuristic Home")
    st.page_link("pages/1_Dashboard.py", label="📊 Analytics Command Center")

    st.markdown("**8-Step Student Journey**")
    st.page_link("pages/2_Registration.py", label="1. 📝 Registration & Login")
    st.page_link("pages/3_Skill_Assessment.py", label="2. 📊 Skill Assessment")
    st.page_link("pages/4_Learner_Profile.py", label="3. 👤 Learner Profile")
    st.page_link("pages/5_Career_Recommendations.py", label="4. 🎯 Career Recommendations")
    st.page_link("pages/6_Skill_Gap_Analysis.py", label="5. 📉 Skill Gap Analysis")
    st.page_link("pages/8_Learning_Pathway.py", label="6. 🗺️ Learning Pathway")
    st.page_link("pages/9_Progress_Tracking.py", label="7. ✅ Progress Tracking")
    st.page_link("pages/10_Career_Report.py", label="8. 📄 Career Report (PDF)")

    st.markdown("**Career Tools & AI Suite**")
    st.page_link("pages/7_Career_Comparison.py", label="⚖️ Career Comparison")
    st.page_link("pages/13_AI_Career_Assistant.py", label="🤖 AI Career Assistant")
    st.page_link("pages/14_AI_Resume_Builder.py", label="📄 AI Resume Builder & ATS")
    st.page_link("pages/15_AI_Mock_Interview.py", label="🎤 AI Mock Interview")
    st.page_link("pages/16_Live_Job_Opportunities.py", label="💼 Live Job Opportunities")
    st.page_link("pages/17_AI_Voice_Assistant.py", label="🎙️ AI Voice Assistant")
    st.page_link("pages/18_AI_Career_Prediction.py", label="🔮 Career Prediction Hub")

    st.markdown("**System & Dataset**")
    st.page_link("pages/11_Dataset_Information.py", label="🗄️ Dataset Information")
    st.page_link("pages/12_About_Project.py", label="ℹ️ About Project")


# ══════════════════════════════════════════════════════════════════
# MAIN – 3D ANIMATED HERO SECTION
# ══════════════════════════════════════════════════════════════════
sid = st.session_state.student_id
sname = st.session_state.student_name
jstate = get_journey_state(sid)

if sid and sname:
    safe_name = html.escape(str(sname))
    nxt = jstate["next_step"]
    hero_badge = f"🟢 ACTIVE LEARNER SESSION · {jstate['completed_count']}/8 STEPS DONE"
    hero_title = f"Welcome back, {safe_name}"
    hero_desc = (
        f"Your personalized AI workspace is synced. Resume right where you left off at "
        f"<b style='color:#00F5D4;'>Step {nxt['step_num']}: {html.escape(nxt['title'])}</b> "
        f"or explore the interactive Analytics Command Center & Advanced AI Career Tools."
    )
else:
    hero_badge = "✨ NEXT-GEN AI CAREER PLATFORM · 18 INTERACTIVE MODULES"
    hero_title = "Design Your Future Career With AI Precision"
    hero_desc = (
        "Follow our guided <b>8-step student journey</b> — from profile creation and skill diagnostics to "
        "O*NET ML career matching, resume ATS optimization, live job matching, AI mock interviews, and English/Telugu Voice mentoring."
    )

st.markdown(f"""
<div class="sm-hero-card">
    <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:20px;">
        <div style="flex:1; min-width:260px;">
            <span style="display:inline-block; padding:4px 12px; border-radius:999px;
                         background:rgba(0,212,255,0.14); border:1px solid rgba(0,212,255,0.38);
                         color:#00D4FF; font-size:0.75rem; font-weight:700; letter-spacing:0.06em;">
                {hero_badge}
            </span>
            <h1 style="margin:0.65rem 0 0.5rem 0; font-size:2.25rem; line-height:1.15;
                       background:linear-gradient(135deg,#FFFFFF 0%,#00D4FF 45%,#FF2E93 85%,#00F5D4 100%);
                       background-size:200% auto; -webkit-background-clip:text; -webkit-text-fill-color:transparent;
                       animation:gradientShift 5s ease infinite;">
                {hero_title}
            </h1>
            <p style="color:#B8CBE6; font-size:0.98rem; line-height:1.55; max-width:660px; margin:0;">
                {hero_desc}
            </p>
        </div>
        <div style="width:150px; height:150px; position:relative; display:flex; align-items:center; justify-content:center; flex-shrink:0;">
            <div style="position:absolute; inset:8px; border-radius:50%; border:2px dashed rgba(0,212,255,0.5);
                        animation:ringOrbit3D 10s linear infinite;"></div>
            <div style="position:absolute; inset:22px; border-radius:50%; border:2px solid rgba(255,46,147,0.45);
                        box-shadow:0 0 28px rgba(123,47,255,0.4); animation:orbFloat2 5s ease-in-out infinite;"></div>
            <div style="font-size:3.2rem; animation:float 3s ease-in-out infinite; filter:drop-shadow(0 0 18px rgba(0,245,212,0.5));">🚀</div>
        </div>
    </div>
</div>
""", unsafe_allow_html=True)

st.markdown("<div style='height:0.8rem'></div>", unsafe_allow_html=True)

# ── Primary CTA Actions ──────────────────────────────────────────
if sid and sname:
    nxt = jstate["next_step"]
    cta1, cta2, cta3 = st.columns([2, 1.4, 1.2])
    with cta1:
        if st.button(f"▶️ Resume Step {nxt['step_num']}: {nxt['title']}", type="primary", key="home_resume_btn", use_container_width=True):
            queue_sound("navigate")
            st.switch_page(nxt["page"])
    with cta2:
        if st.button("📊 Open Analytics Dashboard", key="home_open_dash", use_container_width=True):
            queue_sound("navigate")
            st.switch_page("pages/1_Dashboard.py")
    with cta3:
        if st.button("🗣️ Ask AI Voice Mentor", key="home_open_voice", use_container_width=True):
            queue_sound("navigate")
            st.switch_page("pages/17_AI_Voice_Assistant.py")
else:
    cta1, cta2, cta3 = st.columns([1.8, 1.6, 1.2])
    with cta1:
        if st.button("🚀 Start Guided Student Journey (Register)", type="primary", key="home_start_reg", use_container_width=True):
            queue_sound("navigate")
            st.switch_page("pages/2_Registration.py")
    with cta2:
        if st.button("⚡ Try 1-Click Demo (Arjun Sharma)", key="home_demo_hero", use_container_width=True):
            _activate_demo_student()
            st.rerun()
    with cta3:
        if st.button("📊 Explore Dashboard", key="home_guest_dash", use_container_width=True):
            queue_sound("navigate")
            st.switch_page("pages/1_Dashboard.py")

neon_divider()

# ══════════════════════════════════════════════════════════════════
# DYNAMIC STATS ROW
# ══════════════════════════════════════════════════════════════════
if sid:
    assess_res = execute_query("SELECT COUNT(*) as cnt, AVG(score) as avg_sc FROM skill_assessments WHERE student_id = ?", (sid,), fetch="one")
    total_assessments = assess_res["cnt"] if assess_res else 0
    avg_sc = float(assess_res["avg_sc"]) if assess_res and assess_res["avg_sc"] else 3.0

    skills_res = execute_query("SELECT COUNT(*) as cnt FROM student_skills WHERE student_id = ?", (sid,), fetch="one")
    total_skills = skills_res["cnt"] if skills_res else 0

    recs_res = execute_query(
        "SELECT career_title, match_score FROM career_recommendations WHERE student_id = ? ORDER BY match_score DESC LIMIT 1",
        (sid,), fetch="one"
    )
    if recs_res:
        top_career = recs_res["career_title"]
        top_pct_num = round(float(recs_res["match_score"]) * 100, 1)
        top_score = f"{top_pct_num}%"
    else:
        top_career = "Run Model"
        top_pct_num = 65.0
        top_score = "Pending"

    prog_res = execute_query(
        "SELECT COUNT(*) as tot, SUM(is_completed) as comp FROM learning_progress WHERE student_id = ?",
        (sid,), fetch="one"
    )
    if prog_res and prog_res["tot"] and prog_res["tot"] > 0:
        comp_val = prog_res["comp"] or 0
        pct_done_num = round(comp_val / prog_res["tot"] * 100, 1)
        path_pct = f"{pct_done_num}%"
    else:
        pct_done_num = 0.0
        path_pct = "0.0%"

    readiness_idx = round((0.45 * top_pct_num) + (0.35 * pct_done_num) + (0.20 * (avg_sc / 5.0 * 100.0)), 1)

    st.markdown("### ⚡ Live Academic & Readiness Telemetry")
    m1, m2, m3, m4, m5 = st.columns(5)
    with m1:
        st.metric("🏅 Readiness Index", f"{readiness_idx}%", f"{jstate['completed_count']}/8 Journey")
    with m2:
        st.metric("📝 Skills Assessed", str(total_assessments), "Verified in SQLite")
    with m3:
        st.metric("🛠️ Tracked Skills", str(total_skills), "Competencies")
    with m4:
        st.metric("🎯 Top Career Match", top_career[:16] + ("..." if len(top_career) > 16 else ""), top_score)
    with m5:
        st.metric("📈 Pathway Done", path_pct, "Roadmap Progress")
else:
    st_res = execute_query("SELECT COUNT(*) as cnt FROM students", fetch="one")
    student_count = st_res["cnt"] if st_res else 0

    st.markdown("### 🌐 Live Platform Intelligence")
    m1, m2, m3, m4 = st.columns(4)
    with m1:
        st.metric("🎯 Career Profiles", f"{len(career_df)}", "O*NET Standardized")
    with m2:
        st.metric("📂 Career Domains", f"{career_df['category'].nunique()}", "Categories")
    with m3:
        st.metric("👥 Registered Students", str(student_count), "Active in SQLite")
    with m4:
        st.metric("🤖 AI & ML Engine", "TF-IDF + Gemini", "Dual Engine")

st.markdown("<br>", unsafe_allow_html=True)

# ══════════════════════════════════════════════════════════════════
# 8-STEP GUIDED STUDENT JOURNEY TRACKER
# ══════════════════════════════════════════════════════════════════
st.markdown("## 🧭 8-Step Guided Student Journey")
render_journey_bar(
    current_step=jstate["next_step"]["step_num"],
    student_id=sid,
    show_nav_buttons=False,
)

# 4 Quick Cards Top Row + 4 Quick Cards Bottom Row (All 8 steps directly accessible)
r1_cols = st.columns(4)
r2_cols = st.columns(4)
step_accents = ["#00D4FF", "#7B2FFF", "#00F5D4", "#FFD166", "#FF2E93", "#00D4FF", "#7B2FFF", "#00F5D4"]

for col, step, acc in zip(r1_cols + r2_cols, jstate["steps"], step_accents):
    status_tag = "✅ Done" if step["completed"] else ("● Current" if step["status"] == "current" else f"Step {step['step_num']}")
    status_col = "#00F5D4" if step["completed"] else ("#00D4FF" if step["status"] == "current" else "#7B8FA8")
    with col:
        st.markdown(f"""
        <div class="workflow-card" style="min-height:175px; padding:1.1rem;">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:0.35rem;">
                <span style="font-size:1.75rem; animation:float 3.2s ease-in-out infinite;">{step['icon']}</span>
                <span style="font-size:0.7rem; font-weight:700; color:{status_col}; padding:2px 8px;
                             border-radius:10px; background:rgba(255,255,255,0.06);">{status_tag}</span>
            </div>
            <h4 style="color:#FFFFFF; margin:0.2rem 0; font-size:0.98rem;">{step['step_num']}. {html.escape(step['title'])}</h4>
            <p style="color:#8BA0BD; font-size:0.8rem; line-height:1.35; margin:0;">{html.escape(step['description'])}</p>
            <div style="position:absolute; bottom:0; left:0; right:0; height:2px;
                        background:linear-gradient(90deg, transparent, {acc}, transparent); opacity:0.65;"></div>
        </div>
        """, unsafe_allow_html=True)
        if st.button(f"Open {step['short_title']} →", key=f"home_step_btn_{step['step_num']}", use_container_width=True):
            queue_sound("navigate")
            st.switch_page(step["page"])

# ══════════════════════════════════════════════════════════════════
# ADVANCED AI CAREER SUITE (5 INDUSTRY MODULES) + COMPARISON
# ══════════════════════════════════════════════════════════════════
neon_divider()
st.markdown("## ✨ Advanced AI Career & Placement Suite")
a1, a2, a3, a4, a5, a6 = st.columns(6)
advanced_cards = [
    ("📄", "AI Resume & ATS", "PDF parser, Gemini ATS scoring & 3 PDF templates.",
     "#00D4FF", "Resume →", "adv_btn_1", "pages/14_AI_Resume_Builder.py"),
    ("🎤", "Mock Interview", "Technical & HR interviews with AI feedback.",
     "#7B2FFF", "Interview →", "adv_btn_2", "pages/15_AI_Mock_Interview.py"),
    ("💼", "Live Jobs", "Real-time API jobs matched to your profile.",
     "#00F5D4", "Jobs →", "adv_btn_3", "pages/16_Live_Job_Opportunities.py"),
    ("🎙️", "Voice Assistant", "English & Telugu live voice Q&A with MP3 speech.",
     "#FF2E93", "Voice AI →", "adv_btn_4", "pages/17_AI_Voice_Assistant.py"),
    ("🔮", "Career Predictor", "Readiness radar & 4-stage AI roadmaps.",
     "#FFD166", "Predictor →", "adv_btn_5", "pages/18_AI_Career_Prediction.py"),
    ("⚖️", "Compare Roles", "Side-by-side multi-career skill matrix.",
     "#00D4FF", "Compare →", "adv_btn_6", "pages/7_Career_Comparison.py"),
]
for col, (icon, title, desc, accent, btn_text, btn_key, page) in zip([a1, a2, a3, a4, a5, a6], advanced_cards):
    with col:
        st.markdown(f"""
        <div class="workflow-card" style="min-height:168px; padding:1rem;">
            <div style="font-size:1.9rem; margin-bottom:0.35rem;">{icon}</div>
            <h4 style="color:white; margin:0.15rem 0; font-size:0.93rem;">{title}</h4>
            <p style="color:#8BA0BD; font-size:0.78rem; line-height:1.35;">{desc}</p>
            <div style="position:absolute; bottom:0; left:0; right:0; height:2px;
                background:linear-gradient(90deg, transparent, {accent}, transparent); opacity:0.6;"></div>
        </div>
        """, unsafe_allow_html=True)
        if st.button(btn_text, key=btn_key, use_container_width=True):
            queue_sound("navigate")
            st.switch_page(page)

# ── Recent Achievements Snapshot (if logged in) ───────────────────
if sid:
    badges = get_student_achievements(sid)
    if badges:
        neon_divider()
        st.markdown("## 🏆 Your Unlocked Milestones & Achievements")
        b_cols = st.columns(min(4, len(badges)))
        for idx, badge in enumerate(badges[:4]):
            cls = "unlocked" if badge["unlocked"] else "locked"
            st_lbl = "UNLOCKED" if badge["unlocked"] else "LOCKED"
            with b_cols[idx]:
                st.markdown(f"""
                <div class="sm-badge-card {cls}">
                    <div style="display:flex; justify-content:space-between; align-items:center;">
                        <span style="font-size:1.6rem;">{badge['icon']}</span>
                        <span style="font-size:0.68rem; font-weight:700; color:{badge['color']};">{st_lbl}</span>
                    </div>
                    <p style="color:#FFFFFF; font-weight:700; margin:0.35rem 0 0.1rem 0; font-size:0.92rem;">{html.escape(badge['title'])}</p>
                    <p style="color:#8BA0BD; margin:0; font-size:0.78rem;">{html.escape(badge['desc'])}</p>
                </div>
                """, unsafe_allow_html=True)

# ── Data Source Card & Footer ─────────────────────────────────────
st.markdown("<br>", unsafe_allow_html=True)
source_label = "O*NET Official Database" if data_source == "onet" else "Cleaned Occupational Dataset (O*NET-aligned)"
st.markdown(f"""
<div class="glass-card" style="border-left:3px solid rgba(0,245,212,0.5); padding:1rem 1.4rem;">
    <p style="color:#FFFFFF !important; margin:0; font-weight:700;">🗄️ Active Dataset: {source_label}</p>
    <p style="color:#8BA0BD !important; margin:0.25rem 0 0 0; font-size:0.84rem;">
        Powering {len(career_df)} occupational profiles with standardized technical & soft skills across 7 career domains.
    </p>
</div>
""", unsafe_allow_html=True)

render_futuristic_footer()
