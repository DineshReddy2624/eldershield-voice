"""Extensible multilingual intent recognition and entity extraction engine."""

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from app.services.voice.language_processor import (
    detect_target_language,
    normalize_transcript,
    resolve_language_code,
)


@dataclass(frozen=True)
class IntentDefinition:
    """Declarative definition for a supported voice assistant intent."""

    name: str
    requires_confirmation: bool
    phrases: Dict[str, Tuple[str, ...]]


@dataclass(frozen=True)
class MatchedIntent:
    """Output of the deterministic multilingual intent & entity engine."""

    intent: str
    confidence: float
    spoken_reply_key: str
    requires_confirmation: bool = False
    entities: Dict[str, str] = field(default_factory=dict)


INTENT_REGISTRY: Tuple[IntentDefinition, ...] = (
    # Safety-critical SOS / Cancel / Confirm
    IntentDefinition(
        name="SOS",
        requires_confirmation=False,
        phrases={
            "en": (
                "emergency",
                "sos",
                "i fell",
                "i have fallen",
                "i am in danger",
                "cannot move",
                "can't move",
                "call my family",
                "tell my family i need help",
                "urgent help",
                "save me",
            ),
            "te": (
                "అత్యవసరం",
                "నా కుటుంబానికి కాల్ చేయి",
                "పడిపోయాను",
                "ప్రమాదంలో ఉన్నాను",
                "కదలలేకపోతున్నాను",
                "ఎమర్జెన్సీ",
            ),
            "hi": (
                "आपातकाल",
                "मैं गिर गया",
                "मैं गिर गई",
                "खतरे में हूँ",
                "हिल नहीं सकता",
                "परिवार को कॉल करो",
                "बचाओ",
            ),
            "ta": (
                "அவசரம்",
                "நான் விழுந்துவிட்டேன்",
                "ஆபத்து",
                "குடும்பத்திற்கு அழை",
                "காப்பாற்றுங்கள்",
            ),
        },
    ),
    IntentDefinition(
        name="CANCEL",
        requires_confirmation=False,
        phrases={
            "en": ("cancel emergency", "cancel sos", "cancel", "stop emergency", "false alarm", "never mind"),
            "te": ("రద్దు చేయి", "ఆపు", "కాన్సిల్", "అవసరం లేదు"),
            "hi": ("रद्द करो", "कैंसल", "रोको", "बंद करो"),
            "ta": ("ரத்து செய்", "நிறுத்து", "வேண்டாம்"),
        },
    ),
    IntentDefinition(
        name="CONFIRM_YES",
        requires_confirmation=False,
        phrases={
            "en": ("yes", "yeah", "yep", "confirm", "correct", "ok", "okay", "please do", "do it", "avunu", "haan", "aama"),
            "te": ("అవును", "సరే", "చేయి", "నిర్ధారించు"),
            "hi": ("हाँ", "हां", "जी", "ठीक है", "करो"),
            "ta": ("ஆம்", "சரி", "செய்"),
        },
    ),
    IntentDefinition(
        name="CONFIRM_NO",
        requires_confirmation=False,
        phrases={
            "en": ("no", "nope", "don't", "do not", "haven't", "did not", "ledu", "kaadu", "nahi", "illai"),
            "te": ("కాదు", "లేదు", "వద్దు"),
            "hi": ("नहीं", "नही", "मत करो"),
            "ta": ("இல்லை", "வேண்டாம்"),
        },
    ),
    # Help / General assistance
    IntentDefinition(
        name="HELP",
        requires_confirmation=False,
        phrases={
            "en": ("help me", "i need help", "i need assistance", "help", "feeling unwell", "not feeling well"),
            "te": ("నాకు సహాయం కావాలి", "సహాయం", "బాగోలేదు", "నాకు బాగోలేదు"),
            "hi": ("मुझे मदद चाहिए", "मदद", "तबीयत ठीक नहीं", "मैं ठीक नहीं हूँ"),
            "ta": ("எனக்கு உதவி வேண்டும்", "உதவி செய்யுங்கள்", "உதவி", "உடம்பு சரியில்லை"),
        },
    ),
    # Medicine management
    IntentDefinition(
        name="NOT_TAKEN",
        requires_confirmation=False,
        phrases={
            "en": (
                "i haven't taken",
                "have not taken",
                "haven't taken",
                "did not take",
                "didn't take",
                "not taken",
                "not yet",
            ),
            "te": ("ఇంకా తీసుకోలేదు", "తీసుకోలేదు", "వేసుకోలేదు"),
            "hi": ("अभी नहीं ली", "नहीं ली", "दवा नहीं ली", "अभी नहीं खाई"),
            "ta": ("இன்னும் எடுக்கவில்லை", "எடுக்கவில்லை", "சாப்பிடவில்லை"),
        },
    ),
    IntentDefinition(
        name="TAKEN",
        requires_confirmation=True,
        phrases={
            "en": ("i have taken", "i already took", "i took my medicine", "took medicine", "medicine taken", "taken it", "i took", "taken"),
            "te": ("నేను మందులు వేసుకున్నాను", "మందు వేసుకున్నాను", "అవును, తీసుకున్నాను", "వేసుకున్నాను", "తీసుకున్నాను"),
            "hi": ("मैंने दवा ले ली", "दवा ले ली", "खा ली"),
            "ta": ("நான் மருந்து எடுத்துவிட்டேன்", "மருந்து சாப்பிட்டேன்", "எடுத்துவிட்டேன்", "சாப்பிட்டேன்"),
        },
    ),
    IntentDefinition(
        name="LATER",
        requires_confirmation=False,
        phrases={
            "en": ("remind me later", "later", "in 15 minutes", "snooze", "after some time"),
            "te": ("తర్వాత గుర్తు చేయి", "తర్వాత తీసుకుంటాను", "కాసేపు ఆగి గుర్తు చేయి", "తర్వాత", "కాసేపు ఆగి"),
            "hi": ("बाद में याद दिलाओ", "बाद में", "थोड़ी देर बाद"),
            "ta": ("பிறகு நினைவூட்டு", "கொஞ்ச நேரம் கழித்து", "பிறகு"),
        },
    ),
    IntentDefinition(
        name="MEDICINE_STATUS",
        requires_confirmation=False,
        phrases={
            "en": (
                "what medicines",
                "which medicine",
                "my medicine",
                "next medicine",
                "when is my next medicine",
                "take any medicine now",
                "medicine reminder",
                "remind me to take my medicine",
                "pending medicine",
                "which one",
            ),
            "te": (
                "నాకు మందులు గుర్తు చేయి",
                "ఈరోజు నా మందులు ఏమిటి",
                "ఏ మందు",
                "మందుల సమయం",
            ),
            "hi": (
                "मुझे दवा याद दिलाओ",
                "आज मेरी दवाइयाँ कौन सी हैं",
                "कौन सी दवा",
                "दवा का समय",
            ),
            "ta": (
                "எனக்கு மருந்தை நினைவூட்டு",
                "இன்று என்ன மருந்து",
                "எந்த மருந்து",
            ),
        },
    ),
    # Daily check-in
    IntentDefinition(
        name="SAFE",
        requires_confirmation=False,
        phrases={
            "en": ("i am fine", "i am safe", "i am okay", "i am ok", "i am good", "feeling fine", "safe"),
            "te": ("నేను బాగున్నాను", "నేను క్షేమంగా ఉన్నాను", "క్షేమంగా ఉన్నాను", "బాగున్నాను"),
            "hi": ("मैं ठीक हूँ", "मैं सुरक्षित हूँ", "ठीक हूँ"),
            "ta": ("நான் நலமாக இருக்கிறேன்", "நான் பாதுகாப்பாக இருக்கிறேன்", "பாதுகாப்பாக இருக்கிறேன்", "நலமாக இருக்கிறேன்"),
        },
    ),
    # Contacts & Schedules
    IntentDefinition(
        name="CONTACT_INFO",
        requires_confirmation=False,
        phrases={
            "en": ("emergency contact", "family contact", "contact my family", "who is my contact", "who should i call", "show family phone", "family status"),
            "te": ("కుటుంబ సంప్రదింపు నంబర్", "కుటుంబ నంబర్", "సంప్రదింపు నంబర్", "అత్యవసర నంబర్", "కుటుంబానికి ఫోన్", "ఎమర్జెన్సీ కాంటాక్ట్", "కుటుంబ సభ్యులు"),
            "hi": ("परिवार का नंबर", "आपातकालीन संपर्क", "आपातकालीन नंबर", "परिवार को फोन नंबर", "परिवार से बात"),
            "ta": ("குடும்ப எண்", "அவசர தொடர்பு", "குடும்பத் தொடர்பு"),
        },
    ),
    IntentDefinition(
        name="SCHEDULE_STATUS",
        requires_confirmation=False,
        phrases={
            "en": ("my schedule", "next reminder", "what should i do next", "what do i need to do", "pending reminders"),
            "te": ("ఈరోజు షెడ్యూల్", "తర్వాత ఏమి చేయాలి", "గుర్తు చేయి"),
            "hi": ("आज का शेड्यूल", "आगे क्या करना है", "अगला रिमाइंडर"),
            "ta": ("இன்றைய அட்டவணை", "அடுத்து என்ன செய்ய வேண்டும்"),
        },
    ),
    # Voice controls & Navigation
    IntentDefinition(
        name="REPEAT",
        requires_confirmation=False,
        phrases={
            "en": ("repeat that", "repeat", "say that again", "pardon"),
            "te": ("మళ్ళీ చెప్పు", "తిరిగి చెప్పు"),
            "hi": ("फिर से बोलो", "दोबारा बताओ"),
            "ta": ("மீண்டும் சொல்", "மறுபடியும் சொல்"),
        },
    ),
    IntentDefinition(
        name="SPEAK_SLOWER",
        requires_confirmation=False,
        phrases={
            "en": ("speak slowly", "slower", "too fast", "slow down"),
            "te": ("నెమ్మదిగా చెప్పు", "మెల్లగా మాట్లాడు"),
            "hi": ("धीरे बोलो", "आराम से बोलो"),
            "ta": ("மெதுவாக பேசு", "மெதுவாக சொல்"),
        },
    ),
    IntentDefinition(
        name="CHANGE_LANGUAGE",
        requires_confirmation=False,
        phrases={
            "en": ("change my language", "change language", "switch language", "speak telugu", "speak hindi", "speak tamil", "speak english"),
            "te": ("భాష మార్చు", "తెలుగులో మాట్లాడు"),
            "hi": ("भाषा बदलो", "हिंदी में बोलो"),
            "ta": ("மொழி மாற்று", "தமிழில் பேசு"),
        },
    ),
    IntentDefinition(
        name="TIME_DATE",
        requires_confirmation=False,
        phrases={
            "en": ("what time is it", "current time", "today's date", "what is the date", "what day is it"),
            "te": ("సమయం ఎంత", "ఈరోజు తేదీ"),
            "hi": ("समय क्या हुआ", "आज की तारीख"),
            "ta": ("நேரம் என்ன", "இன்றைய தேதி"),
        },
    ),
    IntentDefinition(
        name="NAVIGATE",
        requires_confirmation=False,
        phrases={
            "en": ("open my home", "return to home", "go home", "open medicines", "open reminders", "open emergency", "go back"),
            "te": ("హోమ్ తెరువు", "మందులు తెరువు", "వెనక్కి వెళ్ళు"),
            "hi": ("होम खोलो", "दवाइयाँ खोलो", "वापस जाओ"),
            "ta": ("முகப்பு திற", "மருந்துகள் திற", "பின்னால் செல்"),
        },
    ),
    IntentDefinition(
        name="GREETING",
        requires_confirmation=False,
        phrases={
            "en": ("hello", "hi", "good morning", "good evening", "what can you do"),
            "te": ("నమస్కారం", "శుభోదయం", "నువ్వు ఏమి చేయగలవు"),
            "hi": ("नमस्ते", "सुप्रभात", "तुम क्या कर सकते हो"),
            "ta": ("வணக்கம்", "காலை வணக்கம்", "நீ என்ன செய்ய முடியும்"),
        },
    ),
)


def _extract_navigation_target(normalized: str) -> str:
    if any(k in normalized for k in ("medicine", "మందు", "दवा", "மருந்து")):
        return "/elder#medicines"
    if any(k in normalized for k in ("emergency", "sos", "అత్యవసరం", "आपात", "அவசரம்")):
        return "/elder#sos"
    if any(k in normalized for k in ("language", "భాష", "भाषा", "மொழி")):
        return "/elder/language"
    if any(k in normalized for k in ("pair", "connect")):
        return "/elder/pair"
    return "/elder"


def match_intent(transcript: str, locale: str, base_confidence: float = 1.0) -> MatchedIntent:
    """Match a transcript against multilingual phrases and extract structured entities."""
    normalized = normalize_transcript(transcript)
    lang = resolve_language_code(locale)
    if not normalized:
        return MatchedIntent(intent="UNKNOWN", confidence=0.0, spoken_reply_key="voice.unknown")

    best_intent: Optional[IntentDefinition] = None
    best_phrase_len = 0
    matched_spans: List[Tuple[str, int, int]] = []

    for definition in INTENT_REGISTRY:
        # Search selected language first, then fallback across all languages
        candidates: List[str] = list(definition.phrases.get(lang, ()))
        for other_lang, phrases in definition.phrases.items():
            if other_lang != lang:
                candidates.extend(phrases)

        for phrase in candidates:
            if phrase.isascii():
                m = re.search(rf"\b{re.escape(phrase)}\b", normalized)
                span = (m.start(), m.end()) if m else None
            else:
                idx = normalized.find(phrase)
                span = (idx, idx + len(phrase)) if idx != -1 else None

            if span is not None:
                matched_spans.append((definition.name, span[0], span[1]))
                if len(phrase) > best_phrase_len:
                    best_intent = definition
                    best_phrase_len = len(phrase)

    if best_intent is None:
        return MatchedIntent(intent="UNKNOWN", confidence=base_confidence, spoken_reply_key="voice.unknown")

    # Detect contradictory positive + negative spans in the same utterance (ignoring substring overlaps)
    neg_spans = [(s, e) for name, s, e in matched_spans if name in ("NOT_TAKEN", "CONFIRM_NO")]
    pos_spans = [(s, e) for name, s, e in matched_spans if name in ("TAKEN", "CONFIRM_YES")]
    has_non_overlapping_pos = any(
        all(pe <= ns or ps >= ne for ns, ne in neg_spans)
        for ps, pe in pos_spans
    )
    if neg_spans and has_non_overlapping_pos and best_intent.name in ("TAKEN", "NOT_TAKEN", "CONFIRM_YES", "CONFIRM_NO"):
        return MatchedIntent(
            intent="AMBIGUOUS",
            confidence=0.45,
            spoken_reply_key="voice.ambiguous",
        )

    entities: Dict[str, str] = {}
    if best_intent.name == "CHANGE_LANGUAGE":
        target_lang = detect_target_language(normalized)
        if target_lang:
            entities["target_language"] = target_lang
    elif best_intent.name == "NAVIGATE":
        entities["route"] = _extract_navigation_target(normalized)

    return MatchedIntent(
        intent=best_intent.name,
        confidence=base_confidence,
        spoken_reply_key=f"voice.{best_intent.name.lower()}",
        requires_confirmation=best_intent.requires_confirmation,
        entities=entities,
    )
