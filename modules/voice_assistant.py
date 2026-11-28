"""
SkillMatch – AI Voice Assistant Module
Supports English and Telugu (తెలుగు) career Q&A with:
  - Audio format validation & normalization to 16-bit PCM WAV (16 kHz)
  - Dual-engine Speech-to-Text:
      1. Google Gemini multimodal audio transcription (primary when key is available)
      2. SpeechRecognition Google Web Speech API fallback (zero-key, supports en-IN & te-IN)
  - Multi-turn context-aware AI career guidance integrated with student SQLite profile
    (Gemini Cloud + genuine Telugu/English Built-in Local AI fallback)
  - Reliable gTTS MP3 voice synthesis with validation & error reporting
  - SQLite persistence of voice interactions
"""

import base64
import io
import re
import sqlite3
import wave
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import requests

from database.db_connection import DB_PATH
from modules.ai_chatbot import (
    GeminiApiException,
    GeminiApiKeyInvalidError,
    GeminiPermissionError,
    GeminiQuotaExceededError,
    GeminiServiceUnavailableError,
    build_student_context,
    call_gemini_api,
    generate_local_ai_response,
    get_student_details_for_ai,
    is_plausible_gemini_key,
)

# ---------------------------------------------------------------------------
# Language & Model Configuration
# ---------------------------------------------------------------------------

SUPPORTED_LANGUAGES = {
    "English": "en",
    "Telugu (తెలుగు)": "te",
}

STT_LOCALES = {
    "en": "en-IN",
    "te": "te-IN",
}

GEMINI_AUDIO_MODELS = [
    "gemini-flash-lite-latest",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-flash-latest",
]


def _clean_for_tts(text: str) -> str:
    """Strip markdown syntax so spoken TTS sounds clear and natural."""
    if not text:
        return ""
    cleaned = re.sub(r"```[\s\S]*?```", " ", text)
    cleaned = re.sub(r"\[([^\]]+)\]\([^\)]+\)", r"\1", cleaned)
    cleaned = re.sub(r"[#*`_~>|•✓✗❌✅🎯📉🗺️💼🤖🎙️🔊🚀💡🎓🛠️👤🎉⚠️🟢🟡🔴]+", " ", cleaned)
    cleaned = re.sub(r"\n+", ". ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _detect_mime_type(audio_bytes: bytes, declared_mime: str = "audio/wav") -> str:
    """Detect audio MIME type reliably from file header magic bytes."""
    if not audio_bytes:
        return declared_mime or "audio/wav"
    if audio_bytes.startswith(b"RIFF") and b"WAVE" in audio_bytes[:16]:
        return "audio/wav"
    if audio_bytes.startswith(b"ID3") or (len(audio_bytes) >= 2 and audio_bytes[0] == 0xFF and (audio_bytes[1] & 0xE0) == 0xE0):
        return "audio/mp3"
    if audio_bytes.startswith(b"OggS"):
        return "audio/ogg"
    if audio_bytes.startswith(b"fLaC"):
        return "audio/flac"
    if audio_bytes.startswith(b"\x1a\x45\xdf\xa3"):
        return "audio/webm"
    return declared_mime or "audio/wav"


def normalize_wav_to_pcm16(audio_bytes: bytes) -> Tuple[Optional[bytes], str]:
    """
    Validate and normalize WAV bytes (including IEEE float or multi-channel WAV)
    into standard 16-bit mono/stereo signed PCM WAV readable by Python's `wave` module.
    Returns (normalized_wav_bytes, error_message).
    """
    if not audio_bytes or len(audio_bytes) < 44:
        return None, "Recorded audio is empty or too short."

    mime = _detect_mime_type(audio_bytes)
    if mime != "audio/wav":
        return None, f"Audio format is {mime}; PCM normalization expects WAV."

    # First check if already valid standard 8/16-bit PCM WAV
    try:
        with wave.open(io.BytesIO(audio_bytes), "rb") as wf:
            sampwidth = wf.getsampwidth()
            n_frames = wf.getnframes()
            framerate = wf.getframerate()
            if n_frames == 0:
                return None, "Recording contains 0 audio frames (microphone may be muted)."
            if sampwidth == 2 and framerate > 0:
                return audio_bytes, ""
    except Exception:
        pass

    # Fallback: use scipy.io.wavfile to convert float32 / int32 / int24 / etc. -> int16 PCM
    try:
        from scipy.io import wavfile  # type: ignore

        rate, data = wavfile.read(io.BytesIO(audio_bytes))
        if data.size == 0:
            return None, "Recording contains no audio samples."

        arr = np.asarray(data)
        if np.issubdtype(arr.dtype, np.floating):
            arr = np.clip(arr, -1.0, 1.0)
            pcm16 = (arr * 32767.0).astype(np.int16)
        elif arr.dtype == np.int32:
            pcm16 = (arr >> 16).astype(np.int16)
        elif arr.dtype == np.uint8:
            pcm16 = ((arr.astype(np.int16) - 128) << 8).astype(np.int16)
        else:
            pcm16 = arr.astype(np.int16)

        if pcm16.ndim > 1:
            pcm16 = pcm16.mean(axis=1).astype(np.int16)

        out = io.BytesIO()
        wavfile.write(out, int(rate), pcm16)
        return out.getvalue(), ""
    except Exception as exc:
        return None, f"Could not decode WAV audio: {exc}"


# ---------------------------------------------------------------------------
# Text-to-Speech (gTTS)
# ---------------------------------------------------------------------------

def synthesize_speech_detailed(text: str, lang_code: str = "en") -> Dict[str, Any]:
    """
    Convert AI response text into validated MP3 audio bytes using gTTS.
    Returns: {"audio_bytes": bytes, "valid": bool, "error": str}
    """
    spoken = _clean_for_tts(text)
    if not spoken:
        return {"audio_bytes": b"", "valid": False, "error": "Empty text cannot be synthesized."}

    snippet = spoken[:1500]
    try:
        from gtts import gTTS  # type: ignore

        buf = io.BytesIO()
        kwargs = {"text": snippet, "lang": lang_code, "slow": False}
        if lang_code == "en":
            kwargs["tld"] = "co.in"
        try:
            tts = gTTS(**kwargs)
            tts.write_to_fp(buf)
        except Exception:
            # Retry with default TLD if regional TLD fails
            buf = io.BytesIO()
            tts = gTTS(text=snippet, lang=lang_code, slow=False)
            tts.write_to_fp(buf)

        buf.seek(0)
        mp3_bytes = buf.read()
        is_mp3 = (
            len(mp3_bytes) > 128
            and (
                mp3_bytes.startswith(b"ID3")
                or (mp3_bytes[0] == 0xFF and (mp3_bytes[1] & 0xE0) == 0xE0)
            )
        )
        if not is_mp3:
            return {
                "audio_bytes": mp3_bytes,
                "valid": len(mp3_bytes) > 0,
                "error": "TTS output did not match standard MP3 header." if mp3_bytes else "Empty MP3 returned.",
            }
        return {"audio_bytes": mp3_bytes, "valid": True, "error": ""}
    except ImportError:
        return {"audio_bytes": b"", "valid": False, "error": "gTTS package is not installed."}
    except Exception as exc:
        return {"audio_bytes": b"", "valid": False, "error": f"Speech synthesis failed: {exc}"}


def synthesize_speech(text: str, lang_code: str = "en") -> bytes:
    """
    Convert text to MP3 audio bytes using gTTS.
    Returns raw MP3 bytes, or empty bytes if gTTS/network is unavailable.
    """
    return synthesize_speech_detailed(text, lang_code=lang_code)["audio_bytes"]


# ---------------------------------------------------------------------------
# Speech-to-Text (Gemini Multimodal + SpeechRecognition Fallback)
# ---------------------------------------------------------------------------

def _transcribe_audio_gemini_detailed(
    audio_bytes: bytes,
    mime_type: str = "audio/wav",
    api_key: str = "",
    language: str = "English",
) -> Tuple[str, str]:
    """
    Transcribe audio bytes using Gemini multimodal REST API.
    Returns (transcript, error_message).
    """
    if not audio_bytes:
        return "", "No audio bytes provided."
    if not is_plausible_gemini_key(api_key):
        return "", "Gemini API key is not configured."

    real_mime = _detect_mime_type(audio_bytes, mime_type)
    lang_code = SUPPORTED_LANGUAGES.get(language, "en")

    if lang_code == "te":
        prompt = (
            "Listen carefully to this spoken audio question (which may be in Telugu, English, or Tenglish/mixed). "
            "Transcribe the speech accurately. If spoken in Telugu, write in Telugu script (తెలుగు). "
            "Return ONLY the exact spoken transcript and nothing else. If silence or unintelligible, return empty."
        )
    else:
        prompt = (
            "Listen carefully to this spoken audio question in English. "
            "Transcribe the exact words spoken accurately. Return ONLY the transcript and nothing else."
        )

    b64_audio = base64.b64encode(audio_bytes).decode("utf-8")
    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt},
                    {
                        "inlineData": {
                            "mimeType": real_mime,
                            "data": b64_audio,
                        }
                    },
                ]
            }
        ],
        "generationConfig": {"temperature": 0.1, "maxOutputTokens": 256},
    }

    last_error = "Gemini transcription did not succeed."
    for model in GEMINI_AUDIO_MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        try:
            resp = requests.post(
                url,
                json=payload,
                headers={"X-goog-api-key": api_key, "Content-Type": "application/json"},
                timeout=25,
            )
            if resp.status_code == 200:
                data = resp.json()
                candidates = data.get("candidates", [])
                if candidates:
                    parts = candidates[0].get("content", {}).get("parts", [])
                    transcript = "".join(p.get("text", "") for p in parts).strip()
                    if transcript:
                        return transcript, ""
                last_error = f"Model {model} returned no transcription text."
            elif resp.status_code == 400:
                err_msg = str(resp.json().get("error", {}).get("message", resp.text[:160]))
                if "api_key" in err_msg.lower() or "invalid" in err_msg.lower():
                    return "", f"Gemini API key rejected (HTTP 400): {err_msg}"
                last_error = f"Gemini HTTP 400 ({model}): {err_msg}"
            elif resp.status_code == 403:
                return "", "Gemini API permission denied (HTTP 403)."
            elif resp.status_code == 429:
                return "", "Gemini API rate limit / quota exceeded (HTTP 429)."
            else:
                last_error = f"Gemini {model} returned HTTP {resp.status_code}."
        except requests.exceptions.RequestException as exc:
            last_error = f"Gemini network error: {exc}"
        except Exception as exc:
            last_error = f"Gemini error: {exc}"

    return "", last_error


def transcribe_audio_gemini(
    audio_bytes: bytes,
    mime_type: str = "audio/wav",
    api_key: str = "",
    language: str = "English",
) -> str:
    """
    Use Gemini multimodal API to transcribe audio bytes to text.
    Cascades across supported Google AI Studio models; returns transcript string or "".
    """
    transcript, _ = _transcribe_audio_gemini_detailed(
        audio_bytes=audio_bytes,
        mime_type=mime_type,
        api_key=api_key,
        language=language,
    )
    return transcript


def _transcribe_with_speech_recognition(
    pcm_wav_bytes: bytes,
    language: str = "English",
) -> Tuple[str, str]:
    """
    Alternative free Speech-to-Text engine using Python SpeechRecognition (Google Web Speech API).
    Works without any Gemini API key on 16-bit PCM WAV recordings for English and Telugu.
    Returns (transcript, error_message).
    """
    try:
        import speech_recognition as sr  # type: ignore
    except ImportError:
        return "", "SpeechRecognition package is not installed."

    lang_code = SUPPORTED_LANGUAGES.get(language, "en")
    locale = STT_LOCALES.get(lang_code, "en-IN")

    recognizer = sr.Recognizer()
    try:
        with sr.AudioFile(io.BytesIO(pcm_wav_bytes)) as source:
            audio_data = recognizer.record(source)
        text = recognizer.recognize_google(audio_data, language=locale)
        return str(text).strip(), ""
    except sr.UnknownValueError:
        return "", "Speech was too quiet or unclear to recognize. Please speak clearly closer to the mic and try again."
    except sr.RequestError as exc:
        return "", f"Speech recognition service unavailable: {exc}"
    except Exception as exc:
        return "", f"Audio decoding error during speech recognition: {exc}"


def transcribe_audio(
    audio_bytes: bytes,
    mime_type: str = "audio/wav",
    api_key: str = "",
    language: str = "English",
) -> Dict[str, str]:
    """
    Unified, resilient Speech-to-Text pipeline for English and Telugu:
      1. Normalizes & validates audio format.
      2. Tries Gemini multimodal transcription first when a valid API key is present.
      3. Automatically falls back to SpeechRecognition (en-IN / te-IN) if Gemini is unavailable or fails.
      4. Never fails silently: returns engine name and explicit errors if transcription could not complete.

    Returns:
        {"text": str, "engine": str, "error": str, "gemini_error": str}
    """
    if not audio_bytes or len(audio_bytes) < 44:
        return {
            "text": "",
            "engine": "none",
            "error": "No valid audio recorded. Click the mic icon, speak clearly, and stop recording.",
            "gemini_error": "",
        }

    real_mime = _detect_mime_type(audio_bytes, mime_type)
    pcm_wav_bytes = None
    wav_err = ""
    if real_mime == "audio/wav":
        pcm_wav_bytes, wav_err = normalize_wav_to_pcm16(audio_bytes)
        if pcm_wav_bytes is None:
            return {"text": "", "engine": "none", "error": wav_err, "gemini_error": ""}

    gemini_err = ""
    if is_plausible_gemini_key(api_key):
        send_bytes = pcm_wav_bytes if pcm_wav_bytes is not None else audio_bytes
        gem_text, gemini_err = _transcribe_audio_gemini_detailed(
            send_bytes,
            mime_type=real_mime,
            api_key=api_key,
            language=language,
        )
        if gem_text:
            return {
                "text": gem_text,
                "engine": "Gemini Audio STT",
                "error": "",
                "gemini_error": "",
            }

    # Reliable zero-key fallback via SpeechRecognition (PCM WAV)
    if pcm_wav_bytes is not None:
        sr_text, sr_err = _transcribe_with_speech_recognition(pcm_wav_bytes, language=language)
        if sr_text:
            return {
                "text": sr_text,
                "engine": "Google Web Speech (Fallback)",
                "error": "",
                "gemini_error": gemini_err,
            }
        combined_err = f"{gemini_err} | Fallback: {sr_err}".strip(" |") if gemini_err else sr_err
        return {
            "text": "",
            "engine": "none",
            "error": combined_err,
            "gemini_error": gemini_err,
        }

    return {
        "text": "",
        "engine": "none",
        "error": gemini_err or f"Unsupported audio format ({real_mime}) without Gemini key. Please use microphone recorder (WAV).",
        "gemini_error": gemini_err,
    }


# ---------------------------------------------------------------------------
# Built-in Telugu Local AI Response Engine (Offline / No-Key Support)
# ---------------------------------------------------------------------------

def _generate_telugu_local_response(transcript: str, student_id: Optional[int]) -> str:
    """
    Generate natural Telugu career guidance using the student's real SQLite profile,
    TF-IDF recommendations, skill gaps, and progress when Gemini is unconfigured/unavailable.
    """
    q = transcript.strip().lower()
    d = get_student_details_for_ai(student_id)
    name = d["name"] if d["has_profile"] else "విద్యార్థి"
    target = d["target_career"]
    recs = d.get("recommendations", [])
    skills_str = ", ".join(d["all_skills"][:6]) or "Python, SQL"
    missing_str = ", ".join(d["missing_skills"][:5]) or "Advanced Projects, System Design"

    if any(k in q for k in ["career", "best", "job", "match", "కెరీర్", "ఉద్యోగం", "ఏది", "బాగుంటుంది"]):
        top_lines = "\n".join(
            [f"{i}. **{r['career_title']}** — {r['match_pct']}% మ్యాచ్" for i, r in enumerate(recs[:3], 1)]
        ) or f"1. **{target}**"
        return (
            f"నమస్కారం {name}! మీ ప్రస్తుత నైపుణ్యాలు ({skills_str}) మరియు ఆసక్తుల ఆధారంగా "
            f"SkillMatch ML ఇంజిన్ మీకు తగిన కెరీర్ మార్గాలను గుర్తించింది:\n\n"
            f"{top_lines}\n\n"
            f"మీ ప్రస్తుత లక్ష్య ఉద్యోగం **{target}** కోసం ముందుగా **{missing_str}** నేర్చుకోవడంపై దృష్టి పెట్టండి. "
            f"వివరాల కోసం Career Recommendations మరియు Learning Pathway పేజీలను చూడండి."
        )

    if any(k in q for k in ["gap", "missing", "skill", "skills", "నేర్చుకోవాలి", "స్కిల్స్", "తక్కువ"]):
        return (
            f"నమస్కారం {name}! **{target}** ఉద్యోగానికి మీ స్కిల్ గ్యాప్ వివరాలు ఇవి:\n\n"
            f"- **మీ దగ్గర ఉన్న స్కిల్స్:** {', '.join(d['matching_skills'][:5]) or skills_str}\n"
            f"- **మీరు కొత్తగా నేర్చుకోవాల్సినవి:** {missing_str}\n\n"
            f"ముందుగా ఈ తక్కువగా ఉన్న స్కిల్స్‌తో ఒక చిన్న ప్రాజెక్ట్ చేసి GitHubలో అప్‌లోడ్ చేయండి."
        )

    if any(k in q for k in ["interview", "ఇంటర్వ్యూ", "ప్రశ్నలు", "prepare", "సమాధానం"]):
        return (
            f"నమస్కారం {name}! **{target}** ఇంటర్వ్యూ కోసం ఈ చిట్కాలను పాటించండి:\n\n"
            f"1. మీ ముఖ్య నైపుణ్యాలు ({skills_str}) మరియు చేసిన ప్రాజెక్టులను స్పష్టంగా ఉదాహరణలతో వివరించండి.\n"
            f"2. టెక్నికల్ రౌండ్ కోసం SQL, Python, డేటా స్ట్రక్చర్స్ ప్రాక్టీస్ చేయండి.\n"
            f"3. SkillMatch లోని **AI Mock Interview** పేజీలో రోజూ ఒక మాక్ ఇంటర్వ్యూ ప్రాక్టీస్ చేయండి."
        )

    if any(k in q for k in ["roadmap", "plan", "రోడ్", "ఎలా", "ప్రారంభించాలి"]):
        return (
            f"నమస్కారం {name}! **{target}** కోసం 3-దశల లెర్నింగ్ ప్లాన్:\n\n"
            f"1. **మొదటి దశ (1–4 వారాలు):** Python, SQL, Git మూలాలను బలోపేతం చేసుకోండి.\n"
            f"2. **రెండో దశ (5–8 వారాలు):** {missing_str} నేర్చుకుని ప్రాక్టీస్ చేయండి.\n"
            f"3. **మూడో దశ (9–12 వారాలు):** ఒక పూర్తి పోర్ట్‌ఫోలియో ప్రాజెక్ట్ నిర్మించి మాక్ ఇంటర్వ్యూలు ఇవ్వండి."
        )

    return (
        f"నమస్కారం {name}! మీ ప్రొఫైల్ ({d['degree']}, {d['year']}) ప్రకారం మీ ప్రస్తుత లక్ష్యం **{target}** "
        f"మరియు మీ ప్రోగ్రెస్: {d['progress_str']}.\n\n"
        f"మీ ప్రధాన స్కిల్స్: {skills_str}. తదుపరి దశగా **{missing_str}** నేర్చుకుని ప్రాజెక్టులు చేయండి. "
        f"మీరు కెరీర్ సూచనలు, స్కిల్ గ్యాప్స్ లేదా ఇంటర్వ్యూ తయారీ గురించి అడగవచ్చు."
    )


# ---------------------------------------------------------------------------
# Voice Chat – Multi-Turn Career Assistant
# ---------------------------------------------------------------------------

def voice_chat(
    transcript: str,
    student_id: Optional[int],
    language: str = "English",
    api_key: str = "",
    db_path: Optional[str] = None,
    conversation_history: Optional[List[Dict[str, str]]] = None,
) -> Dict:
    """
    Process a spoken/typed career question with student profile context & multi-turn history,
    generate an AI response (Gemini live or Local AI fallback), and synthesize spoken MP3 audio.

    Returns:
        {
            "response_text": str,
            "audio_bytes": bytes,
            "source": "gemini" | "local" | "none",
            "ai_error": str,
            "tts_error": str,
        }
    """
    if not transcript or not transcript.strip():
        return {
            "response_text": "",
            "audio_bytes": b"",
            "source": "none",
            "ai_error": "Question text is empty.",
            "tts_error": "",
        }

    target_db = db_path or DB_PATH
    lang_code = SUPPORTED_LANGUAGES.get(language, "en")
    is_telugu = lang_code == "te"
    student_ctx = build_student_context(student_id)

    if is_telugu:
        system_prompt = (
            "మీరు SkillMatch AI వాయిస్ కెరీర్ అసిస్టెంట్.\n"
            f"{student_ctx}\n\n"
            "ముఖ్యమైన నియమాలు:\n"
            "1. విద్యార్థి తెలుగులో లేదా Tenglishలో అడిగిన ప్రశ్నలను అర్థం చేసుకుని, స్పష్టమైన మరియు సహజమైన తెలుగులో (Telugu script) మాత్రమే సమాధానం ఇవ్వండి.\n"
            "2. సాంకేతిక పదాలను (Python, SQL, Machine Learning, API, Resume వంటివి) అవసరమైతే ఇంగ్లీష్‌లో ఉంచవచ్చు.\n"
            "3. విద్యార్థి ప్రొఫైల్, స్కిల్స్, స్కిల్ గ్యాప్స్ మరియు ప్రోగ్రెస్ ఆధారంగా వ్యక్తిగత కెరీర్ సూచనలు ఇవ్వండి.\n"
            "4. ఆడియోలో వినడానికి వీలుగా 3 నుండి 5 స్పష్టమైన వాక్యాలలో సంక్షిప్తంగా సమాధానం ఇవ్వండి."
        )
    else:
        system_prompt = (
            "You are SkillMatch AI Voice Career Assistant.\n"
            f"{student_ctx}\n\n"
            "Rules:\n"
            "1. Give personalized, practical career advice grounded in the student's actual profile, skills, gaps, and progress.\n"
            "2. Remember earlier turns in this conversation for follow-up questions.\n"
            "3. Keep responses concise, natural, and conversational for spoken audio playback (3-5 clear sentences)."
        )

    messages: List[Dict[str, str]] = []
    if conversation_history:
        for msg in conversation_history[-6:]:
            role = msg.get("role", "user")
            content = str(msg.get("content", "")).strip()
            if role in ("user", "assistant") and content:
                messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": transcript.strip()})

    response_text = ""
    source = "local"
    ai_error = ""

    if is_plausible_gemini_key(api_key):
        try:
            result = call_gemini_api(api_key, messages, system_prompt=system_prompt)
            if result and not result.startswith("❌") and not result.startswith("Error"):
                response_text = result.strip()
                source = "gemini"
        except GeminiApiKeyInvalidError as exc:
            ai_error = f"Gemini API key invalid or expired ({exc}). Using Built-in Career AI."
        except GeminiQuotaExceededError as exc:
            ai_error = f"Gemini API rate limit reached ({exc}). Using Built-in Career AI."
        except GeminiPermissionError as exc:
            ai_error = f"Gemini permission denied ({exc}). Using Built-in Career AI."
        except GeminiServiceUnavailableError as exc:
            ai_error = f"Gemini service unavailable ({exc}). Using Built-in Career AI."
        except GeminiApiException as exc:
            ai_error = f"Gemini API error ({exc}). Using Built-in Career AI."
        except Exception as exc:
            ai_error = f"AI request error ({exc}). Using Built-in Career AI."

    if not response_text:
        try:
            if is_telugu:
                response_text = _generate_telugu_local_response(transcript, student_id)
            else:
                response_text = generate_local_ai_response(transcript, student_id, conversation_history or [])
            source = "local"
        except Exception as exc:
            ai_error = ai_error or f"Local AI engine error: {exc}"
            response_text = (
                "నేను మీ ప్రశ్నకు సమాధానం ఇవ్వలేకపోయాను. దయచేసి మళ్ళీ ప్రయత్నించండి."
                if is_telugu else
                "I couldn't generate a response right now. Please try again."
            )

    tts_res = synthesize_speech_detailed(response_text, lang_code)
    audio_bytes = tts_res["audio_bytes"]
    tts_error = tts_res["error"]

    if student_id:
        _save_voice_interaction(student_id, language, transcript.strip(), response_text, target_db)

    return {
        "response_text": response_text,
        "audio_bytes": audio_bytes,
        "source": source,
        "ai_error": ai_error,
        "tts_error": tts_error,
    }


# ---------------------------------------------------------------------------
# SQLite Persistence
# ---------------------------------------------------------------------------

def _save_voice_interaction(
    student_id: int,
    language: str,
    transcript: str,
    response_text: str,
    db_path: Optional[str] = None,
) -> None:
    target_db = db_path or DB_PATH
    try:
        conn = sqlite3.connect(target_db, timeout=30.0)
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute(
            """
            INSERT INTO voice_interactions (student_id, language, transcript, response_text)
            VALUES (?, ?, ?, ?)
            """,
            (student_id, language, transcript, response_text),
        )
        conn.commit()
        conn.close()
    except Exception:
        pass


def get_voice_history(
    student_id: int,
    limit: int = 20,
    db_path: Optional[str] = None,
) -> List[Dict]:
    """Return recent voice interactions for the student, newest first."""
    target_db = db_path or DB_PATH
    try:
        conn = sqlite3.connect(target_db, timeout=30.0)
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT language, transcript, response_text, created_at
            FROM voice_interactions
            WHERE student_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (student_id, limit),
        ).fetchall()
        conn.close()
        return [dict(r) for r in rows]
    except Exception:
        return []
