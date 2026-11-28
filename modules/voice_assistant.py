"""
SkillMatch – AI Voice Assistant Module
Supports English and Telugu (తెలుగు) career Q&A via:
  - gTTS text-to-speech (MP3 bytes) with markdown sanitization
  - Gemini multimodal transcription (audio → text) across supported models
  - Personalized student context injection via SkillMatch's Gemini / Local AI engine
  - SQLite persistence of voice interactions
"""

import base64
import re
import io
import sqlite3
from typing import Optional, Dict, List

import requests

from database.db_connection import DB_PATH
from modules.ai_chatbot import (
    call_gemini_api,
    generate_local_ai_response,
    build_student_context,
    is_plausible_gemini_key,
)

# ---------------------------------------------------------------------------
# Language config
# ---------------------------------------------------------------------------

SUPPORTED_LANGUAGES = {
    "English": "en",
    "Telugu (తెలుగు)": "te",
}

GEMINI_AUDIO_MODELS = [
    "gemini-flash-lite-latest",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-flash-latest",
]


def _clean_for_tts(text: str) -> str:
    """Strip markdown formatting so TTS reads clean spoken sentences."""
    if not text:
        return ""
    cleaned = re.sub(r"```[\s\S]*?```", " ", text)
    cleaned = re.sub(r"\[([^\]]+)\]\([^\)]+\)", r"\1", cleaned)
    cleaned = re.sub(r"[#*`_~>]+", "", cleaned)
    cleaned = re.sub(r"\n+", ". ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


# ---------------------------------------------------------------------------
# TTS – synthesize speech with gTTS
# ---------------------------------------------------------------------------

def synthesize_speech(text: str, lang_code: str = "en") -> bytes:
    """
    Convert text to MP3 audio bytes using gTTS.
    Returns raw MP3 bytes, or empty bytes if gTTS/network is unavailable.
    """
    spoken = _clean_for_tts(text)
    if not spoken:
        return b""
    try:
        from gtts import gTTS  # type: ignore
        buf = io.BytesIO()
        tts = gTTS(text=spoken[:1200], lang=lang_code, slow=False)
        tts.write_to_fp(buf)
        buf.seek(0)
        return buf.read()
    except ImportError:
        return b""
    except Exception:
        return b""


# ---------------------------------------------------------------------------
# Transcription – Gemini multimodal audio → text
# ---------------------------------------------------------------------------

def transcribe_audio_gemini(
    audio_bytes: bytes,
    mime_type: str = "audio/wav",
    api_key: str = "",
    language: str = "English",
) -> str:
    """
    Use Gemini multimodal API to transcribe audio bytes to text.
    Cascades across currently supported Google AI Studio models.
    Falls back to empty string if API is unavailable.
    """
    if not audio_bytes or not is_plausible_gemini_key(api_key):
        return ""

    lang_hint = "Telugu (in Telugu script)" if language == "Telugu (తెలుగు)" else "English"
    prompt = (
        f"Listen carefully and transcribe this spoken question accurately in {lang_hint}. "
        "Return ONLY the transcribed text, with no extra commentary."
    )

    b64_audio = base64.b64encode(audio_bytes).decode("utf-8")

    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt},
                    {
                        "inlineData": {
                            "mimeType": mime_type,
                            "data": b64_audio,
                        }
                    },
                ]
            }
        ]
    }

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
                        return transcript
        except Exception:
            continue
    return ""


# ---------------------------------------------------------------------------
# Voice Chat – answer career questions
# ---------------------------------------------------------------------------

def voice_chat(
    transcript: str,
    student_id: Optional[int],
    language: str = "English",
    api_key: str = "",
    db_path: Optional[str] = None,
) -> Dict:
    """
    Process a transcribed career question and return an AI response with TTS audio.

    Returns:
        {
            "response_text": str,
            "audio_bytes": bytes,  # MP3 (empty if gTTS/network unavailable)
            "source": "gemini" | "local" | "none",
        }
    """
    if not transcript or not transcript.strip():
        return {"response_text": "", "audio_bytes": b"", "source": "none"}

    target_db = db_path or DB_PATH
    lang_code = SUPPORTED_LANGUAGES.get(language, "en")
    is_telugu = lang_code == "te"

    student_ctx = build_student_context(student_id)

    if is_telugu:
        system_prompt = (
            "మీరు SkillMatch AI కెరీర్ అసిస్టెంట్.\n"
            f"{student_ctx}\n\n"
            "నియమాలు:\n"
            "1. విద్యార్థుల కెరీర్ ప్రశ్నలకు స్పష్టమైన, సరళమైన తెలుగులో (Telugu script) సమాధానం ఇవ్వండి.\n"
            "2. Python, SQL, Machine Learning, Data Science వంటి సాంకేతిక పదాలను ఇంగ్లీష్‌లో ఉంచవచ్చు.\n"
            "3. విద్యార్థి skills, target career ఆధారంగా వ్యక్తిగత సూచనలు ఇవ్వండి. 3-5 వాక్యాలలో సంక్షిప్తంగా చెప్పండి."
        )
    else:
        system_prompt = (
            "You are SkillMatch AI Voice Career Assistant.\n"
            f"{student_ctx}\n\n"
            "Rules:\n"
            "1. Give personalized, practical career guidance tailored to the student's profile and target career.\n"
            "2. Keep responses concise, conversational, and easy to listen to aloud (3-5 crisp sentences)."
        )

    response_text = ""
    source = "local"

    if is_plausible_gemini_key(api_key):
        try:
            messages = [{"role": "user", "content": transcript.strip()}]
            result = call_gemini_api(api_key, messages, system_prompt=system_prompt)
            if result and not result.startswith("❌") and not result.startswith("Error"):
                response_text = result.strip()
                source = "gemini"
        except Exception:
            pass

    if not response_text:
        try:
            local_reply = generate_local_ai_response(transcript, student_id, [])
            if is_telugu:
                response_text = (
                    "నమస్కారం! మీరు అడిగిన ప్రశ్నకు SkillMatch Built-in AI సూచనలు:\n\n"
                    + local_reply
                )
            else:
                response_text = local_reply
            source = "local"
        except Exception:
            response_text = (
                "నేను మీ ప్రశ్నకు సమాధానం ఇవ్వలేకపోయాను. దయచేసి మళ్ళీ ప్రయత్నించండి."
                if is_telugu else
                "I couldn't generate a response. Please try again."
            )

    audio_bytes = synthesize_speech(response_text, lang_code)

    if student_id:
        _save_voice_interaction(student_id, language, transcript.strip(), response_text, target_db)

    return {
        "response_text": response_text,
        "audio_bytes": audio_bytes,
        "source": source,
    }


# ---------------------------------------------------------------------------
# SQLite persistence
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
