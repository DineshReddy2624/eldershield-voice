"""One-time setup script to download local open-source ASR and TTS models for offline use.

Models:
- ASR: Systran/faster-whisper-small (MIT License, ~460 MB)
- TTS: facebook/mms-tts-eng, facebook/mms-tts-hin, facebook/mms-tts-tel, facebook/mms-tts-tam
       (Meta MMS-TTS VITS models, CC-BY-NC-4.0 License, ~145 MB each)
"""

from faster_whisper import WhisperModel
from transformers import AutoTokenizer, VitsModel

MMS_MODELS = {
    "en": "facebook/mms-tts-eng",
    "hi": "facebook/mms-tts-hin",
    "te": "facebook/mms-tts-tel",
    "ta": "facebook/mms-tts-tam",
}


def main() -> None:
    print("Downloading faster-whisper small (int8 CPU)...")
    WhisperModel("small", device="cpu", compute_type="int8")
    print("faster-whisper small cached.")

    for lang, repo_id in MMS_MODELS.items():
        print(f"Downloading MMS-TTS for {lang}: {repo_id}...")
        AutoTokenizer.from_pretrained(repo_id)
        VitsModel.from_pretrained(repo_id)
        print(f"Cached {repo_id}.")

    print("All local ASR and TTS models downloaded and cached.")


if __name__ == "__main__":
    main()
