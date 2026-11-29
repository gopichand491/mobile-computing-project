"""
assets/mic_component/__init__.py – Bi-directional Streamlit Hardware Microphone Selector,
Live VU Recorder (16 kHz PCM16 WAV), and Integrated Web Speech API Dictation Component.
"""

import os
from typing import Any, Dict, List, Optional
import streamlit.components.v1 as components

_COMPONENT_DIR = os.path.dirname(os.path.abspath(__file__))
_mic_component_func = components.declare_component("skillmatch_mic", path=_COMPONENT_DIR)


def render_smart_mic_recorder(
    language: str = "English",
    speech_locale: str = "en-IN",
    win_default_mic: str = "",
    win_physical_mics: Optional[List[str]] = None,
    key: str = "sm_hw_mic_component",
) -> Optional[Dict[str, Any]]:
    """
    Render the futuristic browser microphone selector, real-time amplitude VU meter,
    hardware WAV recorder, and integrated Web Speech dictation widget.
    Returns payload dict when a recording stops or dictation produces results, else None.
    """
    return _mic_component_func(
        language=language,
        speech_locale=speech_locale,
        win_default_mic=win_default_mic or "",
        win_physical_mics=win_physical_mics or [],
        default=None,
        key=key,
    )
