"""Modular local/open-source ASR and TTS provider interfaces and honest capability registry."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, asdict
import importlib.util
import shutil
from typing import Dict, List, Optional


class SpeechRecognitionProvider(ABC):
    """Abstract ASR provider so local/browser engines can be swapped cleanly."""

    provider_id: str

    @abstractmethod
    def is_available(self) -> bool:
        """Return True only if the engine binary/package is actually installed."""

    @abstractmethod
    def supported_languages(self) -> List[str]:
        """Return supported language codes (en, te, hi, ta)."""


class SpeechSynthesisProvider(ABC):
    """Abstract TTS provider so local/browser engines can be swapped cleanly."""

    provider_id: str

    @abstractmethod
    def is_available(self) -> bool:
        """Return True only if the engine binary/package is actually installed."""

    @abstractmethod
    def supported_languages(self) -> List[str]:
        """Return supported language codes (en, te, hi, ta)."""


@dataclass(frozen=True)
class ModelEvaluation:
    """Honest evaluation metadata for local open-source speech engines."""

    id: str
    kind: str  # "asr" | "tts"
    name: str
    license: str
    model_size: str
    cpu_ram_requirement: str
    offline_capable: bool
    installed_locally: bool
    supported_languages: List[str]
    language_notes: Dict[str, str]
    install_hint: str


class FasterWhisperProvider(SpeechRecognitionProvider):
    """Local CTranslate2 Whisper ASR provider (optional local install)."""

    provider_id = "faster_whisper"

    def is_available(self) -> bool:
        return importlib.util.find_spec("faster_whisper") is not None

    def supported_languages(self) -> List[str]:
        return ["en", "hi", "te", "ta"]


class WhisperCppProvider(SpeechRecognitionProvider):
    """Local whisper.cpp CLI ASR provider (optional local binary)."""

    provider_id = "whisper_cpp"

    def is_available(self) -> bool:
        return shutil.which("whisper-cli") is not None or shutil.which("whisper-cpp") is not None

    def supported_languages(self) -> List[str]:
        return ["en", "hi", "te", "ta"]


class VoskProvider(SpeechRecognitionProvider):
    """Lightweight offline Vosk ASR provider (optional local install)."""

    provider_id = "vosk"

    def is_available(self) -> bool:
        return importlib.util.find_spec("vosk") is not None

    def supported_languages(self) -> List[str]:
        return ["en", "hi", "te"]


class PiperTtsProvider(SpeechSynthesisProvider):
    """Fast local Piper ONNX TTS provider (optional local install)."""

    provider_id = "piper_tts"

    def is_available(self) -> bool:
        return importlib.util.find_spec("piper") is not None or shutil.which("piper") is not None

    def supported_languages(self) -> List[str]:
        return ["en", "hi"]


def get_provider_capabilities() -> Dict[str, object]:
    """Return truthful runtime availability and evaluation metadata for ASR/TTS providers."""
    fw = FasterWhisperProvider()
    wcpp = WhisperCppProvider()
    vosk = VoskProvider()
    piper = PiperTtsProvider()

    evaluations: List[ModelEvaluation] = [
        ModelEvaluation(
            id=fw.provider_id,
            kind="asr",
            name="faster-whisper / Whisper.cpp (small/medium)",
            license="MIT",
            model_size="~500 MB (small) to ~1.5 GB (medium)",
            cpu_ram_requirement="2-4 GB RAM; 4+ CPU cores recommended",
            offline_capable=True,
            installed_locally=fw.is_available() or wcpp.is_available(),
            supported_languages=["en", "hi", "te", "ta"],
            language_notes={
                "en": "High accuracy for en-IN.",
                "hi": "Good accuracy with small/medium models.",
                "te": "Moderate accuracy; medium model recommended over tiny/base.",
                "ta": "Moderate accuracy; medium model recommended over tiny/base.",
            },
            install_hint="pip install faster-whisper (downloads model on first local setup; no API key).",
        ),
        ModelEvaluation(
            id=vosk.provider_id,
            kind="asr",
            name="Vosk Offline ASR",
            license="Apache-2.0",
            model_size="~40-100 MB per language",
            cpu_ram_requirement="< 512 MB RAM; runs on low-power CPUs",
            offline_capable=True,
            installed_locally=vosk.is_available(),
            supported_languages=["en", "hi", "te"],
            language_notes={
                "en": "Good for short command phrases (vosk-model-small-en-in).",
                "hi": "Good for short commands (vosk-model-small-hi).",
                "te": "Basic command support (vosk-model-small-te).",
                "ta": "No official lightweight Tamil model in standard Vosk registry.",
            },
            install_hint="pip install vosk and download local language model folder.",
        ),
        ModelEvaluation(
            id="browser_web_speech_asr",
            kind="asr",
            name="Browser Web Speech Recognition",
            license="Browser Built-in",
            model_size="0 MB server footprint",
            cpu_ram_requirement="Browser/OS managed",
            offline_capable=False,
            installed_locally=True,
            supported_languages=["en", "te", "hi", "ta"],
            language_notes={
                "en": "Supported in Chrome/Edge/Android WebView (en-IN).",
                "te": "Supported in Chrome/Android (te-IN) when network speech service is reachable.",
                "hi": "Supported in Chrome/Android (hi-IN).",
                "ta": "Supported in Chrome/Android (ta-IN).",
            },
            install_hint="Active automatically in supported browsers with microphone permission.",
        ),
        ModelEvaluation(
            id=piper.provider_id,
            kind="tts",
            name="Piper ONNX TTS",
            license="MIT",
            model_size="~20-65 MB per voice",
            cpu_ram_requirement="< 256 MB RAM; real-time on CPU",
            offline_capable=True,
            installed_locally=piper.is_available(),
            supported_languages=["en", "hi"],
            language_notes={
                "en": "Natural offline English voices available.",
                "hi": "Hindi voices available (e.g., hi_IN-rohan-medium).",
                "te": "No official Piper Telugu ONNX voice; use OS/Android TTS or Indic MMS-TTS.",
                "ta": "No official Piper Tamil ONNX voice; use OS/Android TTS or Indic MMS-TTS.",
            },
            install_hint="pip install piper-tts and place .onnx voice files locally.",
        ),
        ModelEvaluation(
            id="browser_web_speech_tts",
            kind="tts",
            name="Browser SpeechSynthesis (OS Voices)",
            license="Browser/OS Built-in",
            model_size="0 MB server footprint",
            cpu_ram_requirement="OS managed",
            offline_capable=True,
            installed_locally=True,
            supported_languages=["en", "te", "hi", "ta"],
            language_notes={
                "en": "Available on Windows/Android/macOS.",
                "te": "Requires Telugu OS voice pack; checked explicitly via speechSynthesis.getVoices().",
                "hi": "Requires Hindi OS voice pack; checked explicitly via speechSynthesis.getVoices().",
                "ta": "Requires Tamil OS voice pack; checked explicitly via speechSynthesis.getVoices().",
            },
            install_hint="Checked at runtime; never silently falls back to English if voice is missing.",
        ),
    ]

    return {
        "api_keys_required": False,
        "default_asr": "faster_whisper" if fw.is_available() else "browser_web_speech_asr",
        "default_tts": "piper_tts" if piper.is_available() else "browser_web_speech_tts",
        "providers": [asdict(item) for item in evaluations],
    }
