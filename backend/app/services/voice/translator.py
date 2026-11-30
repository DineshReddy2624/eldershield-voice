"""Local multilingual translation service for Adult Dashboard notifications."""

from dataclasses import dataclass
import json
import urllib.request
from typing import Dict, Optional

from app.services.voice.intelligence import (
    DEFAULT_OLLAMA_URL,
    PRIMARY_LLM_MODEL,
    select_local_llm_model,
)
from app.services.voice.language_processor import resolve_language_code

_OLLAMA_URL = f"{DEFAULT_OLLAMA_URL}/api/generate"
_OLLAMA_MODEL = PRIMARY_LLM_MODEL

_LANG_NAMES = {
    "en": "English",
    "te": "Telugu",
    "hi": "Hindi",
    "ta": "Tamil",
}

EVENT_TEMPLATES: Dict[str, Dict[str, str]] = {
    "en": {
        "MEDICINE_TAKEN": "Your elder has confirmed taking {medicine}.",
        "MEDICINE_NOT_TAKEN": "Medicine not taken yet ({medicine}). The next reminder has been scheduled for {minutes} minutes later.",
        "MEDICINE_LATER": "Your elder asked to be reminded later for {medicine}. Next reminder scheduled in {minutes} minutes.",
        "MEDICINE_REMINDER_TRIGGERED": "Medicine reminder triggered for {medicine}.",
        "MEDICINE_FOLLOWUP_SCHEDULED": "Follow-up reminder scheduled for {medicine} in {minutes} minutes.",
        "MEDICINE_FOLLOWUP_TRIGGERED": "10-minute follow-up reminder delivered for {medicine}.",
        "MEDICINE_DELIVERY_FAILED": "Medicine reminder delivery failed for {medicine} (Elder device disconnected).",
        "MEDICINE_REMINDER_MISSED": "Medicine reminder for {medicine} went unanswered.",
        "SOS_TRIGGERED": "Emergency SOS alert triggered by your elder.",
        "SOS_CANCELLED": "Emergency SOS alert was cancelled by your elder.",
        "CHECKIN_CONFIRMED": "Your elder confirmed they are safe today.",
        "CHECKIN_UNCONFIRMED": "Daily safety check-in has not been confirmed yet.",
        "ELDER_HELP_REQUESTED": "Your elder requested assistance.",
    },
    "te": {
        "MEDICINE_TAKEN": "మీ పెద్దవారు {medicine} మందు తీసుకున్నట్లు నిర్ధారించారు.",
        "MEDICINE_NOT_TAKEN": "{medicine} మందు ఇంకా తీసుకోలేదు. మరో {minutes} నిమిషాల్లో తదుపరి రిమైండర్ షెడ్యూల్ చేయబడింది.",
        "MEDICINE_LATER": "మీ పెద్దవారు {medicine} మందును తర్వాత గుర్తు చేయమని కోరారు. {minutes} నిమిషాల్లో మళ్లీ రిమైండర్ వస్తుంది.",
        "MEDICINE_REMINDER_TRIGGERED": "{medicine} మందు రిమైండర్ పంపబడింది.",
        "MEDICINE_FOLLOWUP_SCHEDULED": "{medicine} కోసం {minutes} నిమిషాల్లో ఫాలో-అప్ రిమైండర్ షెడ్యూల్ చేయబడింది.",
        "MEDICINE_FOLLOWUP_TRIGGERED": "{medicine} కోసం 10 నిమిషాల ఫాలో-అప్ రిమైండర్ పంపబడింది.",
        "MEDICINE_DELIVERY_FAILED": "{medicine} మందు రిమైండర్ డెలివరీ విఫలమైంది (పెద్దవారి పరికరం కనెక్ట్ కాలేదు).",
        "MEDICINE_REMINDER_MISSED": "{medicine} మందు రిమైండర్‌కు స్పందన రాలేదు.",
        "SOS_TRIGGERED": "మీ పెద్దవారు అత్యవసర SOS హెచ్చరికను పంపారు.",
        "SOS_CANCELLED": "అత్యవసర SOS హెచ్చరిక రద్దు చేయబడింది.",
        "CHECKIN_CONFIRMED": "మీ పెద్దవారు ఈరోజు క్షేమంగా ఉన్నట్లు నిర్ధారించారు.",
        "CHECKIN_UNCONFIRMED": "రోజువారీ క్షేమ తనిఖీ ఇంకా నిర్ధారించబడలేదు.",
        "ELDER_HELP_REQUESTED": "మీ పెద్దవారు సహాయం కోరారు.",
    },
    "hi": {
        "MEDICINE_TAKEN": "आपके बुजुर्ग ने {medicine} दवा लेने की पुष्टि की है।",
        "MEDICINE_NOT_TAKEN": "{medicine} दवा अभी नहीं ली गई है। अगला रिमाइंडर {minutes} मिनट बाद के लिए शेड्यूल किया गया है।",
        "MEDICINE_LATER": "आपके बुजुर्ग ने {medicine} के लिए बाद में याद दिलाने को कहा है। अगला रिमाइंडर {minutes} मिनट में होगा।",
        "MEDICINE_REMINDER_TRIGGERED": "{medicine} दवा का रिमाइंडर भेजा गया है।",
        "MEDICINE_FOLLOWUP_SCHEDULED": "{medicine} के लिए {minutes} मिनट में फॉलो-अप रिमाइंडर शेड्यूल किया गया है।",
        "MEDICINE_FOLLOWUP_TRIGGERED": "{medicine} के लिए 10 मिनट का फॉलो-अप रिमाइंडर भेजा गया है।",
        "MEDICINE_DELIVERY_FAILED": "{medicine} दवा का रिमाइंडर डिलीवर नहीं हो सका (बुजुर्ग का डिवाइस कनेक्ट नहीं है)।",
        "MEDICINE_REMINDER_MISSED": "{medicine} दवा के रिमाइंडर का कोई जवाब नहीं मिला।",
        "SOS_TRIGGERED": "आपके बुजुर्ग ने आपातकालीन SOS अलर्ट भेजा है।",
        "SOS_CANCELLED": "आपातकालीन SOS अलर्ट रद्द कर दिया गया है।",
        "CHECKIN_CONFIRMED": "आपके बुजुर्ग ने पुष्टि की है कि वे आज सुरक्षित हैं।",
        "CHECKIN_UNCONFIRMED": "दैनिक सुरक्षा जांच की अभी पुष्टि नहीं हुई है।",
        "ELDER_HELP_REQUESTED": "आपके बुजुर्ग ने सहायता का अनुरोध किया है।",
    },
    "ta": {
        "MEDICINE_TAKEN": "உங்கள் பெரியவர் {medicine} மருந்தை எடுத்துக்கொண்டதாக உறுதிப்படுத்தியுள்ளார்.",
        "MEDICINE_NOT_TAKEN": "{medicine} மருந்து இன்னும் எடுக்கப்படவில்லை. அடுத்த நினைவூட்டல் {minutes} நிமிடங்களுக்குப் பிறகு திட்டமிடப்பட்டுள்ளது.",
        "MEDICINE_LATER": "உங்கள் பெரியவர் {medicine} மருந்தை பிறகு நினைவூட்டக் கோரியுள்ளார். {minutes} நிமிடங்களில் மீண்டும் நினைவூட்டப்படும்.",
        "MEDICINE_REMINDER_TRIGGERED": "{medicine} மருந்து நினைவூட்டல் அனுப்பப்பட்டது.",
        "MEDICINE_FOLLOWUP_SCHEDULED": "{medicine} மருந்துக்கான தொடர் நினைவூட்டல் {minutes} நிமிடங்களில் திட்டமிடப்பட்டுள்ளது.",
        "MEDICINE_FOLLOWUP_TRIGGERED": "{medicine} மருந்துக்கான 10 நிமிட தொடர் நினைவூட்டல் அனுப்பப்பட்டது.",
        "MEDICINE_DELIVERY_FAILED": "{medicine} மருந்து நினைவூட்டல் அனுப்பத் தவறியது (பெரியவரின் சாதனம் இணைக்கப்படவில்லை).",
        "MEDICINE_REMINDER_MISSED": "{medicine} மருந்து நினைவூட்டலுக்கு பதில் இல்லை.",
        "SOS_TRIGGERED": "உங்கள் பெரியவர் அவசர SOS எச்சரிக்கையை அனுப்பியுள்ளார்.",
        "SOS_CANCELLED": "அவசர SOS எச்சரிக்கை ரத்து செய்யப்பட்டது.",
        "CHECKIN_CONFIRMED": "உங்கள் பெரியவர் இன்று நலமாக இருப்பதாக உறுதிப்படுத்தியுள்ளார்.",
        "CHECKIN_UNCONFIRMED": "தினசரி நல விசாரிப்பு இன்னும் உறுதிப்படுத்தப்படவில்லை.",
        "ELDER_HELP_REQUESTED": "உங்கள் பெரியவர் உதவி கோரியுள்ளார்.",
    },
}


@dataclass(frozen=True)
class TranslationResult:
    translated_text: str
    translation_available: bool
    method: str  # "template" | "local_llm" | "same_language" | "unavailable"


def translate_freeform_with_local_llm(
    text: str, source_lang: str, target_lang: str, timeout_sec: float = 4.0
) -> Optional[str]:
    """Translate free-form elder speech using local Ollama without any external paid API."""
    if not text or not text.strip():
        return None
    src_name = _LANG_NAMES.get(source_lang, "English")
    tgt_name = _LANG_NAMES.get(target_lang, "English")
    prompt = (
        f"Translate the following short elderly care message from {src_name} to {tgt_name}. "
        f"Return ONLY the translated sentence, nothing else.\n\nMessage: {text.strip()}"
    )
    body = json.dumps(
        {
            "model": _OLLAMA_MODEL,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": 0.1, "num_predict": 120},
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        _OLLAMA_URL,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            out = (data.get("response") or "").strip()
            return out if out else None
    except Exception:
        return None


def translate_elder_response(
    *,
    event_type: str,
    elder_language: str,
    adult_language: str,
    original_transcript: Optional[str] = None,
    medicine_name: Optional[str] = None,
    next_reminder_minutes: int = 10,
    use_llm_for_freeform: bool = True,
) -> TranslationResult:
    """Translate an elder event/transcript into the Adult's preferred language safely."""
    src_lang = resolve_language_code(elder_language)
    tgt_lang = resolve_language_code(adult_language)
    med_label = (medicine_name or "medicine").strip()

    lang_templates = EVENT_TEMPLATES.get(tgt_lang, EVENT_TEMPLATES["en"])
    template = lang_templates.get(event_type)

    if template is not None:
        rendered = template.format(medicine=med_label, minutes=next_reminder_minutes)
        return TranslationResult(
            translated_text=rendered,
            translation_available=True,
            method="same_language" if src_lang == tgt_lang else "template",
        )

    if original_transcript and src_lang == tgt_lang:
        return TranslationResult(
            translated_text=original_transcript.strip(),
            translation_available=True,
            method="same_language",
        )

    if original_transcript and use_llm_for_freeform:
        llm_out = translate_freeform_with_local_llm(original_transcript, src_lang, tgt_lang)
        if llm_out:
            return TranslationResult(
                translated_text=llm_out,
                translation_available=True,
                method="local_llm",
            )

    fallback_msg = lang_templates.get(
        "ELDER_HELP_REQUESTED", "Elder response recorded. Translation unavailable."
    )
    return TranslationResult(
        translated_text=fallback_msg,
        translation_available=False,
        method="unavailable",
    )
