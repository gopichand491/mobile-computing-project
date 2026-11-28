"""
SkillMatch – Page 17: AI Voice Assistant
Full-featured bilingual (English & Telugu / తెలుగు) voice career assistant:
  - 16 kHz PCM microphone recording (`st.audio_input`) with format validation
  - Dual Speech-to-Text: Gemini multimodal audio + SpeechRecognition fallback (en-IN / te-IN)
  - Multi-turn context-aware AI career mentoring integrated with student's SQLite profile
  - gTTS MP3 audio responses with Auto-Play, Replay, Stop, Download & browser TTS fallback
  - Recognized speech verification box, browser live dictation helper & SQLite history
"""

import hashlib
import html
import json
import os
import sys
from datetime import datetime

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

from modules.ai_chatbot import get_api_credentials, is_plausible_gemini_key
from modules.student_registration import get_student_by_id, get_student_skills
from modules.voice_assistant import (
    SUPPORTED_LANGUAGES,
    get_voice_history,
    synthesize_speech_detailed,
    transcribe_audio,
    voice_chat,
)

# ── Session state defaults ────────────────────────────────────────────────────
for k, default in [
    ("voice_chat_history", []),
    ("voice_recognized_text", ""),
    ("voice_stt_engine", ""),
    ("voice_stt_error", ""),
    ("voice_last_audio_hash", ""),
    ("voice_audio_active", False),
    ("voice_audio_nonce", 0),
]:
    if k not in st.session_state:
        st.session_state[k] = default

# ── Header ────────────────────────────────────────────────────────────────────
premium_header(
    "AI Voice Assistant",
    "Speak naturally in English or Telugu (తెలుగు) — get intelligent career guidance and spoken audio answers.",
    "🎙️",
)
neon_divider()

student_id = st.session_state.get("student_id")
student = get_student_by_id(student_id) if student_id else None
student_skills = [s["skill_name"] for s in get_student_skills(student_id)] if student_id else []

creds = get_api_credentials()
gemini_key = creds.get("gemini_key") or ""

# ── Sidebar Controls & API Settings ───────────────────────────────────────────
with st.sidebar:
    st.markdown("### 🎙️ Voice Controls")
    language = st.selectbox(
        "🌐 Language (భాష)",
        list(SUPPORTED_LANGUAGES.keys()),
        index=0,
        key="voice_lang_select",
    )
    auto_submit_mic = st.checkbox(
        "⚡ Auto-Ask After Recording",
        value=True,
        help="Automatically ask the AI right after speech recognition finishes. Uncheck to verify/edit recognized text first.",
    )
    voice_mode = st.checkbox(
        "🔊 Voice Response (Auto-Play)",
        value=True,
        help="Automatically speak AI answers using Telugu/English voice audio.",
    )

    st.markdown("---")
    if gemini_key:
        st.success("🟢 Gemini Live AI & Audio STT Active")
    else:
        st.info("⚡ Free Speech Recognition + Built-in Local AI + gTTS Voice Active")

    with st.expander("⚙️ Configure Gemini API Key (Optional)", expanded=False):
        st.caption("For Gemini multimodal Telugu/English voice understanding & cloud reasoning:")
        new_key = st.text_input(
            "Gemini API Key",
            type="password",
            placeholder="AIzaSy...",
            value=gemini_key,
            key="voice_sidebar_key_input",
        )
        save_sec = st.checkbox("Save to `.streamlit/secrets.toml`", value=True, key="voice_save_secrets")
        c_k1, c_k2 = st.columns(2)
        with c_k1:
            if st.button("💾 Activate", key="voice_activate_key", width="stretch"):
                clean_k = new_key.strip().strip('"').strip("'")
                if not is_plausible_gemini_key(clean_k):
                    st.error("Enter a valid Google Gemini API key (e.g., AIzaSy...).")
                else:
                    st.session_state["GEMINI_API_KEY"] = clean_k
                    st.session_state["custom_gemini_key"] = clean_k
                    if save_sec:
                        try:
                            sec_dir = os.path.join(ROOT, ".streamlit")
                            os.makedirs(sec_dir, exist_ok=True)
                            with open(os.path.join(sec_dir, "secrets.toml"), "w", encoding="utf-8") as sf:
                                sf.write(f'# SkillMatch Streamlit Secrets\nGEMINI_API_KEY = "{clean_k}"\n')
                        except Exception:
                            pass
                    st.success("Activated!")
                    st.rerun()
        with c_k2:
            if gemini_key and st.button("🔄 Reset", key="voice_reset_key", width="stretch"):
                st.session_state.pop("GEMINI_API_KEY", None)
                st.session_state.pop("custom_gemini_key", None)
                st.rerun()

    st.markdown("---")
    if student:
        st.caption(f"👤 Profile: **{student['name']}**")
        st.caption(f"🎓 {student.get('degree') or student.get('education_level') or 'Student'}")
        if student_skills:
            st.caption(f"🧰 Skills: {', '.join(student_skills[:5])}{'…' if len(student_skills) > 5 else ''}")
    else:
        st.warning("Log in via Registration or Demo button on Home to save history & get full personalization.")
        if st.button("📝 Registration / Demo Login", key="voice_goto_reg", width="stretch"):
            st.switch_page("pages/2_Registration.py")

lang_code = SUPPORTED_LANGUAGES.get(language, "en")
is_telugu = lang_code == "te"
speech_locale = "te-IN" if is_telugu else "en-IN"

# ── Top Language & Mode Status Banner ─────────────────────────────────────────
st.markdown(f"""
<div class="glass-card" style="padding:0.95rem 1.3rem; border-left:4px solid #00D4FF; margin-bottom:1rem;
     display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px;">
    <div>
        <span style="color:#00D4FF; font-weight:700; font-size:0.95rem;">
            🌐 Active Mode: {"Telugu (తెలుగు)" if is_telugu else "English"}
        </span>
        <span style="color:#B0C4DE; font-size:0.85rem; margin-left:10px;">
            {"మీరు తెలుగులో మాట్లాడవచ్చు లేదా టైప్ చేయవచ్చు — AI తెలుగులో జవాబిచ్చి వినిపిస్తుంది." if is_telugu else "Tap the mic to speak, verify recognized text, and hear spoken AI career guidance."}
        </span>
    </div>
    <div>
        <span style="background:rgba(0,245,212,0.12); color:#00F5D4; border:1px solid rgba(0,245,212,0.3);
              padding:3px 10px; border-radius:14px; font-size:0.78rem; font-weight:700;">
            {"🟢 Gemini Live AI" if gemini_key else "⚡ Built-in AI + Free STT"}
        </span>
    </div>
</div>
""", unsafe_allow_html=True)

# ── Helper to run a question turn ─────────────────────────────────────────────
def _submit_voice_question(question_text: str, stt_label: str = "Typed / Prompt") -> None:
    """Run AI response + TTS generation, update multi-turn session history & audio state."""
    history_payload = [
        {"role": m["role"], "content": m["content"]}
        for m in st.session_state["voice_chat_history"]
    ]
    res = voice_chat(
        transcript=question_text,
        student_id=student_id,
        language=language,
        api_key=gemini_key,
        conversation_history=history_payload,
    )
    now_str = datetime.now().strftime("%H:%M")
    st.session_state["voice_chat_history"].append({
        "role": "user",
        "content": question_text,
        "language": language,
        "stt_engine": stt_label,
        "time": now_str,
    })
    st.session_state["voice_chat_history"].append({
        "role": "assistant",
        "content": res["response_text"],
        "language": language,
        "lang_code": lang_code,
        "source": res["source"],
        "audio_bytes": res["audio_bytes"],
        "ai_error": res.get("ai_error", ""),
        "tts_error": res.get("tts_error", ""),
        "time": now_str,
    })
    st.session_state["voice_audio_active"] = bool(voice_mode and res["audio_bytes"])
    st.session_state["voice_audio_nonce"] += 1


# ── Main Tabs ─────────────────────────────────────────────────────────────────
tab_live, tab_sqlite_hist = st.tabs(["🎙️ Voice Assistant", "📜 Saved History (SQLite)"])

with tab_live:
    # 1. Voice Input Section
    col_mic, col_dict = st.columns(2)

    with col_mic:
        st.markdown("#### 🎤 1. Speak Using Microphone")
        st.caption("Allow browser microphone permission → Click mic to start → Click stop when finished.")
        try:
            audio_file = st.audio_input(
                "Record your voice question (English or తెలుగు)" if is_telugu else "Record your voice question",
                sample_rate=16000,
                key="voice_mic_input",
            )
        except TypeError:
            audio_file = st.audio_input("Record your voice question", key="voice_mic_input")
        except Exception as mic_err:
            audio_file = None
            st.error(f"Microphone widget unavailable in this browser/environment: {mic_err}")

        if audio_file is not None:
            audio_bytes = audio_file.getvalue() if hasattr(audio_file, "getvalue") else bytes(audio_file)
            audio_hash = hashlib.sha256(audio_bytes).hexdigest()
            declared_mime = getattr(audio_file, "type", "audio/wav") or "audio/wav"

            st.caption(f"🟢 Recording ready ({len(audio_bytes):,} bytes, `{declared_mime}`)")

            if audio_hash != st.session_state["voice_last_audio_hash"]:
                st.session_state["voice_last_audio_hash"] = audio_hash
                with st.status("🎧 Processing speech & transcribing…", expanded=True) as st_box:
                    st.write(f"Checking audio format & normalizing to 16-bit PCM (`{language}`)…")
                    stt_res = transcribe_audio(
                        audio_bytes=audio_bytes,
                        mime_type=declared_mime,
                        api_key=gemini_key,
                        language=language,
                    )
                    if stt_res["text"]:
                        st.session_state["voice_recognized_text"] = stt_res["text"]
                        st.session_state["voice_text_area"] = stt_res["text"]
                        st.session_state["voice_stt_engine"] = stt_res["engine"]
                        st.session_state["voice_stt_error"] = ""
                        st.write(f"✅ Recognized via **{stt_res['engine']}**: “{stt_res['text']}”")
                        st_box.update(label="✅ Speech recognized!", state="complete", expanded=False)

                        if auto_submit_mic:
                            with st.spinner("🤖 Generating personalized career guidance & voice audio…"):
                                _submit_voice_question(stt_res["text"], stt_label=stt_res["engine"])
                    else:
                        st.session_state["voice_stt_engine"] = ""
                        st.session_state["voice_stt_error"] = stt_res["error"]
                        st_box.update(label="⚠️ Could not recognize speech", state="error", expanded=True)

            elif st.button("🔄 Re-transcribe Current Recording", key="voice_retranscribe", width="stretch"):
                with st.spinner("🔄 Re-running Speech-to-Text…"):
                    stt_res = transcribe_audio(
                        audio_bytes=audio_bytes,
                        mime_type=declared_mime,
                        api_key=gemini_key,
                        language=language,
                    )
                if stt_res["text"]:
                    st.session_state["voice_recognized_text"] = stt_res["text"]
                    st.session_state["voice_text_area"] = stt_res["text"]
                    st.session_state["voice_stt_engine"] = stt_res["engine"]
                    st.session_state["voice_stt_error"] = ""
                else:
                    st.session_state["voice_stt_error"] = stt_res["error"]

    with col_dict:
        st.markdown("#### 🌐 Alternative: Live Browser Dictation")
        st.caption(f"Live Chrome/Edge Web Speech API ({speech_locale}) — copies speech to paste below.")
        components.html(f"""
        <div style="background:rgba(10,22,40,0.75); border:1px solid rgba(0,212,255,0.25);
                    border-radius:10px; padding:12px; color:#E0ECF8; font-family:Inter,sans-serif;">
            <button id="recBtn" onclick="startDictation()" style="
                background:linear-gradient(135deg,#00D4FF,#7B2FFF); color:white; border:none;
                border-radius:8px; padding:9px 14px; font-weight:700; cursor:pointer; width:100%;">
                🎙️ Live Dictate ({speech_locale})
            </button>
            <p id="dictOut" style="font-size:12px; color:#90CAF9; margin:8px 0 0 0; min-height:36px;">
                Optional alternative if using desktop Chrome/Edge. Speak, then paste into the box below.
            </p>
        </div>
        <script>
        function startDictation() {{
            const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
            const out = document.getElementById('dictOut');
            if (!SR) {{
                out.innerText = 'Web Speech API unsupported here. Use the microphone recorder on the left.';
                return;
            }}
            const recog = new SR();
            recog.lang = '{speech_locale}';
            recog.interimResults = false;
            out.innerText = '🔴 Listening ({speech_locale})... Speak now.';
            recog.onresult = function(e) {{
                const text = e.results[0][0].transcript;
                out.innerText = '✅ Recognized: "' + text + '" (copied to clipboard)';
                if (navigator.clipboard) navigator.clipboard.writeText(text).catch(()=>{{}});
            }};
            recog.onerror = function(e) {{
                out.innerText = '⚠️ Browser mic error: ' + e.error + '. Try the recorder on the left.';
            }};
            recog.start();
        }}
        </script>
        """, height=118)

    # Show Speech-to-Text verification or clear error banner
    if st.session_state["voice_stt_error"]:
        st.error(f"🎤 **Speech Recognition Issue:** {st.session_state['voice_stt_error']}")

    if st.session_state["voice_recognized_text"]:
        st.info(
            f"📝 **Recognized Speech** ({st.session_state.get('voice_stt_engine') or 'Voice'}): "
            f"**{st.session_state['voice_recognized_text']}**"
        )

    # 2. Quick Starter Prompts
    st.markdown("#### 💡 Quick Prompts")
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
    for idx, (col, prompt_txt) in enumerate(zip(q_cols, starters)):
        with col:
            if st.button(prompt_txt, key=f"voice_starter_{idx}_{lang_code}", width="stretch"):
                with st.spinner("🤔 Thinking & preparing voice response…"):
                    _submit_voice_question(prompt_txt, stt_label="Quick Prompt")
                st.rerun()

    # 3. Verified / Typed Question Box + Action Row
    text_question = st.text_area(
        "✍️ Verified Speech / Type Your Question:",
        placeholder=(
            "ఉదాహరణ: నేను Python మరియు SQL నేర్చుకున్నాను, నాకు ఏ career బాగుంటుంది?"
            if is_telugu
            else "e.g., Based on my current skills and learning progress, what should I learn next?"
        ),
        height=85,
        key="voice_text_area",
    )

    c_ask, c_clr = st.columns([3, 1])
    with c_ask:
        if st.button("🚀 Ask AI Voice Assistant", type="primary", key="voice_ask_btn", width="stretch"):
            clean_q = (text_question or "").strip()
            if not clean_q:
                st.error("❌ Please speak into the microphone or type a question first.")
            else:
                st.session_state["voice_recognized_text"] = clean_q
                with st.spinner("🤔 Generating personalized career advice & audio…"):
                    _submit_voice_question(clean_q, stt_label=st.session_state.get("voice_stt_engine") or "Text Input")
                st.rerun()
    with c_clr:
        if st.button("🗑️ Clear Conversation", key="voice_clear_conv", width="stretch"):
            st.session_state["voice_chat_history"] = []
            st.session_state["voice_recognized_text"] = ""
            st.session_state["voice_stt_engine"] = ""
            st.session_state["voice_stt_error"] = ""
            st.session_state["voice_audio_active"] = False
            st.session_state["voice_audio_nonce"] += 1
            st.rerun()

    # 4. Audio Player Controls for Latest AI Response
    history_msgs = st.session_state["voice_chat_history"]
    latest_ai = next((m for m in reversed(history_msgs) if m["role"] == "assistant"), None)

    if latest_ai:
        neon_divider()
        st.markdown("### 💬 Conversation & Voice Playback")

        if latest_ai.get("ai_error"):
            st.warning(f"⚠️ **AI Notice:** {latest_ai['ai_error']}")

        if latest_ai.get("tts_error"):
            st.warning(f"🔇 **Text-to-Speech Notice:** {latest_ai['tts_error']}")

        latest_audio = latest_ai.get("audio_bytes") or b""
        if latest_audio:
            c_play, c_stop, c_dl = st.columns([1.2, 1.2, 1.6])
            with c_play:
                if st.button("🔁 Play / Replay Audio", key=f"replay_{st.session_state['voice_audio_nonce']}", width="stretch"):
                    st.session_state["voice_audio_active"] = True
                    st.session_state["voice_audio_nonce"] += 1
                    st.rerun()
            with c_stop:
                if st.button("⏹️ Stop Audio", key="voice_stop_audio", width="stretch"):
                    st.session_state["voice_audio_active"] = False
                    st.session_state["voice_audio_nonce"] += 1
                    components.html("""
                    <script>
                    try {
                        if (window.parent && window.parent.speechSynthesis) window.parent.speechSynthesis.cancel();
                        document.querySelectorAll('audio').forEach(a => { a.pause(); a.currentTime = 0; });
                        if (window.parent && window.parent.document) {
                            window.parent.document.querySelectorAll('audio').forEach(a => { a.pause(); a.currentTime = 0; });
                        }
                    } catch(e) {}
                    </script>
                    """, height=1)
            with c_dl:
                st.download_button(
                    "⬇️ Download Spoken MP3",
                    data=latest_audio,
                    file_name=f"skillmatch_voice_{latest_ai.get('lang_code', 'en')}.mp3",
                    mime="audio/mpeg",
                    width="stretch",
                )

            try:
                st.audio(
                    latest_audio,
                    format="audio/mp3",
                    autoplay=bool(st.session_state["voice_audio_active"]),
                )
            except TypeError:
                st.audio(latest_audio, format="audio/mp3")
        else:
            # Browser SpeechSynthesis fallback button when gTTS is offline/unavailable
            st.info("🔊 Server MP3 unavailable offline — click below to speak response in browser:")
            spoken_js = json.dumps(latest_ai["content"][:700])
            tts_loc = "te-IN" if latest_ai.get("lang_code") == "te" else "en-IN"
            c_br1, c_br2 = st.columns(2)
            with c_br1:
                components.html(f"""
                <button onclick="speakNow()" style="
                    background:rgba(0,245,212,0.15); color:#00F5D4; border:1px solid #00F5D4;
                    border-radius:8px; padding:8px 16px; font-weight:700; cursor:pointer; width:100%;">
                    🔊 Play Browser Speech ({tts_loc})
                </button>
                <script>
                function speakNow() {{
                    const u = new SpeechSynthesisUtterance({spoken_js});
                    u.lang = '{tts_loc}';
                    window.speechSynthesis.cancel();
                    window.speechSynthesis.speak(u);
                }}
                </script>
                """, height=50)
            with c_br2:
                components.html("""
                <button onclick="window.speechSynthesis.cancel()" style="
                    background:rgba(255,82,82,0.15); color:#FF8A80; border:1px solid #FF8A80;
                    border-radius:8px; padding:8px 16px; font-weight:700; cursor:pointer; width:100%;">
                    ⏹️ Stop Browser Speech
                </button>
                """, height=50)

        # Render full multi-turn conversation thread
        for msg in history_msgs:
            if msg["role"] == "user":
                safe_u = html.escape(msg["content"])
                meta = html.escape(f"{msg.get('language', '')} · {msg.get('stt_engine', '')} · {msg.get('time', '')}")
                st.markdown(f"""
                <div class="glass-card" style="padding:0.9rem 1.2rem; border-left:4px solid #00D4FF; margin:0.6rem 0;">
                    <p style="color:#00D4FF; margin:0 0 0.25rem 0; font-size:0.75rem; font-weight:700;">
                        🗣️ YOU &nbsp;({meta})
                    </p>
                    <p style="color:#FFFFFF; margin:0; font-size:0.98rem;">{safe_u}</p>
                </div>
                """, unsafe_allow_html=True)
            else:
                src_label = "✨ Gemini AI" if msg.get("source") == "gemini" else "⚡ Built-in Career AI"
                st.markdown(f"""
                <div class="glass-card" style="padding:0.9rem 1.2rem; border-left:4px solid #00F5D4; margin:0.4rem 0 0.2rem 0;">
                    <p style="color:#00F5D4; margin:0; font-size:0.75rem; font-weight:700;">
                        🤖 SKILLMATCH VOICE AI &nbsp;({src_label} · {html.escape(msg.get('time', ''))})
                    </p>
                </div>
                """, unsafe_allow_html=True)
                st.markdown(msg["content"])

# ── SQLite Persistent History Tab ─────────────────────────────────────────────
with tab_sqlite_hist:
    st.markdown("### 📜 Saved Voice Q&A History (SQLite)")
    if not student_id:
        st.info("Log in via Registration or the Home Demo button to save and browse your SQLite voice history.")
    else:
        saved = get_voice_history(student_id, limit=25)
        if not saved:
            st.info("No saved voice interactions yet. Ask a question in the **Voice Assistant** tab!")
        else:
            for idx, item in enumerate(saved):
                ts = str(item.get("created_at", ""))[:16].replace("T", " ")
                lang_lbl = item.get("language", "English")
                preview = (item.get("transcript") or "")[:65]
                with st.expander(f"🕐 {ts} | 🌐 {lang_lbl} | {preview}"):
                    st.markdown(f"**🗣️ You:** {item.get('transcript', '')}")
                    st.markdown(f"**🤖 AI:** {item.get('response_text', '')}")
                    if st.button("🔊 Listen to This Answer", key=f"hist_tts_{idx}"):
                        lcode = SUPPORTED_LANGUAGES.get(lang_lbl, "en")
                        tts_out = synthesize_speech_detailed(item.get("response_text", ""), lcode)
                        if tts_out["audio_bytes"]:
                            st.audio(tts_out["audio_bytes"], format="audio/mp3", autoplay=True)
                        else:
                            st.warning(f"Audio synthesis failed: {tts_out['error']}")
