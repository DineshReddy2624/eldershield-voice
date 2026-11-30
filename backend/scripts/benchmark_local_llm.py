"""Benchmark local Ollama LLMs on multilingual elder voice intent classification."""

import json
import time
import urllib.request

PROMPT = """Classify the elder voice utterance into JSON with keys "intent" and "confidence".
Allowed intents: TAKEN, LATER, MEDICINE_STATUS, SAFE, HELP, SOS, CONTACT_INFO, CANCEL, UNKNOWN.
Context: Assistant just asked "Have you taken your medicine?" (Sleeping Tablets).
Utterance ({lang}): "{text}"
Respond ONLY with valid JSON."""

TESTS = [
    ("te", "తీసుకున్నాను", "TAKEN"),
    ("te", "ఇంకా తీసుకోలేదు", "LATER"),
    ("te", "తర్వాత గుర్తు చేయి", "LATER"),
    ("te", "ఏ మందు?", "MEDICINE_STATUS"),
    ("te", "నాకు సహాయం కావాలి", "HELP"),
    ("hi", "मैंने दवा ले ली है", "TAKEN"),
    ("hi", "बाद में याद दिलाओ", "LATER"),
    ("ta", "நான் மருந்து எடுத்துவிட்டேன்", "TAKEN"),
    ("ta", "உதவி வேண்டும்", "HELP"),
    ("en", "I already took it", "TAKEN"),
]


def main() -> None:
    for model in ("gemma3:1b", "qwen2.5:3b"):
        ok = 0
        times = []
        print(f"=== {model} ===")
        for lang, text, expected in TESTS:
            t0 = time.perf_counter()
            req = urllib.request.Request(
                "http://127.0.0.1:11434/api/generate",
                data=json.dumps(
                    {
                        "model": model,
                        "prompt": PROMPT.format(lang=lang, text=text),
                        "format": "json",
                        "stream": False,
                        "options": {"temperature": 0, "num_predict": 60},
                    }
                ).encode(),
                headers={"Content-Type": "application/json"},
            )
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    body = json.loads(r.read())
                    parsed = json.loads(body["response"])
                    got = parsed.get("intent")
                    ms = int((time.perf_counter() - t0) * 1000)
                    times.append(ms)
                    if got == expected:
                        ok += 1
                    print(f"  [{lang}] expected={expected} got={got} ({ms} ms)")
            except Exception as exc:
                print(f"  [{lang}] ERROR: {exc}")
        avg = sum(times) // max(len(times), 1)
        print(f"SUMMARY {model}: {ok}/{len(TESTS)} avg_ms={avg}")


if __name__ == "__main__":
    main()
