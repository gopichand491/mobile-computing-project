"""
SkillMatch – Page 17: AI Voice Assistant
Supports Telugu (తెలుగు) and English career guidance via voice recording,
browser speech dictation helpers, Gemini multimodal audio transcription,
and spoken TTS responses (gTTS + optional browser SpeechSynthesis).
"""

import html
import os
import sys
import json
import streamlit as st
import streamlit.components.v1 as components

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from database.db_setup import setup_database
setup_database()

css_path = os.path.join(ROOT, "assets", "styles", "style.css")
if os.path.exists(css_path):
    with open(css_path, "r", encoding="utf-8", errors="replace") as f:
        st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)

from assets.premium_ui import inject_premium_ui, premium_header, neon_divider
inject_premium_ui("voice")

from modules.student_registration import get_student_by_id, get_student_skills
from modules.ai_chatbot import get_api_credentials
from modules.voice_assistant import (
    SUPPORTED_LANGUAGES,
    transcribe_audio_gemini,
    voice_chat,
    get_voice_history,
)

# ── Header ────────────────────────────────────────────────────────────────────
premium_header(
    "AI Voice Assistant",
    "Ask career questions by voice or text in English or Telugu (తెలుగు) and hear spoken AI guidance.",
    "🎙️",
)
neon_divider()

student_id = st.session_state.get("student_id")
student = get_student_by_id(student_id) if student_id else None
student_skills = [s["skill_name"] for s in get_student_skills(student_id)] if student_id else []

creds = get_api_credentials()
gemini_key = creds.get("gemini_key") or ""

# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("### 🎙️ Voice Settings")
    language = st.selectbox("🌐 Assistant Language", list(SUPPORTED_LANGUAGES.keys()), index=0)
    auto_speak = st.checkbox("🔊 Auto-play Voice Response", value=True)
    st.markdown("---")
    if gemini_key:
        st.success("🟢 Gemini Live Voice & Transcription Active")
    else:
        st.info("⚡ Built-in Local AI + gTTS Voice Active (Add Gemini key in AI Assistant for live voice transcription & Telugu Gemini reasoning)")

    if student:
        st.caption(f"👤 Active Profile: **{student['name']}**")
        if student_skills:
            st.caption(f"🧰 Skills: {', '.join(student_skills[:5])}{'…' if len(student_skills) > 5 else ''}")
    else:
        st.warning("Log in via Registration or Demo button on Home to save voice Q&A history.")
        if st.button("📝 Go to Registration / Demo", key="voice_goto_reg", use_container_width=True):
            st.switch_page("pages/2_Registration.py")

is_telugu = SUPPORTED_LANGUAGES.get(language, "en") == "te"

# ── Tabs ──────────────────────────────────────────────────────────────────────
tab_ask, tab_history = st.tabs(["🎙️ Voice Career Q&A", "📜 Voice History"])

with tab_ask:
    st.markdown("""
    <div class="glass-card" style="padding:1rem 1.4rem; border-left:4px solid #00D4FF; margin-bottom:1rem;">
        <p style="color:#E0ECF8; margin:0; font-size:0.92rem;">
            <strong>🎙️ Speak or Type:</strong> Record directly with the microphone below (transcribed by Gemini AI in
            English or తెలుగు), use the live browser voice-to-text widget, or type a question and hear spoken guidance.
        </p>
    </div>
    """, unsafe_allow_html=True)

    c_mic, c_browser = st.columns(2)
    audio_input = None
    with c_mic:
        st.markdown("#### 🎤 Record Audio (Server + Gemini STT)")
        try:
            audio_input = st.audio_input(
                "Tap the mic icon to record your question",
                key="voice_mic_input",
            )
        except Exception:
            st.info("Use text input or the browser mic widget to ask questions.")

    with c_browser:
        st.markdown("#### 🌐 Browser Live Dictation Helper")
        speech_locale = "te-IN" if is_telugu else "en-US"
        components.html(f"""
        <div style="background:rgba(10,22,40,0.75); border:1px solid rgba(0,212,255,0.25);
                    border-radius:10px; padding:12px; color:#E0ECF8; font-family:Inter,sans-serif;">
            <button id="recBtn" onclick="startDictation()" style="
                background:linear-gradient(135deg,#00D4FF,#7B2FFF); color:white; border:none;
                border-radius:8px; padding:8px 14px; font-weight:700; cursor:pointer; width:100%;">
                🎙️ Dictate ({speech_locale}) — Copy to Box Below
            </button>
            <p id="dictOut" style="font-size:12px; color:#90CAF9; margin:8px 0 0 0; min-height:24px;">
                Works in Chrome / Edge. Copy recognized text into the question box below.
            </p>
        </div>
        <script>
        function startDictation() {{
            const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
            const out = document.getElementById('dictOut');
            if (!SpeechRecognition) {{
                out.innerText = 'Web Speech API not supported in this browser; use the microphone recorder on the left.';
                return;
            }}
            const recog = new SpeechRecognition();
            recog.lang = '{speech_locale}';
            recog.interimResults = false;
            out.innerText = 'Listening ({speech_locale})... Speak now.';
            recog.onresult = function(e) {{
                const text = e.results[0][0].transcript;
                out.innerText = 'Captured: "' + text + '" (copied if allowed)';
                if (navigator.clipboard) navigator.clipboard.writeText(text).catch(()=>{{}});
            }};
            recog.onerror = function(e) {{
                out.innerText = 'Mic error: ' + e.error + '. You can use the recorder on the left or type below.';
            }};
            recog.start();
        }}
        </script>
        """, height=110)

    # Starter prompt chips
    st.markdown("#### 💡 Quick Career Prompts")
    starters = (
        [
            "నా skills కి ఏ career best?",
            "Data Scientist కావడానికి ఏ skills నేర్చుకోవాలి?",
            "Interview లో ఎలా బాగా చెప్పాలి?",
        ]
        if is_telugu
        else [
            "What careers best match my skills?",
            "What skill gaps should I learn next?",
            "How should I prepare for technical interviews?",
        ]
    )
    q_cols = st.columns(len(starters))
    clicked_starter = None
    for idx, (col, prompt_txt) in enumerate(zip(q_cols, starters)):
        with col:
            if st.button(prompt_txt, key=f"starter_{idx}_{'te' if is_telugu else 'en'}", use_container_width=True):
                clicked_starter = prompt_txt

    text_input = st.text_area(
        "✍️ Or type / paste your question here:",
        placeholder=(
            "ఉదాహరణ: Data Analyst కావాలంటే ఏ skills నేర్చుకోవాలి?"
            if is_telugu
            else "e.g., What roadmap should I follow to become a Data Scientist?"
        ),
        height=90,
        key="voice_text_box",
    )

    c_ask, c_clr = st.columns([3, 1])
    with c_ask:
        ask_btn = st.button("🚀 Ask AI Voice Assistant", type="primary", use_container_width=True)
    with c_clr:
        if st.button("🗑️ Clear Display", use_container_width=True):
            st.session_state.pop("last_voice_result", None)
            st.rerun()

    # Determine incoming prompt
    active_question = None
    if clicked_starter:
        active_question = clicked_starter
    elif ask_btn:
        if audio_input is not None:
            raw_audio = audio_input.read() if hasattr(audio_input, "read") else bytes(audio_input)
            if raw_audio:
                if gemini_key:
                    with st.spinner("🎧 Transcribing your voice via Gemini AI…"):
                        active_question = transcribe_audio_gemini(
                            raw_audio,
                            mime_type="audio/wav",
                            api_key=gemini_key,
                            language=language,
                        )
                    if not active_question:
                        st.warning("⚠️ Could not transcribe audio clearly. Trying typed box if provided.")
                else:
                    st.warning("⚠️ Configure a Gemini API key in AI Career Assistant to transcribe uploaded mic recordings, or type/use browser dictation.")
        if not active_question:
            active_question = text_input.strip()
        if not active_question:
            st.error("❌ Please record audio or enter a question first.")

    if active_question:
        with st.spinner("🤔 Generating personalized career response & voice audio…"):
            res = voice_chat(
                transcript=active_question,
                student_id=student_id,
                language=language,
                api_key=gemini_key,
            )
        st.session_state["last_voice_result"] = {
            "question": active_question,
            "language": language,
            "lang_code": SUPPORTED_LANGUAGES.get(language, "en"),
            "response_text": res["response_text"],
            "audio_bytes": res["audio_bytes"],
            "source": res["source"],
        }

    # Display latest conversation result
    last = st.session_state.get("last_voice_result")
    if last and last.get("response_text"):
        neon_divider()
        src_badge = "✨ Gemini AI" if last["source"] == "gemini" else "⚡ Built-in Career AI"
        safe_q = html.escape(last["question"])

        st.markdown(f"""
        <div class="glass-card" style="padding:1rem 1.3rem; border-left:4px solid #00D4FF; margin-bottom:0.8rem;">
            <p style="color:#00D4FF; margin:0 0 0.3rem 0; font-size:0.78rem; font-weight:700; text-transform:uppercase;">
                🗣️ You ({html.escape(last['language'])})
            </p>
            <p style="color:#FFFFFF; margin:0; font-size:1rem;">{safe_q}</p>
        </div>
        """, unsafe_allow_html=True)

        st.markdown(f"""
        <div class="glass-card" style="padding:1rem 1.3rem; border-left:4px solid #00F5D4; margin-bottom:0.8rem;">
            <p style="color:#00F5D4; margin:0 0 0.4rem 0; font-size:0.78rem; font-weight:700; text-transform:uppercase;">
                🤖 SkillMatch AI Assistant ({src_badge})
            </p>
        </div>
        """, unsafe_allow_html=True)
        st.markdown(last["response_text"])

        if last.get("audio_bytes"):
            st.markdown("#### 🔊 Spoken Response")
            try:
                st.audio(last["audio_bytes"], format="audio/mp3", autoplay=auto_speak)
            except TypeError:
                st.audio(last["audio_bytes"], format="audio/mp3")
            st.download_button(
                "⬇️ Download Voice Answer (MP3)",
                data=last["audio_bytes"],
                file_name=f"skillmatch_voice_{last['lang_code']}.mp3",
                mime="audio/mpeg",
            )
        else:
            st.info("🔊 Server MP3 synthesis unavailable offline — you can click the Browser Speak button below:")
            spoken_js = json.dumps(last["response_text"][:700])
            tts_locale = "te-IN" if last["lang_code"] == "te" else "en-US"
            components.html(f"""
            <button onclick="speakNow()" style="
                background:rgba(0,245,212,0.15); color:#00F5D4; border:1px solid #00F5D4;
                border-radius:8px; padding:8px 16px; font-weight:700; cursor:pointer;">
                🔊 Speak Response in Browser ({tts_locale})
            </button>
            <script>
            function speakNow() {{
                const u = new SpeechSynthesisUtterance({spoken_js});
                u.lang = '{tts_locale}';
                window.speechSynthesis.cancel();
                window.speechSynthesis.speak(u);
            }}
            </script>
            """, height=55)

# ── History tab ───────────────────────────────────────────────────────────────
with tab_history:
    st.markdown("### 📜 Recent Voice Interactions")
    if not student_id:
        st.info("Log in via Registration or the Home Demo button to persist your voice interaction history in SQLite.")
    else:
        history = get_voice_history(student_id, limit=20)
        if not history:
            st.info("No saved voice conversations yet. Ask a question in the **Voice Career Q&A** tab!")
        else:
            for item in history:
                ts = str(item.get("created_at", ""))[:16].replace("T", " ")
                lang_label = item.get("language", "English")
                q_preview = (item.get("transcript") or "")[:65]
                with st.expander(f"🕐 {ts} | 🌐 {lang_label} | {q_preview}"):
                    st.markdown(f"**🗣️ You:** {item.get('transcript', '')}")
                    st.markdown(f"**🤖 AI:** {item.get('response_text', '')}")
