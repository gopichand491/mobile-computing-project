"""
Tests for Module 4 – AI Voice Assistant
Covers:
  - Language support (English & Telugu)
  - WAV format validation & normalization to 16-bit PCM WAV (float32 -> int16)
  - Dual STT pipeline: Gemini multimodal mock & SpeechRecognition fallback mock + non-silent errors
  - Multi-turn context injection & Telugu/English Local + Gemini AI chat + API error reporting
  - gTTS audio synthesis validation & clean markdown stripping
  - SQLite persistence of voice interactions
"""

import io
import os
import sqlite3
import sys
import tempfile
import unittest
import wave
from unittest.mock import MagicMock, patch

import numpy as np

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from modules.voice_assistant import (
    SUPPORTED_LANGUAGES,
    _clean_for_tts,
    _detect_mime_type,
    get_voice_history,
    normalize_wav_to_pcm16,
    synthesize_speech,
    synthesize_speech_detailed,
    transcribe_audio,
    transcribe_audio_gemini,
    voice_chat,
)


def _make_temp_db():
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    db_path = tmp.name
    tmp.close()
    conn = sqlite3.connect(db_path)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS voice_interactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER,
            language TEXT,
            transcript TEXT,
            response_text TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS student_skills (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER,
            skill_name TEXT
        )
    """)
    conn.execute("INSERT INTO students (name) VALUES ('Test Student')")
    conn.commit()
    conn.close()
    return db_path


def _make_pcm16_wav_bytes(duration_sec: float = 0.25, rate: int = 16000) -> bytes:
    """Create valid 16-bit PCM WAV bytes for offline testing."""
    buf = io.BytesIO()
    samples = (np.zeros(int(rate * duration_sec), dtype=np.int16)).tobytes()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(samples)
    return buf.getvalue()


class TestSupportedLanguages(unittest.TestCase):
    def test_english_present(self):
        self.assertIn("English", SUPPORTED_LANGUAGES)
        self.assertEqual(SUPPORTED_LANGUAGES["English"], "en")

    def test_telugu_present(self):
        self.assertIn("Telugu (తెలుగు)", SUPPORTED_LANGUAGES)
        self.assertEqual(SUPPORTED_LANGUAGES["Telugu (తెలుగు)"], "te")


class TestAudioValidationAndNormalization(unittest.TestCase):
    def test_detects_wav_mime(self):
        wav_b = _make_pcm16_wav_bytes()
        self.assertEqual(_detect_mime_type(wav_b, "audio/ogg"), "audio/wav")

    def test_normalizes_pcm16_wav_cleanly(self):
        wav_b = _make_pcm16_wav_bytes()
        out, err = normalize_wav_to_pcm16(wav_b)
        self.assertEqual(err, "")
        self.assertIsNotNone(out)
        with wave.open(io.BytesIO(out), "rb") as wf:
            self.assertEqual(wf.getsampwidth(), 2)
            self.assertGreater(wf.getnframes(), 0)

    def test_normalizes_float32_wav_to_pcm16(self):
        from scipy.io import wavfile
        buf = io.BytesIO()
        arr = np.linspace(-0.5, 0.5, 4000, dtype=np.float32)
        wavfile.write(buf, 16000, arr)
        out, err = normalize_wav_to_pcm16(buf.getvalue())
        self.assertEqual(err, "")
        with wave.open(io.BytesIO(out), "rb") as wf:
            self.assertEqual(wf.getsampwidth(), 2)

    def test_rejects_empty_audio_with_clear_error(self):
        out, err = normalize_wav_to_pcm16(b"")
        self.assertIsNone(out)
        self.assertTrue(len(err) > 5)


class TestSynthesizeSpeech(unittest.TestCase):
    def test_returns_bytes(self):
        result = synthesize_speech("Hello, this is a test.", lang_code="en")
        self.assertIsInstance(result, bytes)

    def test_empty_text_safe(self):
        res = synthesize_speech_detailed("", lang_code="en")
        self.assertEqual(res["audio_bytes"], b"")
        self.assertFalse(res["valid"])
        self.assertTrue(len(res["error"]) > 0)


class TestSpeechToTextPipeline(unittest.TestCase):
    def test_empty_audio_never_silent(self):
        res = transcribe_audio(b"tiny")
        self.assertEqual(res["text"], "")
        self.assertTrue(len(res["error"]) > 10)

    @patch("modules.voice_assistant.requests.post")
    def test_transcribe_audio_gemini_mock(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "candidates": [{"content": {"parts": [{"text": "What careers fit Python?"}]}}]
        }
        mock_post.return_value = mock_resp
        out = transcribe_audio_gemini(_make_pcm16_wav_bytes(), api_key="AIzaSyFakeKeyForUnitTesting1234567890")
        self.assertEqual(out, "What careers fit Python?")

    @patch("modules.voice_assistant._transcribe_with_speech_recognition", return_value=("నాకు ఏ కెరీర్ బాగుంటుంది", ""))
    def test_falls_back_to_speech_recognition_without_gemini_key(self, mock_sr):
        res = transcribe_audio(_make_pcm16_wav_bytes(), api_key="", language="Telugu (తెలుగు)")
        self.assertEqual(res["text"], "నాకు ఏ కెరీర్ బాగుంటుంది")
        self.assertEqual(res["engine"], "Google Web Speech (Fallback)")
        self.assertEqual(res["error"], "")


class TestVoiceChatContextAndFallbacks(unittest.TestCase):
    def setUp(self):
        self.db_path = _make_temp_db()

    def tearDown(self):
        try:
            os.unlink(self.db_path)
        except Exception:
            pass

    def test_english_local_fallback_works(self):
        res = voice_chat(
            transcript="What skills do I need for data science?",
            student_id=1,
            language="English",
            api_key="",
            db_path=self.db_path,
        )
        self.assertEqual(res["source"], "local")
        self.assertGreater(len(res["response_text"]), 20)
        self.assertIn("ai_error", res)
        self.assertIn("tts_error", res)

    def test_telugu_local_fallback_responds_in_telugu(self):
        res = voice_chat(
            transcript="నా skills కి ఏ career బాగుంటుంది?",
            student_id=1,
            language="Telugu (తెలుగు)",
            api_key="",
            db_path=self.db_path,
        )
        self.assertEqual(res["source"], "local")
        self.assertIn("నమస్కారం", res["response_text"])

    def test_empty_transcript_returns_error(self):
        res = voice_chat("   ", student_id=1, language="English", api_key="", db_path=self.db_path)
        self.assertEqual(res["source"], "none")
        self.assertTrue(len(res["ai_error"]) > 0)

    @patch("modules.voice_assistant.call_gemini_api", return_value="Based on your Python skills, try Data Engineering.")
    def test_gemini_receives_conversation_history(self, mock_gemini):
        history = [
            {"role": "user", "content": "I know Python."},
            {"role": "assistant", "content": "Great foundation!"},
        ]
        res = voice_chat(
            transcript="What should I learn next?",
            student_id=1,
            language="English",
            api_key="AIzaSyFakeKeyForUnitTesting1234567890",
            db_path=self.db_path,
            conversation_history=history,
        )
        self.assertEqual(res["source"], "gemini")
        called_msgs = mock_gemini.call_args[0][1]
        self.assertEqual(len(called_msgs), 3)
        self.assertEqual(called_msgs[0]["content"], "I know Python.")


class TestVoiceHelpersAndHistory(unittest.TestCase):
    def setUp(self):
        self.db_path = _make_temp_db()
        conn = sqlite3.connect(self.db_path)
        conn.execute(
            "INSERT INTO voice_interactions (student_id, language, transcript, response_text) VALUES (?, ?, ?, ?)",
            (1, "English", "What is machine learning?", "Machine learning is a subset of AI."),
        )
        conn.commit()
        conn.close()

    def tearDown(self):
        try:
            os.unlink(self.db_path)
        except Exception:
            pass

    def test_clean_for_tts_strips_markdown(self):
        raw = "### Hello **Student**\n- Learn [Python](https://python.org) and `SQL`"
        cleaned = _clean_for_tts(raw)
        self.assertNotIn("#", cleaned)
        self.assertNotIn("**", cleaned)
        self.assertIn("Python", cleaned)
        self.assertIn("SQL", cleaned)

    def test_history_persistence_and_limit(self):
        history = get_voice_history(1, db_path=self.db_path)
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["transcript"], "What is machine learning?")
        self.assertEqual(get_voice_history(9999, db_path=self.db_path), [])


if __name__ == "__main__":
    unittest.main()
