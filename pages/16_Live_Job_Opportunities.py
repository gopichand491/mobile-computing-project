"""
Page 16 – Live Job Opportunities
Displays REAL job listings from Remotive, Arbeitnow, and The Muse.
Skill-match scores are computed transparently from the student's SQLite profile.
No fabricated jobs – network errors show honest notices.
"""

import os
import sys
import html
import streamlit as st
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
inject_premium_ui("jobs")

from modules.student_registration import get_student_by_id, get_student_skills
from modules.job_opportunities import SUPPORTED_JOB_TYPES, fetch_all_jobs, clear_job_cache

premium_header(
    "Live Job Opportunities",
    "Real-time tech job listings from Remotive, Arbeitnow & The Muse — matched to your skills.",
    "💼"
)
neon_divider()

student_id = st.session_state.get("student_id")
student = get_student_by_id(student_id) if student_id else None
student_skills_rows = get_student_skills(student_id) if student_id else []
student_skills = [s["skill_name"] for s in student_skills_rows]

with st.sidebar:
    st.markdown("### 💼 Job Search Filters")
    keyword = st.text_input("🔍 Keyword Search", placeholder="e.g. Python, React, Data…")
    job_type_filter = st.selectbox("📋 Job Type", SUPPORTED_JOB_TYPES)
    min_match = st.slider("Minimum Skill Match %", 0, 80, 0, step=5)
    refresh = st.button("🔄 Refresh Listings", use_container_width=True)

    if student:
        st.markdown("---")
        st.caption(f"👤 **{student['name']}**")
        if student_skills:
            st.caption(f"🧰 Your skills: {', '.join(student_skills[:6])}{'…' if len(student_skills) > 6 else ''}")
    else:
        st.info("Log in to see your personalised skill-match scores on each listing.")

# Non-destructive fetch + filter (cache stores unfiltered results; refresh clears HTTP cache)
if refresh:
    clear_job_cache()

with st.spinner("Loading live listings from Remotive, Arbeitnow & The Muse…"):
    results = fetch_all_jobs(
        student_skills=student_skills,
        keyword_filter=keyword,
        job_type_filter=job_type_filter,
        min_match_pct=float(min_match),
        timeout=12,
    )
jobs = results.get("jobs", [])
sources_ok = results.get("sources_ok", [])
sources_failed = results.get("sources_failed", [])
total_fetched = results.get("total_fetched", 0)

# Status bar
col_s1, col_s2, col_s3, col_s4 = st.columns(4)
with col_s1:
    st.metric("📋 Listings Shown", len(jobs))
with col_s2:
    st.metric("🌐 Total Fetched", total_fetched)
with col_s3:
    st.metric("✅ Sources Live", f"{len(sources_ok)}/3")
with col_s4:
    avg_match = round(sum(j.get("match_pct", 0) for j in jobs) / len(jobs), 1) if jobs else 0
    st.metric("🎯 Avg Skill Match", f"{avg_match}%")

if sources_ok:
    st.caption(f"✅ Live data from: {', '.join(sources_ok)}")
if sources_failed:
    st.caption(f"⚠️ Could not reach: {', '.join(sources_failed)} (network/API may be temporarily unavailable)")

if not jobs and not sources_ok:
    st.error(
        "⚠️ Unable to reach any job listing API right now. This may be due to a network restriction "
        "in your environment. No fabricated listings are shown. "
        "Try again or check your internet connection."
    )
    st.stop()

if not jobs:
    st.warning("No listings matched your current filters. Try widening the search or reducing the minimum skill match.")
else:
    # Skill-match distribution chart
    if student_skills and len(jobs) >= 3:
        df_chart = pd.DataFrame([
            {"Title": j["title"][:35], "Match %": j["match_pct"], "Source": j["source"]}
            for j in jobs[:20]
        ])
        fig = px.bar(
            df_chart, x="Match %", y="Title", orientation="h",
            color="Source",
            color_discrete_map={"Remotive": "#00D4FF", "Arbeitnow": "#7B2FFF", "The Muse": "#00F5D4"},
            title="Top 20 Listings by Skill Match",
            range_x=[0, 100],
        )
        fig.update_layout(
            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
            font={"color": "#E0ECF8"}, title_font_color="#E0ECF8",
            legend_bgcolor="rgba(0,0,0,0)",
            height=460,
            margin=dict(l=10, r=10, t=40, b=10),
            yaxis=dict(autorange="reversed"),
        )
        st.plotly_chart(fig, use_container_width=True)

    neon_divider()
    st.markdown(f"### 📋 {len(jobs)} Job Listings")

    # Job cards
    for job in jobs:
        match_pct = job.get("match_pct", 0)
        match_color = "#00F5D4" if match_pct >= 60 else "#FFD700" if match_pct >= 30 else "#7B8FA3"
        source_colors = {
            "Remotive": "#00D4FF", "Arbeitnow": "#7B2FFF", "The Muse": "#00F5D4"
        }
        src_color = source_colors.get(job.get("source", ""), "#7B8FA3")
        type_icons = {
            "Internship / Fresher": "🎓", "Remote": "🌐",
            "Full-time": "💼", "Part-time": "⏰",
        }
        type_icon = type_icons.get(job.get("job_type", ""), "💼")

        safe_title = html.escape(job.get("title", ""))
        safe_company = html.escape(job.get("company", ""))
        safe_loc = html.escape(job.get("location", ""))
        safe_type = html.escape(job.get("job_type", ""))
        safe_elig = html.escape(job.get("eligibility", "Open (All Eligible Candidates)"))
        safe_src = html.escape(job.get("source", ""))
        safe_posted = html.escape(job.get("posted", ""))
        safe_desc = html.escape(html.unescape(job.get("description_snippet", ""))[:200])

        with st.container():
            st.markdown(f"""
            <div class="glass-card" style="padding:1.1rem 1.4rem; margin-bottom:0.9rem;
                         border-left:4px solid {match_color};">
                <div style="display:flex; justify-content:space-between; align-items:flex-start; flex-wrap:wrap; gap:0.5rem;">
                    <div style="flex:1; min-width:200px;">
                        <h4 style="color:#FFFFFF !important; margin:0 0 0.2rem 0; font-size:1.02rem;">
                            {safe_title}
                        </h4>
                        <p style="color:#B0C4DE; margin:0; font-size:0.88rem;">
                            🏢 <strong>{safe_company}</strong> &nbsp;|&nbsp;
                            📍 {safe_loc} &nbsp;|&nbsp;
                            {type_icon} {safe_type} &nbsp;|&nbsp;
                            <span style="color:{src_color}; font-weight:600;">📡 {safe_src}</span>
                        </p>
                        <p style="color:#90CAF9; margin:0.3rem 0 0 0; font-size:0.82rem;">
                            🎓 <strong>Eligibility:</strong> {safe_elig}
                            {"&nbsp;&nbsp;|&nbsp;&nbsp;📅 " + safe_posted if safe_posted else ""}
                        </p>
                    </div>
                    <div style="text-align:right; min-width:100px;">
                        <p style="color:{match_color}; font-size:1.6rem; font-weight:800; margin:0;">
                            {match_pct:.0f}%
                        </p>
                        <p style="color:#7B8FA3; margin:0; font-size:0.72rem; text-transform:uppercase;">Skill Match</p>
                    </div>
                </div>
                {"<p style='color:#8B9CB5; margin:0.6rem 0 0 0; font-size:0.84rem; line-height:1.45;'>" + safe_desc + "…</p>" if safe_desc else ""}
            </div>
            """, unsafe_allow_html=True)

            # Skills row + apply button
            c_skills, c_btn = st.columns([3, 1])
            with c_skills:
                if job.get("matched_skills"):
                    matched_badges = " ".join(
                        f'<span style="background:rgba(0,245,212,0.12); color:#00F5D4; '
                        f'font-size:0.72rem; padding:2px 8px; border-radius:12px; '
                        f'border:1px solid rgba(0,245,212,0.3); margin-right:3px;">✓ {sk}</span>'
                        for sk in job["matched_skills"][:6]
                    )
                    st.markdown(f"<div style='margin-top:-0.3rem;'>{matched_badges}</div>", unsafe_allow_html=True)
                if job.get("missing_skills"):
                    missing_badges = " ".join(
                        f'<span style="background:rgba(255,82,82,0.08); color:#FF8A80; '
                        f'font-size:0.72rem; padding:2px 8px; border-radius:12px; '
                        f'border:1px solid rgba(255,82,82,0.2); margin-right:3px;">◦ {sk}</span>'
                        for sk in job["missing_skills"][:5]
                    )
                    st.markdown(f"<div style='margin-top:3px;'>{missing_badges}</div>", unsafe_allow_html=True)
            with c_btn:
                if job.get("apply_url"):
                    st.link_button("Apply Now ↗", job["apply_url"], use_container_width=True)

            st.markdown("<div style='height:2px;'></div>", unsafe_allow_html=True)

# Source disclaimer
st.markdown("""
<div style="margin-top:2rem; padding:0.8rem 1rem; background:rgba(0,212,255,0.04);
            border:1px solid rgba(0,212,255,0.12); border-radius:8px;">
    <p style="color:#7B8FA3; margin:0; font-size:0.8rem;">
        📡 <strong style="color:#B0C4DE;">Data Sources:</strong>
        <a href="https://remotive.com" target="_blank" style="color:#00D4FF;">Remotive</a> |
        <a href="https://www.arbeitnow.com" target="_blank" style="color:#7B2FFF;">Arbeitnow</a> |
        <a href="https://www.themuse.com" target="_blank" style="color:#00F5D4;">The Muse</a>
        — All listings are real and fetched live. SkillMatch does not create or modify job postings.
        Skill-match scores are computed transparently from your profile.
    </p>
</div>
""", unsafe_allow_html=True)

render_futuristic_footer()
