"""
SkillMatch – AI Voice Assistant Module
Supports English and Telugu (తెలుగు) career Q&A with:
  - Audio inspection (format, sample rate, channels, bit depth, duration, size, volume peak/RMS)
  - Audio normalization to 16-bit PCM WAV with low-gain boost for quiet laptop microphones
  - Dual-engine Speech-to-Text:
      1. Google Gemini multimodal audio transcription (primary when API key is configured)
      2. SpeechRecognition Google Web Speech API fallback (zero-key, supports en-IN & te-IN)
  - Multi-turn context-aware AI career guidance integrated with student SQLite profile
    (Gemini Cloud + genuine Telugu/English Built-in Local AI fallback)
  - Fast, timeout-bounded gTTS MP3 voice synthesis with validation & error reporting
  - SQLite persistence of voice interactions
"""

import base64
import concurrent.futures
import ctypes
import io
import re
import sqlite3
import sys
import wave
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import requests

from database.db_connection import DB_PATH
from modules.ai_chatbot import (
    GEMINI_CHAT_MODELS,
    GeminiApiException,
    GeminiApiKeyInvalidError,
    GeminiPermissionError,
    GeminiQuotaExceededError,
    GeminiServiceUnavailableError,
    build_student_context,
    call_gemini_api,
    discover_supported_gemini_models,
    generate_local_ai_response,
    get_student_details_for_ai,
    is_plausible_gemini_key,
    redact_api_key,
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

GEMINI_AUDIO_MODELS = list(GEMINI_CHAT_MODELS)


def _clean_for_tts(text: str) -> str:
    """Strip markdown syntax so spoken TTS sounds clear and natural."""
    if not text:
        return ""
    cleaned = re.sub(r"```[\s\S]*?```", " ", text)
    cleaned = re.sub(r"\[([^\]]+)\]\([^\)]+\)", r"\1", cleaned)
    cleaned = re.sub(r"[#*`_~>|•✓✗❌✅🎯📉🗺️💼🤖🎙️🔊🚀💡🎓🛠️👤🎉⚠️🟢🟡🔴]+", " ", cleaned)
    cleaned = re.sub(r"[:;]+", ", ", cleaned)
    cleaned = re.sub(r"\n+", ". ", cleaned)
    cleaned = re.sub(r"\.\s*\.", ".", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _build_spoken_digest(text: str, max_chars: int = 280) -> str:
    """
    Create a concise, sentence-complete spoken digest (<= max_chars)
    so gTTS synthesizes responsive 2-5s audio instead of slow multi-minute clips.
    """
    cleaned = _clean_for_tts(text)
    if len(cleaned) <= max_chars:
        return cleaned
    sentences = re.split(r"(?<=[.!?।])\s+", cleaned)
    picked: List[str] = []
    total = 0
    for s in sentences:
        s = s.strip()
        if not s:
            continue
        if total + len(s) + 1 <= max_chars:
            picked.append(s)
            total += len(s) + 1
        else:
            break
    if picked:
        return " ".join(picked)
    cut = cleaned[:max_chars].rsplit(" ", 1)[0].strip()
    return (cut + ".") if cut and not cut.endswith(".") else cleaned[:max_chars]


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


_VIRTUAL_MIC_KEYWORDS = (
    "deskin", "virtual", "vb-audio", "cable", "stereo mix",
    "loopback", "voicemeeter", "manycam", "droidcam", "what u hear",
)


def is_virtual_mic_name(device_name: str) -> bool:
    """Return True if an audio input device label looks like a virtual/remote audio driver."""
    low = (device_name or "").strip().lower()
    return any(k in low for k in _VIRTUAL_MIC_KEYWORDS)


def get_windows_audio_input_diagnostics() -> Dict[str, Any]:
    """
    Inspect local Windows multimedia audio input devices (`winmm.dll`) and identify
    whether the OS default input (`device 0`) is a virtual/remote driver vs physical mic.
    Returns empty lists gracefully on Linux/Cloud platforms.
    """
    diag: Dict[str, Any] = {
        "platform": sys.platform,
        "devices": [],
        "default_device": "",
        "physical_candidates": [],
        "has_virtual_default": False,
        "privacy_mic_allowed": None,
    }
    if not sys.platform.startswith("win"):
        return diag

    try:
        import winreg  # type: ignore

        sub = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, sub) as k:
            val, _ = winreg.QueryValueEx(k, "Value")
            diag["privacy_mic_allowed"] = str(val).strip().lower() == "allow"
    except Exception:
        diag["privacy_mic_allowed"] = None

    try:
        import ctypes.wintypes as wt

        winmm = ctypes.windll.winmm

        class _WAVEINCAPS(ctypes.Structure):
            _fields_ = [
                ("wMid", wt.WORD),
                ("wPid", wt.WORD),
                ("vDriverVersion", wt.UINT),
                ("szPname", wt.WCHAR * 32),
                ("dwFormats", wt.DWORD),
                ("wChannels", wt.WORD),
                ("wReserved1", wt.WORD),
            ]

        n = int(winmm.waveInGetNumDevs())
        devs: List[Dict[str, Any]] = []
        for idx in range(n):
            caps = _WAVEINCAPS()
            if winmm.waveInGetDevCapsW(idx, ctypes.byref(caps), ctypes.sizeof(caps)) == 0:
                name = str(caps.szPname).strip()
                is_virt = is_virtual_mic_name(name)
                devs.append({
                    "index": idx,
                    "name": name,
                    "channels": int(caps.wChannels),
                    "is_default": idx == 0,
                    "is_virtual": is_virt,
                })
        diag["devices"] = devs
        if devs:
            diag["default_device"] = devs[0]["name"]
            diag["has_virtual_default"] = bool(devs[0]["is_virtual"])
            diag["physical_candidates"] = [d["name"] for d in devs if not d["is_virtual"]]
    except Exception:
        pass

    return diag


def inspect_audio_bytes(audio_bytes: bytes, declared_mime: str = "audio/wav") -> Dict[str, Any]:
    """
    Inspect recorded/uploaded audio telemetry: format, sample rate, channels,
    bit depth, duration, byte size, signal amplitude (peak & RMS), and voice detection.
    """
    size_bytes = len(audio_bytes) if audio_bytes else 0
    mime = _detect_mime_type(audio_bytes, declared_mime)
    info: Dict[str, Any] = {
        "valid": False,
        "mime_type": mime,
        "size_bytes": size_bytes,
        "sample_rate": 0,
        "channels": 0,
        "bit_depth": 0,
        "duration_sec": 0.0,
        "peak": 0,
        "rms": 0.0,
        "is_silent": True,
        "voice_detected": False,
        "signal_quality": "silent",
        "error": "",
    }
    if size_bytes < 44:
        info["error"] = "Audio file is empty or too short (< 44 bytes)."
        return info

    if mime != "audio/wav":
        info["valid"] = True
        info["is_silent"] = False
        info["voice_detected"] = True
        info["signal_quality"] = "good"
        return info

    def _classify_amplitude(peak_val: int, rms_val: float) -> Tuple[bool, bool, str]:
        silent = peak_val < 150
        voice = (peak_val >= 200) and (rms_val >= 20.0)
        qual = "silent" if silent else ("weak" if peak_val < 1200 else "good")
        return silent, voice, qual

    # Parse standard PCM WAV via `wave`
    try:
        with wave.open(io.BytesIO(audio_bytes), "rb") as wf:
            ch = wf.getnchannels()
            sw = wf.getsampwidth()
            sr = wf.getframerate()
            nf = wf.getnframes()
            raw_frames = wf.readframes(nf)
        info["channels"] = ch
        info["bit_depth"] = sw * 8
        info["sample_rate"] = sr
        info["duration_sec"] = round(nf / sr, 2) if sr > 0 else 0.0
        if nf == 0 or sr == 0:
            info["error"] = "WAV header reports 0 audio frames (microphone may be muted)."
            return info

        if sw == 2:
            arr = np.frombuffer(raw_frames, dtype=np.int16).astype(np.float64)
            arr = arr - np.mean(arr) if arr.size else arr
            peak = int(np.max(np.abs(arr))) if arr.size else 0
            rms = float(np.sqrt(np.mean(arr ** 2))) if arr.size else 0.0
            info["peak"] = peak
            info["rms"] = round(rms, 1)
            info["is_silent"], info["voice_detected"], info["signal_quality"] = _classify_amplitude(peak, rms)
        elif sw == 1:
            arr = np.frombuffer(raw_frames, dtype=np.uint8).astype(np.float64) - 128.0
            peak = int(np.max(np.abs(arr)) * 256) if arr.size else 0
            rms = float(np.sqrt(np.mean((arr * 256.0) ** 2))) if arr.size else 0.0
            info["peak"] = peak
            info["rms"] = round(rms, 1)
            info["is_silent"], info["voice_detected"], info["signal_quality"] = _classify_amplitude(peak, rms)
        else:
            info["is_silent"] = False
            info["voice_detected"] = True
            info["signal_quality"] = "good"

        info["valid"] = True
        return info
    except Exception:
        pass

    # Fallback: IEEE float32 / non-standard WAV via scipy.io.wavfile
    try:
        from scipy.io import wavfile  # type: ignore

        sr, data = wavfile.read(io.BytesIO(audio_bytes))
        arr = np.asarray(data, dtype=np.float64)
        nf = arr.shape[0] if arr.ndim > 0 else 0
        ch = arr.shape[1] if arr.ndim > 1 else 1
        if nf == 0 or sr <= 0:
            info["error"] = "Decoded WAV contains 0 samples."
            return info
        info["sample_rate"] = int(sr)
        info["channels"] = int(ch)
        info["bit_depth"] = np.asarray(data).dtype.itemsize * 8
        info["duration_sec"] = round(nf / sr, 2)
        if np.issubdtype(np.asarray(data).dtype, np.floating):
            arr16 = np.clip(arr, -1.0, 1.0) * 32767.0
        else:
            arr16 = arr
        peak = int(np.max(np.abs(arr16)))
        rms = float(np.sqrt(np.mean(arr16 ** 2)))
        info["peak"] = peak
        info["rms"] = round(rms, 1)
        info["is_silent"], info["voice_detected"], info["signal_quality"] = _classify_amplitude(peak, rms)
        info["valid"] = True
        return info
    except Exception as exc:
        info["error"] = f"Invalid or unreadable WAV file: {exc}"
        return info


def normalize_wav_to_pcm16(
    audio_bytes: bytes,
    normalize_gain: bool = True,
) -> Tuple[Optional[bytes], str]:
    """
    Validate and normalize WAV bytes (including float32 or multi-channel WAV)
    into clean 16-bit mono/PCM WAV readable by SpeechRecognition & Gemini.
    Applies safe gain boost for quiet laptop microphones (0 < peak < 4000).
    Returns (normalized_wav_bytes, error_message).
    """
    if not audio_bytes or len(audio_bytes) < 44:
        return None, "Recorded audio is empty or too short (< 44 bytes)."

    mime = _detect_mime_type(audio_bytes)
    if mime != "audio/wav":
        return None, f"Audio format is {mime}; PCM normalization expects WAV."

    rate = 16000
    pcm16: Optional[np.ndarray] = None

    try:
        with wave.open(io.BytesIO(audio_bytes), "rb") as wf:
            sampwidth = wf.getsampwidth()
            n_frames = wf.getnframes()
            rate = wf.getframerate()
            n_ch = wf.getnchannels()
            if n_frames == 0 or rate <= 0:
                return None, "Recording contains 0 audio frames (microphone may be muted)."
            if sampwidth == 2:
                raw_frames = wf.readframes(n_frames)
                arr = np.frombuffer(raw_frames, dtype=np.int16)
                if n_ch > 1:
                    arr = arr.reshape(-1, n_ch).mean(axis=1).astype(np.int16)
                pcm16 = arr
                if not normalize_gain and n_ch == 1:
                    return audio_bytes, ""
    except Exception:
        pcm16 = None

    if pcm16 is None:
        try:
            from scipy.io import wavfile  # type: ignore

            rate, data = wavfile.read(io.BytesIO(audio_bytes))
            if data.size == 0 or rate <= 0:
                return None, "Recording contains no audio samples."
            arr = np.asarray(data)
            if np.issubdtype(arr.dtype, np.floating):
                arr = np.clip(arr, -1.0, 1.0) * 32767.0
            elif arr.dtype == np.int32:
                arr = arr >> 16
            elif arr.dtype == np.uint8:
                arr = (arr.astype(np.int16) - 128) << 8
            if arr.ndim > 1:
                arr = arr.mean(axis=1)
            pcm16 = arr.astype(np.int16)
        except Exception as exc:
            return None, f"Could not decode WAV audio: {exc}"

    # Preserve authentic good PCM16 recordings unmodified; only apply safe gentle gain for real weak voice (>= 150)
    arr_f = pcm16.astype(np.float64)
    arr_f = arr_f - np.mean(arr_f)
    peak = float(np.max(np.abs(arr_f))) if arr_f.size else 0.0
    if normalize_gain and 150.0 <= peak < 1500.0:
        gain = min(8000.0 / peak, 6.0)
        arr_f = np.clip(arr_f * gain, -32767.0, 32767.0)
        pcm16 = arr_f.astype(np.int16)
    elif peak == 0.0:
        pass
    else:
        pcm16 = np.clip(arr_f, -32767.0, 32767.0).astype(np.int16)

    out = io.BytesIO()
    with wave.open(out, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(int(rate))
        wf.writeframes(pcm16.tobytes())
    return out.getvalue(), ""


# ---------------------------------------------------------------------------
# Text-to-Speech (gTTS with fast digest + timeout guard)
# ---------------------------------------------------------------------------

def _run_gtts_bytes(snippet: str, lang_code: str, tld: Optional[str] = None) -> bytes:
    from gtts import gTTS  # type: ignore

    buf = io.BytesIO()
    kwargs: Dict[str, Any] = {"text": snippet, "lang": lang_code, "slow": False}
    if tld:
        kwargs["tld"] = tld
    tts = gTTS(**kwargs)
    tts.write_to_fp(buf)
    buf.seek(0)
    return buf.read()


def synthesize_speech_detailed(
    text: str,
    lang_code: str = "en",
    timeout_sec: float = 20.0,
) -> Dict[str, Any]:
    """
    Convert AI response text into validated MP3 audio bytes using gTTS.
    Uses a concise spoken digest and a bounded timeout so slow network/DNS never stalls UI.
    Returns: {"audio_bytes": bytes, "valid": bool, "error": str}
    """
    snippet = _build_spoken_digest(text, max_chars=280)
    if not snippet:
        return {"audio_bytes": b"", "valid": False, "error": "Empty text cannot be synthesized."}

    try:
        import gtts  # noqa: F401
    except ImportError:
        return {"audio_bytes": b"", "valid": False, "error": "gTTS package is not installed."}

    mp3_bytes = b""
    last_err = ""
    attempts = [("com", min(float(timeout_sec), 12.0)), ("co.in", min(float(timeout_sec), 10.0))]

    for tld_try, try_timeout in attempts:
        executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
        try:
            fut = executor.submit(_run_gtts_bytes, snippet, lang_code, tld_try)
            mp3_bytes = fut.result(timeout=try_timeout)
            if mp3_bytes:
                last_err = ""
                break
        except concurrent.futures.TimeoutError:
            last_err = f"Voice audio generation timed out after {int(try_timeout)}s (slow network)."
        except Exception as exc:
            last_err = f"Speech synthesis failed: {exc}"
        finally:
            executor.shutdown(wait=False, cancel_futures=True)

    if not mp3_bytes:
        return {
            "audio_bytes": b"",
            "valid": False,
            "error": last_err or "Speech synthesis returned empty audio.",
        }

    is_mp3 = (
        len(mp3_bytes) > 128
        and (
            mp3_bytes.startswith(b"ID3")
            or (mp3_bytes[0] == 0xFF and (mp3_bytes[1] & 0xE0) == 0xE0)
        )
    )
    return {
        "audio_bytes": mp3_bytes,
        "valid": is_mp3,
        "error": "" if is_mp3 else "TTS output did not match standard MP3 format.",
    }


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
            "Listen carefully to this spoken audio question (which may be in Telugu, English, or mixed Telugu-English). "
            "Transcribe the exact speech accurately. If spoken in Telugu, write in Telugu script (తెలుగు). "
            "Return ONLY the transcribed words and nothing else. If there is only silence, return EMPTY."
        )
    else:
        prompt = (
            "Listen carefully to this spoken audio question in English. "
            "Transcribe the exact words spoken accurately. Return ONLY the transcript and nothing else. "
            "If there is only silence, return EMPTY."
        )

    b64_audio = base64.b64encode(audio_bytes).decode("utf-8")
    payload = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {"text": prompt},
                    {
                        "inlineData": {
                            "mimeType": real_mime,
                            "data": b64_audio,
                        }
                    },
                ],
            }
        ],
        "generationConfig": {"temperature": 0.1, "maxOutputTokens": 256},
    }

    last_error = "Gemini transcription did not succeed."
    models = list(GEMINI_AUDIO_MODELS)
    tried: List[str] = []
    discovered_checked = False
    clean_key = str(api_key or "").strip().strip('"').strip("'")

    idx = 0
    while idx < len(models):
        model = models[idx]
        idx += 1
        if model in tried:
            continue
        tried.append(model)
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        try:
            resp = requests.post(
                url,
                json=payload,
                headers={"X-goog-api-key": clean_key, "Content-Type": "application/json"},
                timeout=25,
            )
            if resp.status_code == 200:
                data = resp.json()
                candidates = data.get("candidates", [])
                if candidates:
                    parts = candidates[0].get("content", {}).get("parts", [])
                    transcript = "".join(p.get("text", "") for p in parts).strip()
                    if transcript and transcript.upper() != "EMPTY":
                        return transcript, ""
                last_error = f"Model {model} returned no audible speech."
            elif resp.status_code == 400:
                try:
                    err_msg = str(resp.json().get("error", {}).get("message", resp.text[:160]))
                except Exception:
                    err_msg = resp.text[:160]
                if "api_key" in err_msg.lower() or "api key" in err_msg.lower():
                    return "", redact_api_key(f"Gemini API key rejected (HTTP 400): {err_msg}", clean_key)
                last_error = redact_api_key(f"Gemini HTTP 400 ({model}): {err_msg}", clean_key)
            elif resp.status_code in (401, 403):
                return "", "Gemini API permission denied (HTTP 403)."
            elif resp.status_code == 404:
                last_error = f"Gemini model {model} unavailable (HTTP 404)."
                if not discovered_checked:
                    discovered_checked = True
                    for dm in discover_supported_gemini_models(clean_key):
                        if dm not in models:
                            models.append(dm)
            elif resp.status_code == 429:
                return "", "Gemini API rate limit / quota exceeded (HTTP 429)."
            else:
                last_error = f"Gemini {model} returned HTTP {resp.status_code}."
        except requests.exceptions.RequestException as exc:
            last_error = redact_api_key(f"Gemini network error: {exc}", clean_key)
        except Exception as exc:
            last_error = redact_api_key(f"Gemini error: {exc}", clean_key)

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
    recognizer.operation_timeout = 18
    try:
        with sr.AudioFile(io.BytesIO(pcm_wav_bytes)) as source:
            audio_data = recognizer.record(source)
        text = recognizer.recognize_google(audio_data, language=locale)
        return str(text).strip(), ""
    except sr.UnknownValueError:
        return "", "Speech was too quiet or unclear to recognize. Speak closer to the mic and try again."
    except sr.RequestError as exc:
        return "", f"Speech recognition service unavailable: {exc}"
    except Exception as exc:
        if "timed out" in str(exc).lower() or isinstance(exc, TimeoutError):
            return "", "Speech recognition request timed out due to slow network. Please try again."
        return "", f"Audio decoding error during speech recognition: {exc}"


def transcribe_audio(
    audio_bytes: bytes,
    mime_type: str = "audio/wav",
    api_key: str = "",
    language: str = "English",
    device_label: str = "",
) -> Dict[str, Any]:
    """
    Unified, resilient Speech-to-Text pipeline for English and Telugu:
      1. Inspects telemetry (format, sample rate, duration, file size, signal peak/RMS).
      2. Checks for silent/muted mic or virtual-driver dead audio immediately (never boosts dead audio).
      3. Preserves real voice PCM16 WAV cleanly (converting float32/stereo only if needed).
      4. Uses Gemini multimodal transcription when a valid API key is present.
      5. Automatically falls back to SpeechRecognition (en-IN / te-IN) if Gemini fails or is absent.
      6. Never fails silently: returns telemetry, engine name, and explicit actionable error messages.
    """
    meta = inspect_audio_bytes(audio_bytes, declared_mime=mime_type)
    if not meta["valid"]:
        return {
            "text": "",
            "engine": "none",
            "error": meta["error"] or "No valid audio recorded. Click Record, speak, and click Stop.",
            "gemini_error": "",
            "telemetry": meta,
        }

    real_mime = meta["mime_type"]
    pcm_wav_bytes: Optional[bytes] = None
    if real_mime == "audio/wav":
        if meta["is_silent"]:
            virt_hint = ""
            if is_virtual_mic_name(device_label):
                virt_hint = f" Active input was virtual driver '{device_label}' which sends empty silence — switch to your physical laptop microphone (e.g., Realtek Microphone Array)."
            else:
                virt_hint = " Check the Microphone Selector / Windows Sound Input to make sure your physical mic (not DeskIn/Virtual Audio) is selected and unmuted."
            return {
                "text": "",
                "engine": "none",
                "error": (
                    f"Recorded {meta['duration_sec']}s WAV ({meta['size_bytes']:,} bytes) is nearly silent "
                    f"(Peak: {meta['peak']}, RMS: {meta['rms']}).{virt_hint}"
                ),
                "gemini_error": "",
                "telemetry": meta,
            }
        pcm_wav_bytes, wav_err = normalize_wav_to_pcm16(audio_bytes, normalize_gain=False)
        if pcm_wav_bytes is None:
            return {
                "text": "",
                "engine": "none",
                "error": wav_err,
                "gemini_error": "",
                "telemetry": meta,
            }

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
                "telemetry": meta,
            }

    if pcm_wav_bytes is not None:
        sr_text, sr_err = _transcribe_with_speech_recognition(pcm_wav_bytes, language=language)
        if sr_text:
            return {
                "text": sr_text,
                "engine": "Google Web Speech (Fallback)",
                "error": "",
                "gemini_error": gemini_err,
                "telemetry": meta,
            }
        combined_err = f"{gemini_err} | Fallback: {sr_err}".strip(" |") if gemini_err else sr_err
        return {
            "text": "",
            "engine": "none",
            "error": combined_err,
            "gemini_error": gemini_err,
            "telemetry": meta,
        }

    return {
        "text": "",
        "engine": "none",
        "error": gemini_err or f"Unsupported audio format ({real_mime}) without Gemini key. Please record WAV or upload a WAV clip.",
        "gemini_error": gemini_err,
        "telemetry": meta,
    }


# ---------------------------------------------------------------------------
# Built-in Telugu Local AI Response Engine (Offline / No-Key Support)
# ---------------------------------------------------------------------------

def _detect_target_role_in_query(transcript: str) -> Optional[str]:
    """Extract an explicitly mentioned career title from the user's spoken/typed query."""
    q = transcript.strip().lower()
    known_roles = [
        "Machine Learning Engineer",
        "Data Scientist",
        "Data Analyst",
        "Software Engineer",
        "Software Developer",
        "Web Developer",
        "Mobile App Developer",
        "DevOps Engineer",
        "Cloud Architect",
        "Cybersecurity Analyst",
        "Business Analyst",
        "Product Manager",
        "AI Research Scientist",
    ]
    for role in known_roles:
        if role.lower() in q:
            return role
    return None


def _generate_english_local_response_with_role(
    transcript: str,
    student_id: Optional[int],
    conversation_history: List[Dict[str, str]],
    target_override: Optional[str] = None,
) -> str:
    """Use local career AI while honoring any role explicitly named in the voice question."""
    if not target_override:
        return generate_local_ai_response(transcript, student_id, conversation_history)

    d = get_student_details_for_ai(student_id)
    try:
        from ml.data_preprocessing import load_or_create_processed_data
        df, _ = load_or_create_processed_data()
        req_skills: List[str] = []
        if df is not None and not df.empty:
            m = df[df["career_title"].str.strip().str.lower() == target_override.lower()]
            if not m.empty:
                req_skills = [s.strip() for s in str(m.iloc[0]["skills_list"]).split(",") if s.strip()]
        if req_skills:
            s_set = {s.lower() for s in d["all_skills"]} | {k.lower() for k in d["assessment"].keys()}
            matched = [s for s in req_skills if s.lower() in s_set]
            missing = [s for s in req_skills if s.lower() not in s_set]
            if any(k in transcript.lower() for k in ["skill", "gap", "missing", "learn", "need", "roadmap", "prepare"]):
                return (
                    f"### 🎯 Required Skills & Guidance for **{target_override}**\n\n"
                    f"**Core skills employers expect:** {', '.join(req_skills[:8])}.\n\n"
                    f"- **Already in your profile:** {', '.join(matched) if matched else 'None registered yet — start with Python & SQL fundamentals.'}\n"
                    f"- **Priority skills to learn next:** {', '.join(missing[:5]) if missing else 'Advanced capstone projects!'}\n\n"
                    f"Build one end-to-end project using **{missing[0] if missing else req_skills[0]}** and practice interview questions in SkillMatch's Mock Interview module."
                )
    except Exception:
        pass
    return generate_local_ai_response(transcript, student_id, conversation_history)


def _generate_telugu_local_response(
    transcript: str,
    student_id: Optional[int],
    target_override: Optional[str] = None,
) -> str:
    """
    Generate natural Telugu career guidance using the student's real SQLite profile,
    TF-IDF recommendations, skill gaps, and progress when Gemini is unconfigured/unavailable.
    """
    q = transcript.strip().lower()
    d = get_student_details_for_ai(student_id)
    name = d["name"] if d["has_profile"] else "విద్యార్థి"
    target = target_override or d["target_career"]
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
            detected_role = _detect_target_role_in_query(transcript)
            if is_telugu:
                response_text = _generate_telugu_local_response(transcript, student_id, target_override=detected_role)
            else:
                response_text = _generate_english_local_response_with_role(transcript, student_id, conversation_history or [], target_override=detected_role)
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
