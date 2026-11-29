"""
SkillMatch – Page 17: AI Voice Assistant
Full-featured bilingual (English & Telugu / తెలుగు) voice career assistant:
  - Microphone recording (`st.audio_input`, 16 kHz PCM WAV) + audio file upload fallback
  - Real-time audio telemetry verification (format, sample rate, channels, duration, size, peak/RMS)
  - Dual Speech-to-Text: Gemini multimodal audio + SpeechRecognition fallback (en-IN / te-IN)
  - Multi-turn context-aware AI career mentoring integrated with student's SQLite profile
  - Fast gTTS MP3 audio responses with Auto-Play, Record/Stop/Process/Replay & Stop controls
  - Recognized speech verification box, browser live dictation helper & SQLite history
"""

import base64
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

from assets.mic_component import render_smart_mic_recorder
from assets.premium_ui import inject_premium_ui, premium_header, neon_divider, render_futuristic_footer
inject_premium_ui("voice")

from modules.ai_chatbot import (
    get_api_credentials,
    is_plausible_gemini_key,
    is_streamlit_cloud,
    save_gemini_api_key,
    test_gemini_connection,
)
from modules.student_registration import get_student_by_id, get_student_skills
from modules.voice_assistant import (
    SUPPORTED_LANGUAGES,
    get_voice_history,
    get_windows_audio_input_diagnostics,
    inspect_audio_bytes,
    is_virtual_mic_name,
    synthesize_speech_detailed,
    transcribe_audio,
    voice_chat,
)

# ── Session state defaults ────────────────────────────────────────────────────
for k, default in [
    ("voice_chat_history", []),
    ("voice_recognized_text", ""),
    ("voice_input_ver", 0),
    ("voice_stt_engine", ""),
    ("voice_stt_error", ""),
    ("voice_stt_gemini_warn", ""),
    ("voice_last_audio_hash", ""),
    ("voice_last_comp_nonce", 0),
    ("voice_last_telemetry", None),
    ("voice_hw_diag", {}),
    ("voice_last_rec_bytes", b""),
    ("voice_last_rec_mime", "audio/wav"),
    ("voice_show_rec_replay", False),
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
gemini_sig = hashlib.sha256(gemini_key.encode("utf-8")).hexdigest()[:12] if gemini_key else ""
gemini_conn = st.session_state.get("gemini_conn_status")
if gemini_conn and gemini_conn.get("key_sig") != gemini_sig:
    gemini_conn = None
elif gemini_key and gemini_conn is None and "PYTEST_CURRENT_TEST" not in os.environ:
    probe = test_gemini_connection(gemini_key)
    gemini_conn = {**probe, "key_sig": gemini_sig}
    st.session_state["gemini_conn_status"] = gemini_conn
gemini_live_ok = bool(gemini_key and gemini_conn and gemini_conn.get("ok"))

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
        "⚡ Auto-Process & Ask After Recording",
        value=True,
        help="Automatically transcribe and ask the AI when you stop recording. Uncheck to review/edit recognized text before asking.",
    )
    voice_mode = st.checkbox(
        "🔊 Auto-Play Spoken Response",
        value=True,
        help="Automatically speak AI answers using Telugu/English MP3 audio.",
    )

    st.markdown("---")
    if gemini_live_ok:
        src_lbl = creds.get("source") or "secrets"
        st.success(f"🟢 Gemini Verified Live (`{gemini_conn.get('model')}` · `{src_lbl}`)")
    elif gemini_key and gemini_conn and not gemini_conn.get("ok"):
        st.error(f"🔴 Gemini Error: {gemini_conn.get('error')}")
        st.info("⚡ Free Speech Recognition + Built-in AI Fallback Active")
    elif gemini_key:
        st.warning("🟡 Gemini Key Loaded (Unverified) — Click Test below")
    else:
        st.info("⚡ Free Speech Recognition + Built-in AI Active (Add Gemini Key below for Gemini STT & Gemini Career Chat)")

    with st.expander("⚙️ Configure Gemini API Key", expanded=not bool(gemini_live_ok)):
        st.caption("Required for Gemini multimodal Telugu/English Speech-to-Text & Gemini AI reasoning:")
        if gemini_key:
            st.caption(f"🔑 Saved Key Loaded: `{creds.get('masked_key') or 'Configured'}` (`{creds.get('source') or 'secrets'}`)")
        new_key = st.text_input(
            "Gemini API Key",
            type="password",
            placeholder="Saved key active (leave blank to keep, or enter new AIzaSy... key)" if gemini_key else "AIzaSy...",
            value="",
            key="voice_sidebar_key_input",
        )
        save_sec = st.checkbox("Auto-save to `.streamlit/secrets.toml`", value=True, key="voice_save_secrets")
        c_k1, c_k2 = st.columns(2)
        with c_k1:
            if st.button("💾 Verify & Activate", key="voice_activate_key", width="stretch"):
                clean_k = new_key.strip().strip('"').strip("'") or gemini_key
                if not is_plausible_gemini_key(clean_k):
                    st.error("Enter a valid Google Gemini API key (e.g., AIzaSy...).")
                else:
                    with st.spinner("Testing Gemini API connectivity…"):
                        probe = test_gemini_connection(clean_k)
                    sig_k = hashlib.sha256(clean_k.encode("utf-8")).hexdigest()[:12]
                    st.session_state["gemini_conn_status"] = {**probe, "key_sig": sig_k}
                    if probe["ok"]:
                        st.session_state["GEMINI_API_KEY"] = clean_k
                        st.session_state["custom_gemini_key"] = clean_k
                        if save_sec or not gemini_key:
                            save_gemini_api_key(clean_k)
                        st.success(f"Connected live to `{probe['model']}`!")
                        st.rerun()
                    else:
                        st.error(f"Gemini test failed: {probe['error']}")
        with c_k2:
            if gemini_key and st.button("🔄 Reset", key="voice_reset_key", width="stretch"):
                st.session_state.pop("GEMINI_API_KEY", None)
                st.session_state.pop("custom_gemini_key", None)
                st.session_state.pop("gemini_conn_status", None)
                st.rerun()

        if gemini_key:
            if st.button("🔌 Test Gemini Connection", key="voice_test_conn", width="stretch"):
                with st.spinner("Sending live probe to Google Gemini…"):
                    probe = test_gemini_connection(gemini_key)
                st.session_state["gemini_conn_status"] = {**probe, "key_sig": gemini_sig}
                st.rerun()
        if is_streamlit_cloud():
            st.caption("☁️ Deployed on Streamlit Cloud: set `GEMINI_API_KEY` in App Settings → Secrets for permanent storage across Cloud reboots.")

    st.markdown("---")
    if student:
        st.caption(f"👤 Profile: **{student['name']}**")
        st.caption(f"🎓 {student.get('degree') or student.get('education_level') or 'Student'}")
        if student_skills:
            st.caption(f"🧰 Skills: {', '.join(student_skills[:5])}{'…' if len(student_skills) > 5 else ''}")
    else:
        st.warning("Log in via Registration or Demo button on Home to save history & personalize advice.")
        if st.button("📝 Registration / Demo Login", key="voice_goto_reg", width="stretch"):
            st.switch_page("pages/2_Registration.py")

lang_code = SUPPORTED_LANGUAGES.get(language, "en")
is_telugu = lang_code == "te"
speech_locale = "te-IN" if is_telugu else "en-IN"

# ── Top Language & Mic Permission Notice ──────────────────────────────────────
if gemini_live_ok:
    mode_badge_html = f"🟢 Gemini Live ({html.escape(str(gemini_conn.get('model') or 'Flash'))}) + STT"
elif gemini_key and gemini_conn and not gemini_conn.get("ok"):
    mode_badge_html = "🔴 Gemini Offline · Fallback AI"
else:
    mode_badge_html = "⚡ Free STT + Built-in AI"

st.markdown(f"""
<div class="glass-card" style="padding:0.95rem 1.3rem; border-left:4px solid #00D4FF; margin-bottom:1rem;
     display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px;">
    <div>
        <span style="color:#00D4FF; font-weight:700; font-size:0.95rem;">
            🌐 Active Mode: {"Telugu (తెలుగు)" if is_telugu else "English"}
        </span>
        <span style="color:#B0C4DE; font-size:0.85rem; margin-left:10px;">
            {"1. Mic క్లిక్ చేయండి (Record) → 2. తెలుగులో మాట్లాడండి → 3. Stop నొక్కండి → ఆటోమేటిక్‌గా జవాబు వినిపిస్తుంది." if is_telugu else "1. Click Mic (Record) → 2. Speak clearly → 3. Click Stop → Speech is transcribed, answered & spoken automatically."}
        </span>
    </div>
    <div>
        <span style="background:rgba(0,245,212,0.12); color:#00F5D4; border:1px solid rgba(0,245,212,0.3);
              padding:3px 10px; border-radius:14px; font-size:0.78rem; font-weight:700;">
            {mode_badge_html}
        </span>
    </div>
</div>
""", unsafe_allow_html=True)


# ── Helpers ───────────────────────────────────────────────────────────────────
def _audio_data_uri(raw_bytes: bytes, mime_type: str = "audio/mp3") -> str:
    """Encode audio bytes as a data URI so st.audio plays cleanly without /media/ ASGI range issues."""
    b64 = base64.b64encode(raw_bytes).decode("ascii")
    return f"data:{mime_type};base64,{b64}"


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


def _process_recorded_audio(
    raw_bytes: bytes,
    mime_type: str,
    ask_immediately: bool,
    device_label: str = "",
) -> None:
    """Inspect telemetry, run STT, update session text state, and optionally submit to AI."""
    telemetry = inspect_audio_bytes(raw_bytes, declared_mime=mime_type)
    st.session_state["voice_last_telemetry"] = telemetry
    st.session_state["voice_last_rec_bytes"] = raw_bytes
    st.session_state["voice_last_rec_mime"] = telemetry.get("mime_type", mime_type)

    stt_res = transcribe_audio(
        audio_bytes=raw_bytes,
        mime_type=mime_type,
        api_key=gemini_key,
        language=language,
        device_label=device_label,
    )
    if stt_res["text"]:
        st.session_state["voice_recognized_text"] = stt_res["text"]
        st.session_state["voice_input_ver"] += 1
        st.session_state["voice_stt_engine"] = stt_res["engine"]
        st.session_state["voice_stt_error"] = ""
        st.session_state["voice_stt_gemini_warn"] = stt_res.get("gemini_error", "")
        if ask_immediately:
            _submit_voice_question(stt_res["text"], stt_label=stt_res["engine"])
    else:
        st.session_state["voice_stt_engine"] = ""
        st.session_state["voice_stt_error"] = stt_res["error"]
        st.session_state["voice_stt_gemini_warn"] = stt_res.get("gemini_error", "")


# ── Local OS Microphone Diagnostics ───────────────────────────────────────────
win_diag = get_windows_audio_input_diagnostics()
win_default_mic = win_diag.get("default_device", "")
win_phys_mics = win_diag.get("physical_candidates", [])

# ── Main Tabs ─────────────────────────────────────────────────────────────────
tab_live, tab_sqlite_hist = st.tabs(["🎙️ Voice Assistant", "📜 Saved History (SQLite)"])

with tab_live:
    if win_diag.get("has_virtual_default"):
        phys_str = ", ".join(f"`{m}`" for m in win_phys_mics) if win_phys_mics else "a physical laptop/USB microphone"
        st.warning(
            f"⚠️ **System Default Input Warning:** Windows default recording device is currently set to virtual driver "
            f"`{win_default_mic}` (which captures silent ~1 amplitude). "
            f"The **Hardware Microphone Studio** below automatically selects {phys_str}. "
            f"To fix Chrome's built-in `st.audio_input` and Dictation too, set your physical mic as default in Windows *Settings → System → Sound → Input*."
        )

    col_mic, col_native = st.columns([1.55, 1.0])

    with col_mic:
        st.markdown("#### 🎛️ 1. Hardware Microphone Studio & Live Dictation")
        comp_val = render_smart_mic_recorder(
            language=language,
            speech_locale=speech_locale,
            win_default_mic=win_default_mic,
            win_physical_mics=win_phys_mics,
            key="sm_hw_mic_component",
        )
        if isinstance(comp_val, dict):
            c_nonce = comp_val.get("nonce", 0)
            if c_nonce and c_nonce != st.session_state["voice_last_comp_nonce"]:
                st.session_state["voice_last_comp_nonce"] = c_nonce
                action = comp_val.get("action")
                if action == "recording" and comp_val.get("wav_b64"):
                    try:
                        hw_wav = base64.b64decode(comp_val["wav_b64"])
                    except Exception:
                        hw_wav = b""
                    if hw_wav:
                        st.session_state["voice_last_audio_hash"] = hashlib.sha256(hw_wav).hexdigest()
                        st.session_state["voice_hw_diag"] = {
                            "device_label": comp_val.get("device_label", ""),
                            "permission_state": comp_val.get("permission_state", "granted"),
                            "track_muted": bool(comp_val.get("track_muted", False)),
                            "native_sample_rate": comp_val.get("native_sample_rate", 48000),
                        }
                        with st.status("🎧 Processing hardware mic audio → STT → AI → Voice…", expanded=True) as st_box:
                            _process_recorded_audio(
                                hw_wav,
                                "audio/wav",
                                ask_immediately=auto_submit_mic,
                                device_label=comp_val.get("device_label", ""),
                            )
                            if st.session_state["voice_recognized_text"]:
                                st_box.update(label="✅ Hardware mic voice processed cleanly!", state="complete", expanded=False)
                            else:
                                st_box.update(label="⚠️ Speech processing failed", state="error", expanded=True)
                elif action == "dictation" and comp_val.get("transcript"):
                    d_text = str(comp_val["transcript"]).strip()
                    st.session_state["voice_hw_diag"] = {
                        "device_label": comp_val.get("device_label", "Browser Dictation"),
                        "permission_state": comp_val.get("permission_state", "granted"),
                        "track_muted": False,
                    }
                    st.session_state["voice_recognized_text"] = d_text
                    st.session_state["voice_input_ver"] += 1
                    st.session_state["voice_stt_engine"] = f"Web Speech Dictation ({comp_val.get('lang_locale', speech_locale)})"
                    st.session_state["voice_stt_error"] = ""
                    if auto_submit_mic:
                        with st.spinner("🤔 Asking AI & synthesizing spoken response…"):
                            _submit_voice_question(d_text, stt_label=st.session_state["voice_stt_engine"])
                elif action == "dictation_error":
                    st.session_state["voice_stt_error"] = comp_val.get("error_message") or "Browser dictation reported an error."

    with col_native:
        st.markdown("#### 🎤 2. Native Streamlit Mic & File Upload")
        st.caption("Uses OS default mic. If silent (`Peak ≈ 1`), use Hardware Mic Studio on the left or change Windows Default Input.")
        try:
            audio_file = st.audio_input(
                "Tap Mic to Record · Speak · Tap Stop" if not is_telugu else "మైక్ నొక్కి మాట్లాడండి · పూర్తయ్యాక Stop నొక్కండి",
                sample_rate=16000,
                key="voice_mic_input",
            )
        except TypeError:
            audio_file = st.audio_input("Tap Mic to Record · Speak · Tap Stop", key="voice_mic_input")
        except Exception as mic_err:
            audio_file = None
            st.error(f"Microphone widget error: {mic_err}. Open via `http://localhost:8501` and allow mic permissions.")

        with st.expander("📁 Optional: Upload Audio File (WAV / MP3 / OGG)", expanded=False):
            uploaded_audio = st.file_uploader(
                "Upload a recorded voice question",
                type=["wav", "mp3", "ogg", "webm"],
                key="voice_file_upload",
            )
        active_source = audio_file if audio_file is not None else uploaded_audio

    # Native st.audio_input / Upload Processing
    if active_source is not None:
        raw_bytes = active_source.getvalue() if hasattr(active_source, "getvalue") else bytes(active_source)
        audio_hash = hashlib.sha256(raw_bytes).hexdigest()
        declared_mime = getattr(active_source, "type", "audio/wav") or "audio/wav"

        if audio_hash != st.session_state["voice_last_audio_hash"]:
            st.session_state["voice_last_audio_hash"] = audio_hash
            source_dev_label = win_default_mic or "Browser Default Mic"
            if uploaded_audio is not None and active_source is uploaded_audio:
                source_dev_label = f"Uploaded File ({getattr(uploaded_audio, 'name', 'audio')})"
            st.session_state["voice_hw_diag"] = {
                "device_label": source_dev_label,
                "permission_state": "granted" if audio_file is not None else "file",
                "track_muted": False,
            }
            with st.status("🎧 Processing recorded voice → Speech-to-Text → AI Response → Audio…", expanded=True) as st_box:
                t_preview = inspect_audio_bytes(raw_bytes, declared_mime=declared_mime)
                st.write(
                    f"Captured: **{t_preview['mime_type']}** · **{t_preview['size_bytes']:,} bytes** · "
                    f"**{t_preview['sample_rate']} Hz** · **{t_preview['duration_sec']}s** · "
                    f"Peak: **{t_preview['peak']}** · RMS: **{t_preview['rms']}**"
                )
                _process_recorded_audio(raw_bytes, declared_mime, ask_immediately=auto_submit_mic, device_label=source_dev_label)
                if st.session_state["voice_recognized_text"]:
                    st_box.update(label="✅ Voice processed cleanly!", state="complete", expanded=False)
                else:
                    st_box.update(label="⚠️ Speech processing failed", state="error", expanded=True)

    # Display Recorded Audio Telemetry + Process / Replay Controls whenever a recording exists
    rec_bytes = st.session_state.get("voice_last_rec_bytes") or b""
    rec_tel = st.session_state.get("voice_last_telemetry")
    hw_diag = st.session_state.get("voice_hw_diag") or {}
    if rec_bytes and rec_tel:
        q_state = rec_tel.get("signal_quality", "silent" if rec_tel.get("is_silent") else "good")
        if q_state == "silent":
            sig_badge = '<span style="color:#FF2E93; font-weight:700;">❌ Silent / Muted / Virtual Input</span>'
        elif rec_tel.get("voice_detected"):
            sig_badge = '<span style="color:#00F5D4; font-weight:700;">🎙️ Real Voice Signal Detected</span>'
        else:
            sig_badge = '<span style="color:#FFD166; font-weight:700;">⚠️ Weak Audio Signal (Speak Closer)</span>'

        dev_disp = html.escape(str(hw_diag.get("device_label") or win_default_mic or "Browser Default"))
        perm_disp = html.escape(str(hw_diag.get("permission_state") or "granted"))
        muted_disp = "YES ⚠️" if hw_diag.get("track_muted") else "No"

        st.markdown(f"""
        <div style="background:rgba(0,212,255,0.06); border:1px solid rgba(0,212,255,0.25);
                    border-radius:12px; padding:0.75rem 1.05rem; margin:0.5rem 0 0.85rem 0; font-size:0.84rem; color:#B8CBE6; line-height:1.55;">
            🎚️ <strong>Microphone Diagnostics &amp; Audio Telemetry:</strong><br/>
            Input Device: <strong>{dev_disp}</strong> &nbsp;|&nbsp;
            Permission: <code>{perm_disp}</code> &nbsp;|&nbsp;
            Muted: <strong>{muted_disp}</strong><br/>
            Format: <code>{rec_tel.get('mime_type')}</code> ({rec_tel.get('bit_depth', 16)}-bit) &nbsp;|&nbsp;
            Sample Rate: <strong>{rec_tel.get('sample_rate', 0):,} Hz</strong> &nbsp;|&nbsp;
            Duration: <strong>{rec_tel.get('duration_sec', 0.0):.2f}s</strong> &nbsp;|&nbsp;
            Size: <strong>{rec_tel.get('size_bytes', 0):,} bytes</strong> &nbsp;|&nbsp;
            Peak: <strong>{rec_tel.get('peak', 0)}</strong> &nbsp;|&nbsp;
            RMS: <strong>{rec_tel.get('rms', 0.0)}</strong> &nbsp;|&nbsp; {sig_badge}
        </div>
        """, unsafe_allow_html=True)

        if rec_tel.get("is_silent") and is_virtual_mic_name(str(hw_diag.get("device_label", ""))):
            st.error(
                f"🔇 Audio came from virtual driver `{hw_diag.get('device_label')}` (`Peak={rec_tel.get('peak')}`). "
                "Use the **Hardware Microphone Studio** dropdown on the left to pick your physical microphone (e.g. Realtek Microphone Array) and record again."
            )

        c_proc, c_rep_rec, c_hide_rec = st.columns([1.4, 1.3, 1.3])
        with c_proc:
            if st.button("🎧 Process Recording", key="voice_manual_process", width="stretch"):
                with st.spinner("🎧 Running Speech-to-Text → AI → Voice Synthesis…"):
                    _process_recorded_audio(rec_bytes, st.session_state.get("voice_last_rec_mime", "audio/wav"), ask_immediately=True)
        with c_rep_rec:
            if st.button("▶️ Replay My Recording", key="voice_replay_mic_btn", width="stretch"):
                st.session_state["voice_show_rec_replay"] = True
        with c_hide_rec:
            if st.button("⏹️ Stop Recording Preview", key="voice_stop_mic_btn", width="stretch"):
                st.session_state["voice_show_rec_replay"] = False

        if st.session_state.get("voice_show_rec_replay"):
            rec_mime = st.session_state.get("voice_last_rec_mime", "audio/wav")
            st.audio(_audio_data_uri(rec_bytes, rec_mime), format=rec_mime, autoplay=True)

    # Show Speech-to-Text error or verified transcription
    if st.session_state["voice_stt_error"]:
        st.error(f"🎤 **Speech-to-Text Error:** {st.session_state['voice_stt_error']}")

    if st.session_state.get("voice_stt_gemini_warn"):
        st.warning(f"⚠️ **Gemini STT Fallback Notice:** {st.session_state['voice_stt_gemini_warn']}")

    if st.session_state["voice_recognized_text"]:
        st.success(
            f"📝 **Recognized Speech** ({st.session_state.get('voice_stt_engine') or 'Voice'}): "
            f"**{st.session_state['voice_recognized_text']}**"
        )

    # Quick Starter Prompts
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
                st.session_state["voice_recognized_text"] = prompt_txt
                st.session_state["voice_stt_engine"] = "Quick Prompt"
                st.session_state["voice_stt_error"] = ""
                with st.spinner("🤔 Thinking & preparing voice response…"):
                    _submit_voice_question(prompt_txt, stt_label="Quick Prompt")
                st.rerun()

    # Editable Verified / Typed Question Box
    text_question = st.text_area(
        "✍️ Verified Transcription / Type Your Question:",
        value=st.session_state["voice_recognized_text"],
        placeholder=(
            "ఉదాహరణ: నేను Python మరియు SQL నేర్చుకున్నాను, నాకు ఏ career బాగుంటుంది?"
            if is_telugu
            else "e.g., Based on my current skills and learning progress, what should I learn next?"
        ),
        height=85,
        key=f"voice_text_area_{st.session_state['voice_input_ver']}",
    )

    c_ask, c_clr = st.columns([3, 1])
    with c_ask:
        if st.button("🚀 Ask AI Voice Assistant", type="primary", key="voice_ask_btn", width="stretch"):
            clean_q = (text_question or "").strip()
            if not clean_q:
                st.error("❌ Please speak into the microphone or type a question first.")
            else:
                st.session_state["voice_recognized_text"] = clean_q
                st.session_state["voice_stt_error"] = ""
                with st.spinner("🤔 Generating personalized career advice & spoken audio…"):
                    _submit_voice_question(clean_q, stt_label=st.session_state.get("voice_stt_engine") or "Text Input")
                st.rerun()
    with c_clr:
        if st.button("🗑️ Clear Conversation", key="voice_clear_conv", width="stretch"):
            st.session_state["voice_chat_history"] = []
            st.session_state["voice_recognized_text"] = ""
            st.session_state["voice_input_ver"] += 1
            st.session_state["voice_stt_engine"] = ""
            st.session_state["voice_stt_error"] = ""
            st.session_state["voice_stt_gemini_warn"] = ""
            st.session_state["voice_last_telemetry"] = None
            st.session_state["voice_last_rec_bytes"] = b""
            st.session_state["voice_show_rec_replay"] = False
            st.session_state["voice_audio_active"] = False
            st.session_state["voice_audio_nonce"] += 1
            st.rerun()

    # Audio Playback Controls & Multi-Turn Conversation Display
    history_msgs = st.session_state["voice_chat_history"]
    latest_ai = next((m for m in reversed(history_msgs) if m["role"] == "assistant"), None)

    if latest_ai:
        neon_divider()
        st.markdown("### 💬 Conversation & Spoken AI Response")

        if latest_ai.get("ai_error"):
            st.warning(f"⚠️ **AI Notice:** {latest_ai['ai_error']}")

        if latest_ai.get("tts_error"):
            st.warning(f"🔇 **Text-to-Speech Notice:** {latest_ai['tts_error']}")

        latest_audio = latest_ai.get("audio_bytes") or b""
        if latest_audio:
            c_play, c_stop, c_dl = st.columns([1.2, 1.2, 1.6])
            with c_play:
                if st.button("🔁 Play / Replay AI Voice", key=f"replay_{st.session_state['voice_audio_nonce']}", width="stretch"):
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

            ai_audio_uri = _audio_data_uri(latest_audio, "audio/mp3")
            try:
                st.audio(
                    ai_audio_uri,
                    format="audio/mp3",
                    autoplay=bool(st.session_state["voice_audio_active"]),
                )
            except TypeError:
                st.audio(ai_audio_uri, format="audio/mp3")
        else:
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
                            st.audio(_audio_data_uri(tts_out["audio_bytes"], "audio/mp3"), format="audio/mp3", autoplay=True)
                        else:
                            st.warning(f"Audio synthesis failed: {tts_out['error']}")

render_futuristic_footer()
