"""Offline benchmark for local faster-whisper (ASR) and Meta MMS-TTS (TTS) across en, hi, te, ta."""

import os

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import json
from pathlib import Path
import time
import wave

import psutil

from app.services.voice.local_engines import synthesize_local, transcribe_local
from app.services.voice.providers import get_provider_capabilities

SAMPLES = {
    "en": "Hello. It is time for your medicine. Have you taken your medicine?",
    "hi": "नमस्ते। आपकी दवा लेने का समय हो गया है। क्या आपने दवा ले ली है?",
    "te": "నమస్కారం. మీ మందు వేసుకునే సమయం అయింది. మీరు మందు వేసుకున్నారా?",
    "ta": "வணக்கம். உங்கள் மருந்தை எடுத்துக்கொள்ளும் நேரம் வந்துவிட்டது. நீங்கள் மருந்தை எடுத்துக்கொண்டீர்களா?",
}


def _wer(ref: str, hyp: str) -> float:
    r_words = ref.lower().strip().split()
    h_words = hyp.lower().strip().split()
    if not r_words:
        return 0.0
    dp = [[0] * (len(h_words) + 1) for _ in range(len(r_words) + 1)]
    for i in range(len(r_words) + 1):
        dp[i][0] = i
    for j in range(len(h_words) + 1):
        dp[0][j] = j
    for i in range(1, len(r_words) + 1):
        for j in range(1, len(h_words) + 1):
            cost = 0 if r_words[i - 1] == h_words[j - 1] else 1
            dp[i][j] = min(dp[i - 1][j] + 1, dp[i][j - 1] + 1, dp[i - 1][j - 1] + cost)
    return round(dp[-1][-1] / len(r_words), 3)


def main() -> None:
    proc = psutil.Process(os.getpid())
    out_dir = Path("scripts/samples")
    out_dir.mkdir(parents=True, exist_ok=True)

    caps = get_provider_capabilities()
    results = {"offline_env": True, "providers_summary": {"default_asr": caps["default_asr"], "default_tts": caps["default_tts"]}, "tts": [], "asr": []}

    generated_files = {}
    for lang, text in SAMPLES.items():
        proc.cpu_percent(interval=None)
        t0 = time.perf_counter()
        tts = synthesize_local(text=text, language=lang)
        total_ms = int((time.perf_counter() - t0) * 1000)
        cpu = proc.cpu_percent(interval=None)
        rss_mb = round(proc.memory_info().rss / (1024 * 1024), 1)

        wav_path = out_dir / f"sample_{lang}.wav"
        wav_path.write_bytes(tts["audio_bytes"])
        generated_files[lang] = wav_path

        with wave.open(str(wav_path), "rb") as wf:
            duration_s = round(wf.getnframes() / wf.getframerate(), 2)

        results["tts"].append({
            "language": lang,
            "provider": tts["provider"],
            "inference_ms": tts["processing_time_ms"],
            "total_ms": total_ms,
            "audio_duration_s": duration_s,
            "wav_bytes": len(tts["audio_bytes"]),
            "cpu_percent": cpu,
            "rss_mb": rss_mb,
            "sample_path": str(wav_path),
        })

    for lang, wav_path in generated_files.items():
        proc.cpu_percent(interval=None)
        t0 = time.perf_counter()
        asr = transcribe_local(
            audio_bytes=wav_path.read_bytes(),
            filename=wav_path.name,
            language=lang,
        )
        total_ms = int((time.perf_counter() - t0) * 1000)
        cpu = proc.cpu_percent(interval=None)
        rss_mb = round(proc.memory_info().rss / (1024 * 1024), 1)

        results["asr"].append({
            "language": lang,
            "provider": asr["provider"],
            "reference": SAMPLES[lang],
            "recognized": asr["text"],
            "detected_language": asr["detected_language"],
            "language_probability": asr["language_probability"],
            "wer": _wer(SAMPLES[lang], asr["text"]),
            "inference_ms": asr["processing_time_ms"],
            "total_ms": total_ms,
            "cpu_percent": cpu,
            "rss_mb": rss_mb,
        })

    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
