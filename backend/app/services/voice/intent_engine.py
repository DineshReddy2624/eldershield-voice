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
            "en": ("yes", "yeah", "yep", "confirm", "correct", "ok", "okay", "sure", "please do", "do it", "avunu", "haan", "aama"),
            "te": ("అవును", "అవునండి", "హా", "హ", "సరే", "ఓకే", "ఆ", "చేయి", "నిర్ధారించు"),
            "hi": ("हाँ", "हां", "जी", "जी हाँ", "ठीक है", "ओके", "करो"),
            "ta": ("ஆம்", "ஆமாம்", "சரி", "ஓகே", "செய்"),
        },
    ),
    IntentDefinition(
        name="CONFIRM_NO",
        requires_confirmation=False,
        phrases={
            "en": ("no", "nope", "don't", "do not", "haven't", "did not", "ledu", "kaadu", "nahi", "illai"),
            "te": ("కాదు", "లేదు", "లేదండి", "వద్దు", "నో"),
            "hi": ("नहीं", "नही", "मत करो", "नो"),
            "ta": ("இல்லை", "இல்ல", "வேண்டாம்", "நோ"),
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
                "i haven't taken it",
                "i haven't taken my tablet",
                "i have not taken my tablet yet",
                "i haven't taken",
                "i didn't take it",
                "i didn't take my medicine",
                "i did not take my medicine",
                "i did not take it",
                "i forgot to take my medicine",
                "i forgot to take it",
                "forgot to take",
                "i forgot",
                "forgot",
                "have not taken",
                "haven't taken",
                "did not take",
                "didn't take",
                "not taken",
                "no not yet",
                "not yet",
            ),
            "te": ("నేను మందు వేసుకోలేదు", "నేను ఇంకా మందు వేసుకోలేదు", "మందు ఇంకా వేసుకోలేదు", "మాత్ర వేసుకోలేదు", "మందు మర్చిపోయాను", "నేను మందు మర్చిపోయాను", "మర్చిపోయాను", "మర్చిపోయా", "ఇప్పటివరకు తీసుకోలేదు", "లేదు తీసుకోలేదు", "వద్దు ఇంకా తీసుకోలేదు", "ఇంకా తీసుకోలేదు", "ఇంకా మందు వేయలేదు", "ఇంకా వేసుకోలేదు", "మందు తీసుకోలేదు", "ఇంకా వేయలేదు", "తీసుకోలేదు", "వేసుకోలేదు", "వేయలేదు", "తీసుకోలే", "వేసుకోలే", "ఇంకా లేదు"),
            "hi": ("मैंने अभी तक दवाई नहीं ली", "मैंने अभी दवा नहीं ली", "अभी तक दवा नहीं ली", "अभी तक नहीं ली", "मैंने नहीं ली", "गोली नहीं ली", "मैंने अभी दवाई नहीं खाई", "मैं दवा लेना भूल गया", "भूल गया", "भूल गई", "अभी दवा नहीं ली", "नहीं ली है", "अभी नहीं ली", "नहीं ली", "नहीं खाई", "दवा नहीं ली", "अभी नहीं खाई", "अभी नहीं"),
            "ta": ("நான் இன்னும் மாத்திரை சாப்பிடவில்லை", "நான் மருந்து எடுத்துக்கொள்ளவில்லை", "நான் இன்னும் மருந்து எடுக்கவில்லை", "இன்னும் மருந்து எடுத்துக்கொள்ளவில்லை", "இன்னும் மாத்திரை எடுக்கவில்லை", "மருந்து எடுக்கவில்லை", "மாத்திரை எடுக்கவில்லை", "இன்னும் சாப்பிடவில்லை", "மருந்து எடுக்க மறந்துவிட்டேன்", "மறந்துவிட்டேன்", "மருந்து இன்னும் எடுக்கவில்லை", "இன்னும் எடுக்கவில்லை", "எடுக்கவில்லை", "எடுக்கல", "சாப்பிடவில்லை", "இன்னும் இல்லை"),
        },
    ),
    IntentDefinition(
        name="TAKEN",
        requires_confirmation=True,
        phrases={
            "en": ("yes i did", "yes i took it", "i have taken my medicine", "i have already taken my tablet", "i have taken it", "i have taken", "already taken", "i already took", "i took my medicine", "i took it", "i finished my medicine", "i finished it", "i swallowed it", "i had my tablet", "took medicine", "medicine taken", "taken it", "i took", "taken", "that's done", "all done", "finished", "done", "of course"),
            "te": ("నేను మందు వేసుకున్నాను", "నేను మందులు వేసుకున్నాను", "మాత్ర వేసుకున్నాను", "మాత్ర తీసుకున్నాను", "అయిపోయింది తీసుకున్నాను", "ఇప్పటికే వేసుకున్నాను", "ఇప్పటికే తీసుకున్నాను", "ఇప్పుడే తీసుకున్నాను", "ఆల్రెడీ వేసుకున్నా", "ఆల్రెడీ తీసుకున్నా", "మందు తీసుకున్నాను", "మందు వేసుకున్నాను", "అవును వేసుకున్నాను", "అవును తీసుకున్నాను", "అవును తీసేసాను", "అవును తీసుకున్న", "అవును వేసుకున్న", "సరే తీసుకున్నాను", "పూర్తి చేశాను", "తీసుకున్నాను", "వేసుకున్నాను", "తీసుకున్నా", "వేసుకున్నా", "తీసుకున్న", "వేసుకున్న", "తీసేశాను", "వేసేశాను", "తీసేసాను", "వేసేసాను", "తీసేసా", "వేసేసా", "తిన్నాను", "తిన్నా", "తాగాను", "తాగా", "అయిపోయింది"),
            "hi": ("हाँ मैंने दवा ले ली है", "हाँ मैंने ले ली", "मैंने दवा खा ली", "मैंने दवा ले ली", "मैंने ले ली", "गोली ले ली", "पहले ही ले ली", "अभी ले ली", "दवा ले ली", "दवा खा ली", "हाँ ले ली", "ले ली", "ले लिया", "खा ली", "खा लिया", "हो गया", "हो गई", "कर लिया"),
            "ta": ("ஆம் எடுத்துக்கொண்டேன்", "நான் மருந்து எடுத்துக்கொண்டேன்", "நான் மருந்து எடுத்துவிட்டேன்", "மாத்திரை எடுத்துவிட்டேன்", "மருந்து எடுத்துவிட்டேன்", "சரி எடுத்துவிட்டேன்", "ஏற்கனவே எடுத்துவிட்டேன்", "இப்போதுதான் எடுத்தேன்", "சாப்பிட்டுவிட்டேன்", "மருந்து சாப்பிட்டேன்", "ஆமாம் எடுத்தேன்", "எடுத்துக்கொண்டேன்", "எடுத்துவிட்டேன்", "எடுத்தேன்", "எடுத்தாச்சு", "சாப்பிட்டேன்", "சாப்பிட்டாச்சு", "முடிந்தது"),
        },
    ),
    IntentDefinition(
        name="LATER",
        requires_confirmation=False,
        phrases={
            "en": ("remind me later", "remind me after", "make it", "i'll take it later", "in a little while", "later", "in 15 minutes", "snooze", "after some time"),
            "te": ("తర్వాత గుర్తు చేయి", "తర్వాత గుర్తు చేయండి", "తర్వాత తీసుకుంటాను", "కొద్దిసేపటి తర్వాత", "కాసేపు ఆగి గుర్తు చేయి", "తర్వాత", "కాసేపు ఆగి"),
            "hi": ("बाद में याद दिलाना", "बाद में याद दिलाओ", "मैं बाद में लूंगा", "बाद में", "थोड़ी देर बाद"),
            "ta": ("பிறகு நினைவூட்டுங்கள்", "கழித்து நினைவூட்டுங்கள்", "பிறகு நினைவூட்டு", "சிறிது நேரம் கழித்து", "கொஞ்ச நேரம் கழித்து", "பிறகு எடுத்துக்கொள்கிறேன்", "பிறகு"),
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
                "ఏ టాబ్లెట్",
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
            "hi": ("फिर से बोलो", "फिर से बोलिए", "दोबारा बताओ"),
            "ta": ("மீண்டும் சொல்", "மறுபடியும் சொல்"),
        },
    ),
    IntentDefinition(
        name="SPEAK_SLOWER",
        requires_confirmation=False,
        phrases={
            "en": ("speak slowly", "slower", "too fast", "slow down"),
            "te": ("నెమ్మదిగా చెప్పు", "నెమ్మదిగా మాట్లాడు", "మెల్లగా మాట్లాడు"),
            "hi": ("धीरे बोलो", "धीरे बोलिए", "आराम से बोलो"),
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
            "hi": ("समय क्या हुआ", "अभी समय क्या है", "आज की तारीख"),
            "ta": ("நேரம் என்ன", "இன்றைய தேதி"),
        },
    ),
    IntentDefinition(
        name="NAVIGATE",
        requires_confirmation=False,
        phrases={
            "en": ("open my home", "return to home", "go home", "open medicines", "open reminders", "open emergency", "go back"),
            "te": ("హోమ్ తెరువు", "మందులు తెరువు", "వెనక్కి వెళ్ళు"),
            "hi": ("होम खोलो", "दवाइयाँ खोलो", "दवाई खोलें", "वापस जाओ"),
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


def extract_delay_minutes(normalized: str) -> Optional[int]:
    """Extract a requested reminder delay in minutes from multilingual speech, clamped to 1..240."""
    m = re.search(r"(\d+)\s*(?:min|minute|minutes|నిమిష|मिनट|நிமிட)", normalized)
    if m:
        val = int(m.group(1))
        return max(1, min(val, 240))
    m_hr = re.search(r"(\d+)\s*(?:hr|hour|hours|గంట|घंट|மணி)", normalized)
    if m_hr:
        val = int(m_hr.group(1)) * 60
        return max(1, min(val, 240))
    if any(k in normalized for k in ("half an hour", "అరగంట", "आधा घंटा", "அரை மணி")):
        return 30
    if any(k in normalized for k in ("an hour", "1 hour", "గంట తర్వాత", "एक घंटे", "ஒரு மணி")):
        return 60
    if any(k in normalized for k in ("పది నిమిష", "दस मिनट", "பத்து நிமிட")):
        return 10
    if any(k in normalized for k in ("ఐదు నిమిష", "पांच मिनट", "ஐந்து நிமிட")):
        return 5
    if any(k in normalized for k in ("పదిహేను నిమిష", "पंद्रह मिनट", "பதினைந்து நிமிட")):
        return 15
    return None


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

    # Check refusal and reschedule-time queries before phrase matching so they never fall to UNKNOWN
    if _REFUSAL_RE.search(normalized):
        return MatchedIntent(
            intent="MEDICINE_REFUSAL",
            confidence=base_confidence,
            spoken_reply_key="voice.medicine_refusal",
        )
    if _RESCHEDULE_TIME_RE.search(normalized):
        return MatchedIntent(
            intent="RESCHEDULE_TIME_QUERY",
            confidence=base_confidence,
            spoken_reply_key="voice.reschedule_time",
        )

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
        delay_mins = extract_delay_minutes(normalized)
        if delay_mins is not None:
            return MatchedIntent(
                intent="LATER",
                confidence=base_confidence,
                spoken_reply_key="voice.later",
                requires_confirmation=False,
                entities={"delay_minutes": str(delay_mins)},
            )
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

    if _REFUSAL_RE.search(normalized):
        return MatchedIntent(
            intent="MEDICINE_REFUSAL",
            confidence=base_confidence,
            spoken_reply_key="voice.medicine_refusal",
        )
    if _RESCHEDULE_TIME_RE.search(normalized):
        return MatchedIntent(
            intent="RESCHEDULE_TIME_QUERY",
            confidence=base_confidence,
            spoken_reply_key="voice.reschedule_time",
        )

    # If a delay duration is explicitly stated (e.g. "No, make it 20 minutes"), treat as LATER
    delay_mins_override = extract_delay_minutes(normalized)
    if delay_mins_override is not None and best_intent.name in ("CONFIRM_NO", "NOT_TAKEN", "LATER"):
        return MatchedIntent(
            intent="LATER",
            confidence=base_confidence,
            spoken_reply_key="voice.later",
            requires_confirmation=False,
            entities={"delay_minutes": str(delay_mins_override)},
        )

    entities: Dict[str, str] = {}
    if best_intent.name == "CHANGE_LANGUAGE":
        target_lang = detect_target_language(normalized)
        if target_lang:
            entities["target_language"] = target_lang
    elif best_intent.name == "NAVIGATE":
        entities["route"] = _extract_navigation_target(normalized)
    elif best_intent.name == "LATER":
        delay_mins = extract_delay_minutes(normalized)
        if delay_mins is not None:
            entities["delay_minutes"] = str(delay_mins)

    return MatchedIntent(
        intent=best_intent.name,
        confidence=base_confidence,
        spoken_reply_key=f"voice.{best_intent.name.lower()}",
        requires_confirmation=best_intent.requires_confirmation,
        entities=entities,
    )


_REFUSAL_RE = re.compile(
    r"\b(don'?t\s+want\s+to\s+take|do\s+not\s+want\s+to\s+take|refuse\s+to\s+take|won'?t\s+take)\b"
    r"|మందు\s*వేసుకోవడం\s*ఇష్టం\s*లేదు|తీసుకోవాలని\s*లేదు"
    r"|दवा\s*नहीं\s*लेनी|नहीं\s*लेना\s*चाहता"
    r"|மருந்து\s*வேண்டாம்|எடுக்க\s*விருப்பமில்லை",
    re.IGNORECASE,
)

_RESCHEDULE_TIME_RE = re.compile(
    r"\b(what\s+time\s+will\s+that\s+be|when\s+will\s+you\s+remind|what\s+time\s+is\s+the\s+reminder)\b"
    r"|ఎన్ని\s*గంటలకు|ఎప్పుడు\s*గుర్తు\s*చేస్తారు"
    r"|कितने\s*बजे|कब\s*याद\s*दिलाओगे"
    r"|எத்தனை\s*மணிக்கு|எப்போது\s*நினைவூட்டுவீர்கள்",
    re.IGNORECASE,
)


_CATEGORY_BY_INTENT: Dict[str, str] = {
    "SOS": "SOS_OR_HELP",
    "HELP": "SOS_OR_HELP",
    "MEDICINE_REFUSAL": "MEDICINE_CONVERSATION",
    "RESCHEDULE_TIME_QUERY": "MEDICINE_CONVERSATION",
    "TAKEN": "MEDICINE_CONVERSATION",
    "NOT_TAKEN": "MEDICINE_CONVERSATION",
    "LATER": "MEDICINE_CONVERSATION",
    "MEDICINE_STATUS": "MEDICINE_CONVERSATION",
    "NEXT_MEDICINE": "MEDICINE_CONVERSATION",
    "TODAY_MEDICINES": "MEDICINE_CONVERSATION",
    "MEDICINE_INFO": "MEDICINE_CONVERSATION",
    "CONFIRM_YES": "MEDICINE_CONVERSATION",
    "CONFIRM_NO": "MEDICINE_CONVERSATION",
    "SAFE": "CHECKIN_CONVERSATION",
    "CHECKIN_STATUS": "CHECKIN_CONVERSATION",
    "CONTACT_INFO": "FAMILY_CONTACT_INFORMATION",
    "ELDER_PROFILE_INFO": "ELDER_PROFILE_INFORMATION",
    "SCHEDULE_STATUS": "APPLICATION_ACTION",
    "CHANGE_LANGUAGE": "APPLICATION_ACTION",
    "REPEAT": "APPLICATION_ACTION",
    "SPEAK_SLOWER": "APPLICATION_ACTION",
    "TIME_DATE": "APPLICATION_ACTION",
    "NAVIGATE": "APPLICATION_ACTION",
    "CANCEL": "APPLICATION_ACTION",
    "GREETING": "GENERAL_CONVERSATION",
    "GENERAL_QUESTION": "GENERAL_CONVERSATION",
    "FEELING_TIRED": "GENERAL_CONVERSATION",
    "AMBIGUOUS": "CLARIFICATION_REQUIRED",
    "UNKNOWN": "UNKNOWN",
}

_NEXT_MEDICINE_PATTERNS = re.compile(
    r"next\s+(medicine|tablet|pill|dose)|when\s+is\s+my\s+next|when\s+should\s+i\s+take\s+it"
    r"|తర్వాత\s*ఏ\s*మందు|తర్వాతి\s*మందు|ఎప్పుడు\s*వేసుకోవాలి"
    r"|अगली\s*दवा|अगली\s*दवाई|कब\s*लेनी"
    r"|அடுத்த\s*மருந்து|எப்போது\s*எடுக்க",
    re.IGNORECASE,
)

_MEDICINE_INFO_PATTERNS = re.compile(
    r"what\s+is\s+(that|this)\s+(tablet|medicine|pill)\s+for|tell\s+me\s+about\s+my\s+medicines|what\s+is\s+it\s+for"
    r"|ఈ\s*మందు\s*దేనికి|ఆ\s*మందు\s*దేనికి|దేనికి\s*ఉపయోగపడుతుంది"
    r"|यह\s*दवा\s*किस\s*लिए|इस\s*दवा\s*के\s*बारे"
    r"|இந்த\s*மருந்து\s*எதற்கு|இந்த\s*மருந்து\s*எதற்காக|மருந்து\s*பற்றி",
    re.IGNORECASE,
)

_ELDER_PROFILE_PATTERNS = re.compile(
    r"my\s+name|who\s+am\s+i|my\s+profile|my\s+age|what\s+language"
    r"|నా\s*పేరు|నా\s*వివరాలు"
    r"|मेरा\s*नाम|मेरी\s*जानकारी"
    r"|என்\s*பெயர்|என்\s*விவரம்",
    re.IGNORECASE,
)

_GENERAL_CONVERSATION_PATTERNS = re.compile(
    r"how\s+are\s+you|what\s+can\s+you\s+(help|do)|thank\s+you|thanks|did\s+not\s+understand|explain\s+again|next\s+appointment"
    r"|మీరు\s*ఎలా\s*ఉన్నారు|మీరు\s*ఏం\s*సహాయం|నాకు\s*అర్థం\s*కాలేదు|ధన్యవాదాలు"
    r"|आप\s*कैसे\s*हैं|क्या\s*मदद|धन्यवाद"
    r"|நீங்கள்\s*எப்படி\s*இருக்கிறீர்கள்|நன்றி|என்ன\s*உதவி",
    re.IGNORECASE,
)


_TODAY_MEDICINES_PATTERNS = re.compile(
    r"what\s+medicines?\s+do\s+i\s+have\s+today|which\s+medicines?\s+are\s+(still\s+)?pending|today'?s\s+medicines?"
    r"|ఈరోజు\s*ఏ\s*మందులు|ఈరోజు\s*మందులు"
    r"|आज\s*मुझे\s*कौन\s*सी\s*दवा|आज\s*की\s*दवा"
    r"|இன்று\s*நான்\s*என்ன\s*மருந்து|இன்றைய\s*மருந்து",
    re.IGNORECASE,
)

_CHECKIN_STATUS_PATTERNS = re.compile(
    r"completed\s+today'?s\s+check-?in|check-?in\s+status|if\s+i\s+miss\s+my\s+check-?in|mark\s+me\s+safe"
    r"|ఈరోజు\s*చెక్-?ఇన్|క్షేమ\s*సమాచారం\s*నమోదైందా"
    r"|आज\s*की\s*जांच|चेक-?इन\s*पूरा"
    r"|இன்றைய\s*நல\s*விசாரிப்பு|செக்-?இன்",
    re.IGNORECASE,
)

_FEELING_TIRED_PATTERNS = re.compile(
    r"feeling\s+tired|feel\s+weak|headache|not\s+feeling\s+well|uncomfortable"
    r"|అలసటగా\s*ఉంది|తలనొప్పి|బాగాలేదు"
    r"|थकान\s*हो\s*रही|परेशानी\s*हो\s*रही|तबीयत\s*ठीक\s*नहीं"
    r"|சோர்வாக\s*இருக்கிறது|உடம்பு\s*சரியில்லை",
    re.IGNORECASE,
)


def detect_conversational_subintent(transcript: str) -> Optional[str]:
    """Detect natural conversational medicine/profile/general queries before LLM fallback."""
    if _TODAY_MEDICINES_PATTERNS.search(transcript):
        return "TODAY_MEDICINES"
    if _NEXT_MEDICINE_PATTERNS.search(transcript):
        return "NEXT_MEDICINE"
    if _MEDICINE_INFO_PATTERNS.search(transcript):
        return "MEDICINE_INFO"
    if _CHECKIN_STATUS_PATTERNS.search(transcript):
        return "CHECKIN_STATUS"
    if _ELDER_PROFILE_PATTERNS.search(transcript):
        return "ELDER_PROFILE_INFO"
    if _FEELING_TIRED_PATTERNS.search(transcript):
        return "FEELING_TIRED"
    if _GENERAL_CONVERSATION_PATTERNS.search(transcript):
        return "GENERAL_QUESTION"
    if any(k in transcript for k in ("కొడుకు నంబర్", "కుటుంబ నంబర్", "బేటే का नंबर")):
        return "CONTACT_INFO"
    return None


def classify_conversation_category(
    intent: str,
    *,
    llm_category: Optional[str] = None,
    needs_clarification: bool = False,
) -> str:
    """Map an intent + optional LLM category into one of the 9 Phase 7 routing categories."""
    # Deterministic safety and domain categories always take precedence over LLM category
    deterministic = _CATEGORY_BY_INTENT.get(intent)
    if deterministic and deterministic not in ("UNKNOWN",):
        return deterministic
    if needs_clarification:
        return "CLARIFICATION_REQUIRED"
    if llm_category and llm_category in (
        "APPLICATION_ACTION",
        "MEDICINE_CONVERSATION",
        "CHECKIN_CONVERSATION",
        "SOS_OR_HELP",
        "GENERAL_CONVERSATION",
        "ELDER_PROFILE_INFORMATION",
        "FAMILY_CONTACT_INFORMATION",
        "CLARIFICATION_REQUIRED",
        "UNKNOWN",
    ):
        return llm_category
    return "UNKNOWN"
