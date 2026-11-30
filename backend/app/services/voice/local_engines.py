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

_te_asr_lock = threading.Lock()
_te_asr_model: Any = None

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
ASR_LOCAL_TELUGU_DIR = BASE_MODELS_DIR / "whisper-telugu-tiny"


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


def is_telugu_asr_cached() -> bool:
    """Return True if dedicated local Telugu Whisper model is cached."""
    return (ASR_LOCAL_TELUGU_DIR / "pytorch_model.bin").is_file()


def _get_telugu_asr_model() -> Tuple[Any, Any]:
    global _te_asr_model
    if _te_asr_model is not None:
        return _te_asr_model
    with _te_asr_lock:
        if _te_asr_model is not None:
            return _te_asr_model
        from transformers import WhisperForConditionalGeneration, WhisperProcessor

        processor = WhisperProcessor.from_pretrained(
            str(ASR_LOCAL_TELUGU_DIR), local_files_only=True
        )
        model = WhisperForConditionalGeneration.from_pretrained(
            str(ASR_LOCAL_TELUGU_DIR), local_files_only=True
        )
        model.eval()
        _te_asr_model = (processor, model)
        return _te_asr_model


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

    model = _get_asr_model() if not (lang_code == "te" and is_telugu_asr_cached()) else None
    start = time.perf_counter()

    tmp_path: Optional[str] = None
    try:
        with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
            tmp.write(audio_bytes)
            tmp_path = tmp.name

        if lang_code == "te" and is_telugu_asr_cached():
            import av
            import numpy as np
            import torch

            container = av.open(tmp_path)
            resampler = av.audio.resampler.AudioResampler(
                format="flt", layout="mono", rate=16000
            )
            chunks = []
            for frame in container.decode(audio=0):
                for out_frame in resampler.resample(frame):
                    chunks.append(out_frame.to_ndarray().reshape(-1))
            container.close()
            audio_np = np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)

            processor, te_model = _get_telugu_asr_model()
            input_features = processor(
                audio_np, sampling_rate=16000, return_tensors="pt"
            ).input_features
            forced_ids = processor.get_decoder_prompt_ids(
                language="te", task="transcribe"
            )
            with torch.no_grad():
                predicted_ids = te_model.generate(
                    input_features,
                    forced_decoder_ids=forced_ids,
                    suppress_tokens=None,
                    max_new_tokens=96,
                )
            text = processor.batch_decode(predicted_ids, skip_special_tokens=True)[0].strip()
            elapsed_ms = int((time.perf_counter() - start) * 1000)
            return {
                "text": text,
                "detected_language": "te",
                "language_probability": 1.0,
                "processing_time_ms": elapsed_ms,
                "provider": "whisper_telugu_tiny",
            }

        segments, info = model.transcribe(
            tmp_path,
            language=lang_code,
            initial_prompt=ASR_INITIAL_PROMPTS.get(lang_code or "en"),
            beam_size=1,
            vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 1200, "speech_pad_ms": 400},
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
    if lang_code not in {"te", "hi", "ta", "en"}:
        raise AppError(422, "UNSUPPORTED_LANGUAGE", f"Unsupported TTS language '{language}'.")
    try:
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
            "media_type": "audio/wav",
            "sampling_rate": int(model.config.sampling_rate),
            "language": lang_code,
            "processing_time_ms": elapsed_ms,
            "provider": f"mms_tts_{lang_code}",
        }
    except (ImportError, AppError):
        try:
            from gtts import gTTS
        except ImportError as exc:
            raise AppError(
                503,
                "LOCAL_TTS_UNAVAILABLE",
                "Neither local MMS-TTS nor gTTS is available on this server.",
            ) from exc

        start = time.perf_counter()
        buf = io.BytesIO()
        gTTS(text=cleaned_text, lang=lang_code).write_to_fp(buf)
        elapsed_ms = int((time.perf_counter() - start) * 1000)
        return {
            "audio_bytes": buf.getvalue(),
            "media_type": "audio/mpeg",
            "sampling_rate": 24000,
            "language": lang_code,
            "processing_time_ms": elapsed_ms,
            "provider": f"gtts_{lang_code}",
        }


def get_voice_memory_status() -> Dict[str, Any]:
    """Report loaded local ASR/TTS models and current process memory usage."""
    import gc
    import psutil

    proc = psutil.Process(os.getpid())
    vm = psutil.virtual_memory()
    return {
        "asr_loaded": _asr_model is not None,
        "asr_provider": _asr_provider_id if _asr_model is not None else None,
        "tts_loaded_languages": sorted(_tts_models.keys()),
        "process_rss_mb": round(proc.memory_info().rss / (1024 * 1024), 1),
        "system_available_ram_mb": round(vm.available / (1024 * 1024), 1),
        "gc_objects": len(gc.get_objects()),
    }


def unload_voice_models() -> Dict[str, Any]:
    """Unload cached local ASR and TTS models to free RAM on demand."""
    global _asr_model, _te_asr_model
    import gc

    with _asr_lock:
        _asr_model = None
    with _te_asr_lock:
        _te_asr_model = None
    with _tts_lock:
        _tts_models.clear()
    gc.collect()
    return get_voice_memory_status()
