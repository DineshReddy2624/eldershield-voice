"""Local offline ASR (faster-whisper) and TTS (Meta MMS-TTS) inference engines.

Models are lazy-loaded once, reused across requests, run strictly on local CPU
with `local_files_only=True` at runtime (zero external API calls), and never retain
uploaded audio recordings on disk.
"""

import io
import os
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from app.core.exceptions import AppError

SUPPORTED_VOICE_LANGS = ("en", "hi", "te", "ta")
MMS_MODEL_REPOS: Dict[str, str] = {
    "en": "facebook/mms-tts-eng",
    "hi": "facebook/mms-tts-hin",
    "te": "facebook/mms-tts-tel",
    "ta": "facebook/mms-tts-tam",
}

ALLOWED_AUDIO_EXTENSIONS = {".wav", ".webm", ".ogg", ".mp3", ".m4a", ".flac"}
MAX_AUDIO_BYTES = 10 * 1024 * 1024  # 10 MB

_asr_lock = threading.Lock()
_asr_model: Any = None
_asr_provider_id: str = "faster_whisper_base"

ASR_INITIAL_PROMPTS: Dict[str, str] = {
    "en": "Hello, medicine, taken, later, safe, help.",
    "hi": "नमस्ते। मैंने दवा ले ली है। मैं ठीक हूँ।",
    "te": "నమస్కారం. నేను మందు వేసుకున్నాను. నేను బాగున్నాను.",
    "ta": "வணக்கம். நான் மருந்து எடுத்துவிட்டேன். நான் நலமாக இருக்கிறேன்.",
}

_tts_lock = threading.Lock()
_tts_models: Dict[str, Tuple[Any, Any]] = {}


BASE_MODELS_DIR = Path(__file__).resolve().parents[3] / "models"
ASR_LOCAL_SMALL_DIR = BASE_MODELS_DIR / "faster-whisper-small"
ASR_LOCAL_BASE_DIR = BASE_MODELS_DIR / "faster-whisper-base"


def _resolve_asr_model_source() -> Optional[str]:
    if (ASR_LOCAL_SMALL_DIR / "model.bin").is_file():
        return str(ASR_LOCAL_SMALL_DIR)
    if (ASR_LOCAL_BASE_DIR / "model.bin").is_file():
        return str(ASR_LOCAL_BASE_DIR)
    return None


def is_asr_model_cached(model_size: str = "small") -> bool:
    """Return True if local faster-whisper small or base model.bin exists on disk."""
    if _resolve_asr_model_source() is not None:
        return True
    try:
        from huggingface_hub import try_to_load_from_cache

        for size in (model_size, "base"):
            hit = try_to_load_from_cache(
                repo_id=f"Systran/faster-whisper-{size}",
                filename="model.bin",
            )
            if isinstance(hit, str) and os.path.exists(hit):
                return True
        return False
    except Exception:
        return False


def is_tts_model_cached(lang: str) -> bool:
    """Return True if the local MMS-TTS model for `lang` exists on disk."""
    local_dir = BASE_MODELS_DIR / f"mms-tts-{lang}"
    if (local_dir / "model.safetensors").is_file() and (local_dir / "config.json").is_file():
        return True
    repo_id = MMS_MODEL_REPOS.get(lang)
    if not repo_id:
        return False
    try:
        from huggingface_hub import try_to_load_from_cache

        hit = try_to_load_from_cache(repo_id=repo_id, filename="config.json")
        return isinstance(hit, str) and os.path.exists(hit)
    except Exception:
        return False


def _get_asr_model() -> Any:
    global _asr_model, _asr_provider_id
    if _asr_model is not None:
        return _asr_model
    with _asr_lock:
        if _asr_model is not None:
            return _asr_model
        if not is_asr_model_cached("small"):
            raise AppError(
                503,
                "ASR_MODEL_NOT_INSTALLED",
                "Local faster-whisper model is not downloaded. Run backend/scripts/download_speech_models.py first.",
            )
        from faster_whisper import WhisperModel

        cpu_threads = min(4, os.cpu_count() or 2)
        model_source = _resolve_asr_model_source() or "base"
        _asr_provider_id = (
            "faster_whisper_small"
            if "small" in model_source
            else "faster_whisper_base"
        )
        _asr_model = WhisperModel(
            model_source,
            device="cpu",
            compute_type="int8",
            cpu_threads=cpu_threads,
            local_files_only=True,
        )
        return _asr_model


def _get_tts_model(lang: str) -> Tuple[Any, Any]:
    if lang not in MMS_MODEL_REPOS:
        raise AppError(
            422,
            "UNSUPPORTED_LANGUAGE",
            f"Unsupported TTS language '{lang}'. Supported: en, te, hi, ta.",
        )
    if lang in _tts_models:
        return _tts_models[lang]
    with _tts_lock:
        if lang in _tts_models:
            return _tts_models[lang]
        if not is_tts_model_cached(lang):
            raise AppError(
                503,
                "TTS_VOICE_UNAVAILABLE",
                f"Local TTS voice model for '{lang}' is not downloaded. Run backend/scripts/download_speech_models.py.",
            )
        from transformers import AutoTokenizer, VitsModel

        local_dir = BASE_MODELS_DIR / f"mms-tts-{lang}"
        model_source = (
            str(local_dir)
            if (local_dir / "model.safetensors").is_file()
            else MMS_MODEL_REPOS[lang]
        )
        tokenizer = AutoTokenizer.from_pretrained(model_source, local_files_only=True)
        model = VitsModel.from_pretrained(model_source, local_files_only=True)
        model.eval()
        _tts_models[lang] = (tokenizer, model)
        return tokenizer, model


def transcribe_local(
    audio_bytes: bytes,
    filename: str,
    language: Optional[str] = None,
) -> Dict[str, Any]:
    """Transcribe uploaded audio bytes using local faster-whisper (never retains audio)."""
    if not audio_bytes:
        raise AppError(422, "EMPTY_AUDIO", "Uploaded audio file is empty.")
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise AppError(413, "AUDIO_TOO_LARGE", "Audio file exceeds 10 MB limit.")

    ext = Path(filename or "audio.wav").suffix.lower() or ".wav"
    if ext not in ALLOWED_AUDIO_EXTENSIONS:
        raise AppError(
            422,
            "UNSUPPORTED_AUDIO_FORMAT",
            f"Unsupported audio format '{ext}'. Allowed: {', '.join(sorted(ALLOWED_AUDIO_EXTENSIONS))}.",
        )

    lang_code: Optional[str] = None
    if language:
        cleaned = language.strip().lower().split("-")[0]
        if cleaned not in SUPPORTED_VOICE_LANGS:
            raise AppError(
                422,
                "UNSUPPORTED_LANGUAGE",
                f"Unsupported ASR language '{language}'. Supported: en, te, hi, ta.",
            )
        lang_code = cleaned

    model = _get_asr_model()
    start = time.perf_counter()

    tmp_path: Optional[str] = None
    try:
        with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
            tmp.write(audio_bytes)
            tmp_path = tmp.name

        segments, info = model.transcribe(
            tmp_path,
            language=lang_code,
            initial_prompt=ASR_INITIAL_PROMPTS.get(lang_code or "en"),
            beam_size=1,
            vad_filter=True,
        )
        text = " ".join(seg.text.strip() for seg in segments if seg.text.strip()).strip()
        elapsed_ms = int((time.perf_counter() - start) * 1000)
        return {
            "text": text,
            "detected_language": getattr(info, "language", lang_code or "en"),
            "language_probability": round(float(getattr(info, "language_probability", 0.0)), 3),
            "processing_time_ms": elapsed_ms,
            "provider": _asr_provider_id,
        }
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def synthesize_local(text: str, language: str) -> Dict[str, Any]:
    """Synthesize speech WAV bytes in `language` using local Meta MMS-TTS (no English fallback)."""
    cleaned_text = text.strip()
    if not cleaned_text:
        raise AppError(422, "EMPTY_TEXT", "Text to synthesize cannot be blank.")
    if len(cleaned_text) > 1000:
        raise AppError(422, "TEXT_TOO_LONG", "Text exceeds 1000 characters.")

    lang_code = language.strip().lower().split("-")[0]
    tokenizer, model = _get_tts_model(lang_code)

    import numpy as np
    import scipy.io.wavfile
    import torch

    start = time.perf_counter()
    inputs = tokenizer(cleaned_text, return_tensors="pt")
    with torch.no_grad():
        waveform = model(**inputs).waveform.squeeze().cpu().numpy()

    peak = float(np.max(np.abs(waveform))) if waveform.size > 0 else 0.0
    if peak > 0:
        waveform = waveform / max(peak, 1e-6) * 0.92
    pcm16 = (waveform * 32767.0).astype(np.int16)

    buf = io.BytesIO()
    scipy.io.wavfile.write(buf, rate=int(model.config.sampling_rate), data=pcm16)
    elapsed_ms = int((time.perf_counter() - start) * 1000)

    return {
        "audio_bytes": buf.getvalue(),
        "sampling_rate": int(model.config.sampling_rate),
        "language": lang_code,
        "processing_time_ms": elapsed_ms,
        "provider": f"mms_tts_{lang_code}",
    }
