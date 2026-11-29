"""
Page 13 – Smart AI Career Assistant Chatbot
Powered by both:
1. Built-in Local Career AI Mode (100% offline, zero-key fallback with SQLite & O*NET data)
2. Live Cloud AI (Google Gemini / OpenAI REST APIs) with secure Streamlit Secrets management.
"""

import hashlib
import streamlit as st
import os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from database.db_setup import setup_database
setup_database()

css_path = os.path.join(ROOT, "assets", "styles", "style.css")
if os.path.exists(css_path):
    with open(css_path, "r", encoding="utf-8", errors="replace") as f:
        st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)

from assets.premium_ui import inject_premium_ui, premium_header, neon_divider, glass_card, queue_sound, render_futuristic_footer
inject_premium_ui("ai_assistant")

from modules.ai_chatbot import (
    get_api_credentials,
    generate_ai_response,
    is_plausible_gemini_key,
    stream_text,
    test_gemini_connection,
)

# ── Header ────────────────────────────────────────────────────────────────────
premium_header("AI Career Assistant",
               "Your 24/7 personalized AI career mentor. Ask anything about skills, roadmaps, and jobs.", "🤖")
neon_divider()

# ── Session State for Chat ────────────────────────────────────────────────────
if "chat_messages" not in st.session_state:
    st.session_state.chat_messages = []

student_name = st.session_state.get("student_name")
student_id = st.session_state.get("student_id")
raw_target = st.session_state.get("selected_career")
target_career = raw_target if (raw_target and str(raw_target).strip().lower() != "none") else "Not Selected Yet"

# ── API Status & Configuration Check ──────────────────────────────────────────
creds = get_api_credentials()
key_sig = hashlib.sha256((creds.get("key") or "").encode("utf-8")).hexdigest()[:12] if creds.get("key") else ""
conn_state = st.session_state.get("gemini_conn_status")
if conn_state and conn_state.get("key_sig") != key_sig:
    conn_state = None
elif creds.get("provider") == "gemini" and creds.get("gemini_key") and conn_state is None and "PYTEST_CURRENT_TEST" not in os.environ:
    probe = test_gemini_connection(creds["gemini_key"])
    conn_state = {**probe, "key_sig": key_sig}
    st.session_state["gemini_conn_status"] = conn_state

# Sidebar Settings & Configuration
with st.sidebar:
    st.markdown("### 🤖 Assistant Settings")
    if creds["is_configured"] and creds["provider"] == "gemini":
        src_lbl = creds.get("source") or "secrets"
        if conn_state and conn_state.get("ok"):
            st.success(f"🟢 **Gemini Verified Live** (`{conn_state.get('model')}` · `{src_lbl}`)")
        elif conn_state and not conn_state.get("ok"):
            st.error(f"🔴 **Gemini Error:** {conn_state.get('error')}")
            st.info("⚡ **Built-in Local AI Fallback Ready**")
        else:
            st.warning(f"🟡 **Gemini Key Loaded** (`{src_lbl}` — unverified)")
    elif creds["is_configured"]:
        st.success("🟢 **OpenAI Live AI Configured**")
    else:
        st.info("⚡ **Built-in Local AI** (Active · No Gemini Key Configured)")

    if student_name:
        st.markdown(f"""
        <div style="background:rgba(0,245,212,0.06); border:1px solid rgba(0,245,212,0.3);
                    border-radius:8px; padding:0.6rem 0.8rem; margin:0.5rem 0;">
            <p style="color:#00F5D4; margin:0; font-size:0.75rem; font-weight:700;">PERSONALIZED CONTEXT</p>
            <p style="color:white; margin:0.2rem 0 0 0; font-size:0.88rem;">👤 <strong>{student_name}</strong></p>
            <p style="color:#7B8FA3; margin:0; font-size:0.75rem;">🎯 Target: <strong>{target_career}</strong></p>
        </div>
        """, unsafe_allow_html=True)
    else:
        st.info("💡 Log in via Registration page to enable fully personalized advice based on your skills!")

    if st.button("🗑️ Clear Chat History", use_container_width=True):
        st.session_state.chat_messages = []
        st.rerun()

    # Optional Live Cloud API Setup Expander
    with st.expander("⚙️ Connect Live Gemini / OpenAI API (Optional)", expanded=False):
        st.markdown("""
        Upgrade from Built-in Local AI to live cloud LLM responses anytime by entering your free API key from Google AI Studio:
        """)
        user_key = st.text_input(
            "Gemini API Key:",
            type="password",
            placeholder="AIzaSy...",
            value=st.session_state.get("GEMINI_API_KEY") or st.session_state.get("custom_gemini_key", "")
        )
        save_to_local_file = st.checkbox("💾 Save key to local `.streamlit/secrets.toml`", value=True)
        c_act1, c_act2 = st.columns(2)
        with c_act1:
            if st.button("🚀 Verify & Connect", use_container_width=True):
                clean_k = user_key.strip().strip('"').strip("'")
                if not is_plausible_gemini_key(clean_k):
                    st.error("⚠️ Invalid key format. Google Gemini keys start with 'AIzaSy' and are at least 20 characters.")
                else:
                    with st.spinner("Testing live Gemini API connection…"):
                        probe = test_gemini_connection(clean_k)
                    sig_k = hashlib.sha256(clean_k.encode("utf-8")).hexdigest()[:12]
                    st.session_state["gemini_conn_status"] = {**probe, "key_sig": sig_k}
                    if probe["ok"]:
                        st.session_state["GEMINI_API_KEY"] = clean_k
                        st.session_state["custom_gemini_key"] = clean_k
                        if save_to_local_file:
                            try:
                                sec_dir = os.path.join(ROOT, ".streamlit")
                                os.makedirs(sec_dir, exist_ok=True)
                                sec_file = os.path.join(sec_dir, "secrets.toml")
                                with open(sec_file, "w", encoding="utf-8") as sf:
                                    sf.write(f'# SkillMatch Streamlit Secrets\nGEMINI_API_KEY = "{clean_k}"\n')
                            except Exception:
                                pass
                        st.success(f"✅ Connected live to `{probe['model']}`!")
                        st.rerun()
                    else:
                        st.error(f"❌ Connection failed: {probe['error']}")
        with c_act2:
            if creds["is_configured"]:
                if st.button("🔄 Reset to Local AI", use_container_width=True):
                    st.session_state.pop("GEMINI_API_KEY", None)
                    st.session_state.pop("custom_gemini_key", None)
                    st.session_state.pop("gemini_conn_status", None)
                    sec_file = os.path.join(ROOT, ".streamlit", "secrets.toml")
                    if os.path.exists(sec_file):
                        try:
                            os.remove(sec_file)
                        except Exception:
                            pass
                    st.success("Switched to Built-in Local AI.")
                    st.rerun()

        if creds["provider"] == "gemini" and creds.get("gemini_key"):
            if st.button("🔌 Test Live Gemini API", use_container_width=True):
                with st.spinner("Sending live probe to Google Gemini…"):
                    probe = test_gemini_connection(creds["gemini_key"])
                st.session_state["gemini_conn_status"] = {**probe, "key_sig": key_sig}
                st.rerun()

        st.caption("Get a free key at [Google AI Studio](https://aistudio.google.com/app/apikey). Configure in `.streamlit/secrets.toml`, Streamlit Cloud Secrets, or `GEMINI_API_KEY` env var.")


# ── Welcome Banner with Personalized Context ──────────────────────────────────
greeting_name = f", <strong>{student_name}</strong>" if student_name else ""
if creds["provider"] == "gemini" and conn_state and conn_state.get("ok"):
    mode_tag = f"🟢 <strong>Gemini Live Connected</strong> ({conn_state.get('model')})"
elif creds["is_configured"] and creds["provider"] == "openai":
    mode_tag = "🟢 <strong>OpenAI Live AI Active</strong>"
else:
    mode_tag = "⚡ <strong>Built-in Local Career AI Active</strong> (Fallback Ready)"

st.markdown(f"""
<div class="glass-card" style="padding:1rem 1.4rem; margin-bottom:1.2rem; border-left:3px solid #00F5D4;">
    <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
        <p style="color:#FFFFFF !important; margin:0; font-size:1.05rem;">
            👋 Hello{greeting_name}! I am your <b>SkillMatch AI Career Mentor</b>.
        </p>
        <span style="font-size:0.8rem; color:#00D4FF;">{mode_tag}</span>
    </div>
    <p style="color:#7B8FA3 !important; margin:0.3rem 0 0 0; font-size:0.88rem;">
        Ask me about recommended career paths, skill gaps, learning roadmaps, programming doubts, interview preparation, or portfolio projects!
    </p>
</div>
""", unsafe_allow_html=True)


# ── Quick Suggestion Chips ────────────────────────────────────────────────────
st.markdown("##### 💡 Suggested Questions")
sug_col1, sug_col2 = st.columns(2)

selected_prompt = None
with sug_col1:
    if st.button("🎯 What career paths best match my current skills?", use_container_width=True):
        selected_prompt = "What career paths best match my current skills and academic profile?"
    if st.button(f"📉 What skill gaps do I need to bridge for {target_career}?", use_container_width=True):
        selected_prompt = f"What specific skill gaps do I have for {target_career}, and how should I start bridging them?"

with sug_col2:
    if st.button("🗺️ Give me a 3-month roadmap to master Python & ML", use_container_width=True):
        selected_prompt = "Provide a structured, step-by-step 3-month learning roadmap to master Python, SQL, and Machine Learning from scratch."
    if st.button("💼 What are top interview questions for entry-level tech roles?", use_container_width=True):
        selected_prompt = "What are the most frequent technical and HR interview questions asked to B.Tech students for entry-level software/data roles?"


# ── Render Existing Chat History ──────────────────────────────────────────────
chat_container = st.container()

with chat_container:
    for msg in st.session_state.chat_messages:
        if msg["role"] == "user":
            with st.chat_message("user", avatar="👤"):
                st.markdown(msg["content"])
        else:
            with st.chat_message("assistant", avatar="🤖"):
                st.markdown(msg["content"])


# ── Chat Input Processing ─────────────────────────────────────────────────────
user_input = st.chat_input("Ask a question about careers, skills, or programming...")

prompt_to_process = selected_prompt or user_input

if prompt_to_process:
    # 1. Render user message
    with chat_container:
        with st.chat_message("user", avatar="👤"):
            st.markdown(prompt_to_process)

    # 2. Add to session history
    st.session_state.chat_messages.append({"role": "user", "content": prompt_to_process})

    # 3. Generate AI response (handles both Cloud & Local fallback seamlessly)
    with chat_container:
        with st.chat_message("assistant", avatar="🤖"):
            with st.spinner("SkillMatch AI is thinking..."):
                try:
                    response_text = generate_ai_response(
                        user_query=prompt_to_process,
                        chat_history=st.session_state.chat_messages[:-1],
                        student_id=student_id,
                    )
                    # Typewriter animation
                    st.write_stream(stream_text(response_text))
                    st.session_state.chat_messages.append({"role": "assistant", "content": response_text})
                    queue_sound("notification")

                except Exception as e:
                    queue_sound("error")
                    st.error(f"⚠️ Error generating response: {e}")

render_futuristic_footer()
