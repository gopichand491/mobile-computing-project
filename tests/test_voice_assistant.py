"""
Tests for Module 4 – AI Voice Assistant
Covers:
  - Language support (English & Telugu)
  - Audio telemetry inspection (format, sample rate, duration, size, silent detection)
  - WAV normalization & low-gain boost to 16-bit PCM WAV (float32 -> int16, multi-channel -> mono)
  - Dual STT pipeline: Gemini multimodal mock & SpeechRecognition fallback + non-silent errors
  - Multi-turn context injection & Telugu/English Local + Gemini AI chat + API error reporting
  - gTTS spoken digest & audio synthesis validation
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
    _build_spoken_digest,
    _clean_for_tts,
    _detect_mime_type,
    get_voice_history,
    get_windows_audio_input_diagnostics,
    inspect_audio_bytes,
    is_virtual_mic_name,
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


def _make_pcm16_wav_bytes(duration_sec: float = 0.5, rate: int = 16000, amp: int = 8000) -> bytes:
    """Create valid 16-bit PCM WAV bytes (audible sine wave by default) for testing."""
    buf = io.BytesIO()
    t = np.linspace(0, duration_sec, int(rate * duration_sec), endpoint=False)
    samples = (amp * np.sin(2 * np.pi * 440 * t)).astype(np.int16).tobytes()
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
    def test_inspect_audio_reports_full_telemetry(self):
        wav_b = _make_pcm16_wav_bytes(duration_sec=1.0, rate=16000, amp=6000)
        tel = inspect_audio_bytes(wav_b)
        self.assertTrue(tel["valid"])
        self.assertEqual(tel["mime_type"], "audio/wav")
        self.assertEqual(tel["sample_rate"], 16000)
        self.assertEqual(tel["channels"], 1)
        self.assertEqual(tel["bit_depth"], 16)
        self.assertAlmostEqual(tel["duration_sec"], 1.0, places=1)
        self.assertGreater(tel["peak"], 5000)
        self.assertFalse(tel["is_silent"])

    def test_detects_silent_recording(self):
        silent_wav = _make_pcm16_wav_bytes(duration_sec=0.5, amp=0)
        tel = inspect_audio_bytes(silent_wav)
        self.assertTrue(tel["valid"])
        self.assertTrue(tel["is_silent"])
        self.assertFalse(tel["voice_detected"])

    def test_identifies_virtual_drivers_and_reports_diagnostics(self):
        self.assertTrue(is_virtual_mic_name("Microphone (DeskIn(R) Virtual Audio)"))
        self.assertFalse(is_virtual_mic_name("Microphone Array (2- Realtek(R) Audio)"))
        diag = get_windows_audio_input_diagnostics()
        self.assertIn("devices", diag)
        self.assertIn("has_virtual_default", diag)

    def test_virtual_driver_silence_error_guides_user(self):
        silent_wav = _make_pcm16_wav_bytes(duration_sec=1.0, amp=1)
        res = transcribe_audio(silent_wav, language="English", device_label="Microphone (DeskIn(R) Virtual Audio)")
        self.assertEqual(res["text"], "")
        self.assertIn("virtual driver", res["error"].lower())

    def test_normalizes_float32_wav_and_boosts_quiet_gain(self):
        from scipy.io import wavfile
        buf = io.BytesIO()
        t = np.linspace(0, 0.25, 4000, endpoint=False)
        arr = (0.02 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
        wavfile.write(buf, 16000, arr)
        out, err = normalize_wav_to_pcm16(buf.getvalue(), normalize_gain=True)
        self.assertEqual(err, "")
        with wave.open(io.BytesIO(out), "rb") as wf:
            self.assertEqual(wf.getsampwidth(), 2)
            pcm = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16)
            self.assertGreater(int(np.max(np.abs(pcm))), 3000)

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

    def test_spoken_digest_bounds_length(self):
        long_txt = "Sentence one about Python. " * 40
        digest = _build_spoken_digest(long_txt, max_chars=250)
        self.assertLessEqual(len(digest), 250)
        self.assertTrue(digest.endswith("."))


class TestSpeechToTextPipeline(unittest.TestCase):
    def test_empty_audio_never_silent(self):
        res = transcribe_audio(b"tiny")
        self.assertEqual(res["text"], "")
        self.assertTrue(len(res["error"]) > 10)

    def test_silent_wav_returns_meaningful_warning(self):
        silent_wav = _make_pcm16_wav_bytes(duration_sec=1.0, amp=0)
        res = transcribe_audio(silent_wav, api_key="", language="English")
        self.assertEqual(res["text"], "")
        self.assertIn("silent", res["error"].lower())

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

    @patch("modules.voice_assistant.requests.post")
    def test_gemini_400_model_error_cascades_to_next_model(self, mock_post):
        bad = MagicMock(status_code=400, text='{"error":{"message":"Invalid media type for this model"}}')
        bad.json.return_value = {"error": {"message": "Invalid media type for this model"}}
        good = MagicMock(status_code=200)
        good.json.return_value = {"candidates": [{"content": {"parts": [{"text": "Recovered transcript"}]}}]}
        mock_post.side_effect = [bad, good]
        out = transcribe_audio_gemini(_make_pcm16_wav_bytes(), api_key="AIzaSyFakeKeyForUnitTesting1234567890")
        self.assertEqual(out, "Recovered transcript")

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
            transcript="What skills do I need for Data Scientist?",
            student_id=1,
            language="English",
            api_key="",
            db_path=self.db_path,
        )
        self.assertEqual(res["source"], "local")
        self.assertIn("Data Scientist", res["response_text"])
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

    @patch("modules.voice_assistant.synthesize_speech_detailed", return_value={"audio_bytes": b"ID3fakemp3bytes" + b"\x00" * 160, "valid": True, "error": ""})
    @patch("modules.voice_assistant.call_gemini_api", return_value="మీ Python మరియు SQL నైపుణ్యాలకు Data Analyst కెరీర్ చాలా బాగుంటుంది.")
    def test_telugu_gemini_voice_chat_and_sqlite_save(self, mock_gemini, mock_tts):
        res = voice_chat(
            transcript="నాకు ఏ కెరీర్ బాగుంటుంది?",
            student_id=1,
            language="Telugu (తెలుగు)",
            api_key="AIzaSyFakeKeyForUnitTesting1234567890",
            db_path=self.db_path,
        )
        self.assertEqual(res["source"], "gemini")
        self.assertIn("Data Analyst", res["response_text"])
        self.assertTrue(len(res["audio_bytes"]) > 128)
        saved = get_voice_history(1, db_path=self.db_path)
        self.assertTrue(any("నాకు ఏ కెరీర్ బాగుంటుంది?" in row["transcript"] for row in saved))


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
