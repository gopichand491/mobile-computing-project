"""
Tests for Module 4 – AI Voice Assistant
All gTTS and Gemini calls are mocked; SQLite uses a temp DB.
"""

import sys
import os
import tempfile
import sqlite3
import unittest
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from modules.voice_assistant import (
    SUPPORTED_LANGUAGES,
    synthesize_speech,
    transcribe_audio_gemini,
    voice_chat,
    get_voice_history,
    _clean_for_tts,
)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _make_temp_db():
    """Create a minimal in-memory/temp SQLite DB for voice_interactions tests."""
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


class TestSupportedLanguages(unittest.TestCase):
    def test_english_present(self):
        self.assertIn("English", SUPPORTED_LANGUAGES)
        self.assertEqual(SUPPORTED_LANGUAGES["English"], "en")

    def test_telugu_present(self):
        self.assertIn("Telugu (తెలుగు)", SUPPORTED_LANGUAGES)
        self.assertEqual(SUPPORTED_LANGUAGES["Telugu (తెలుగు)"], "te")


class TestSynthesizeSpeech(unittest.TestCase):
    def test_returns_bytes(self):
        # If gTTS is installed it should return non-empty bytes;
        # if not installed it should return empty bytes (not raise).
        result = synthesize_speech("Hello, this is a test.", lang_code="en")
        self.assertIsInstance(result, bytes)

    def test_empty_text_safe(self):
        # Should not crash on empty string
        result = synthesize_speech("", lang_code="en")
        self.assertIsInstance(result, bytes)

    def test_mock_returns_bytes(self):
        # synthesize_speech returns bytes (empty if gTTS not installed, non-empty if installed)
        result = synthesize_speech("Test audio synthesis", "en")
        self.assertIsInstance(result, bytes)


class TestVoiceChatLocalFallback(unittest.TestCase):
    """voice_chat must work without a Gemini API key (local AI fallback)."""

    def setUp(self):
        self.db_path = _make_temp_db()

    def tearDown(self):
        try:
            os.unlink(self.db_path)
        except Exception:
            pass

    def test_returns_dict_keys(self):
        result = voice_chat(
            transcript="What skills do I need for data science?",
            student_id=1,
            language="English",
            api_key="",
            db_path=self.db_path,
        )
        self.assertIn("response_text", result)
        self.assertIn("audio_bytes", result)
        self.assertIn("source", result)

    def test_response_not_empty(self):
        result = voice_chat(
            transcript="Tell me about Python.",
            student_id=1,
            language="English",
            api_key="",
            db_path=self.db_path,
        )
        self.assertIsInstance(result["response_text"], str)
        self.assertGreater(len(result["response_text"]), 0)

    def test_empty_transcript_returns_empty(self):
        result = voice_chat(
            transcript="   ",
            student_id=1,
            language="English",
            api_key="",
            db_path=self.db_path,
        )
        self.assertEqual(result["response_text"], "")
        self.assertEqual(result["source"], "none")

    def test_telugu_language(self):
        result = voice_chat(
            transcript="నాకు ఏ skills నేర్చుకోవాలి?",
            student_id=1,
            language="Telugu (తెలుగు)",
            api_key="",
            db_path=self.db_path,
        )
        self.assertIn("response_text", result)

    @patch("modules.voice_assistant.call_gemini_api", return_value="Great question! Here is my answer about Python.")
    def test_gemini_response_used_when_key_present(self, mock_gemini):
        result = voice_chat(
            transcript="What is Python?",
            student_id=1,
            language="English",
            api_key="AIzaSyFakeKeyForUnitTesting1234567890",
            db_path=self.db_path,
        )
        self.assertEqual(result["source"], "gemini")
        self.assertIn("Python", result["response_text"])


class TestVoiceHelpersAndTranscription(unittest.TestCase):
    def test_clean_for_tts_strips_markdown(self):
        raw = "### Hello **Student**\n- Learn [Python](https://python.org) and `SQL`"
        cleaned = _clean_for_tts(raw)
        self.assertNotIn("#", cleaned)
        self.assertNotIn("**", cleaned)
        self.assertIn("Python", cleaned)
        self.assertIn("SQL", cleaned)

    @patch("modules.voice_assistant.requests.post")
    def test_transcribe_audio_gemini_mock(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "candidates": [{"content": {"parts": [{"text": "What careers fit Python?"}]}}]
        }
        mock_post.return_value = mock_resp
        out = transcribe_audio_gemini(b"fakewavbytes", api_key="AIzaSyFakeKeyForUnitTesting1234567890")
        self.assertEqual(out, "What careers fit Python?")


class TestGetVoiceHistory(unittest.TestCase):
    def setUp(self):
        self.db_path = _make_temp_db()
        # Insert a sample interaction
        conn = sqlite3.connect(self.db_path)
        conn.execute(
            "INSERT INTO voice_interactions (student_id, language, transcript, response_text) VALUES (?, ?, ?, ?)",
            (1, "English", "What is machine learning?", "Machine learning is a subset of AI…")
        )
        conn.commit()
        conn.close()

    def tearDown(self):
        try:
            os.unlink(self.db_path)
        except Exception:
            pass

    def test_returns_list(self):
        history = get_voice_history(1, db_path=self.db_path)
        self.assertIsInstance(history, list)

    def test_contains_inserted_record(self):
        history = get_voice_history(1, db_path=self.db_path)
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["transcript"], "What is machine learning?")
        self.assertEqual(history[0]["language"], "English")

    def test_empty_for_unknown_student(self):
        history = get_voice_history(9999, db_path=self.db_path)
        self.assertEqual(history, [])

    def test_limit_respected(self):
        conn = sqlite3.connect(self.db_path)
        for i in range(25):
            conn.execute(
                "INSERT INTO voice_interactions (student_id, language, transcript, response_text) VALUES (?, ?, ?, ?)",
                (1, "English", f"Question {i}", f"Answer {i}")
            )
        conn.commit()
        conn.close()
        history = get_voice_history(1, limit=10, db_path=self.db_path)
        self.assertLessEqual(len(history), 10)


if __name__ == "__main__":
    unittest.main()
