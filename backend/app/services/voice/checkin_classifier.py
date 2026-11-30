"""Dedicated deterministic multilingual Daily Safety Check-in classifier.

Classifies Elder check-in responses into:
- SAFE
- NOT_SAFE
- NEED_HELP
- AMBIGUOUS
- UNRECOGNIZED

Rules:
- Never classifies SAFE based solely on a single keyword ("safe", "fine", "బాగున్నాను") without checking negation.
- Explicit negation ("I am not safe", "నేను బాగోలేను", "నేను క్షేమంగా లేను") is always NOT_SAFE.
- Distress / help requests ("I need help", "నాకు సహాయం కావాలి") are always NEED_HELP.
- Silence, empty text, or unrelated statements never return SAFE.
- "Yes" is SAFE only when answering an active CHECKIN_PROMPT.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Optional

from app.services.voice.language_processor import normalize_transcript, resolve_language_code


@dataclass(frozen=True)
class CheckinClassification:
    category: str  # SAFE | NOT_SAFE | NEED_HELP | AMBIGUOUS | UNRECOGNIZED
    confidence: float
    original_transcript: str
    normalized_transcript: str
    reason: str


# Explicit distress / help requests (highest priority)
_NEED_HELP_RE = re.compile(
    r"\b(need\s+help|help\s+me|call\s+my\s+family|call\s+for\s+help|i\s+fell|fell\s+down|need\s+someone|emergency|sos|save\s+me)\b"
    r"|సహాయం\s*కావాలి|సహాయం\s*చేయండి|పడిపోయాను|వాళ్లకు\s*ఫోన్|కుటుంబానికి\s*కాల్|ఎవరో\s*కావాలి|అత్యవసరం"
    r"|मदद\s*चाहिए|सहायता\s*चाहिए|गिर\s*गया|गिर\s*गई|परिवार\s*को\s*बुला|आपातकालीन"
    r"|உதவி\s*வேண்டும்|உதவி\s*செய்யுங்கள்|விழுந்துவிட்டேன்|குடும்பத்தினரை\s*அழை|அவசரம்",
    re.IGNORECASE,
)

# Explicit negative wellbeing / not safe (checked BEFORE positive!)
_NOT_SAFE_RE = re.compile(
    r"\b(not\s+safe|not\s+fine|not\s+okay|not\s+ok|not\s+well|not\s+feeling\s+well|unwell|feeling\s+dizzy|dizzy|scared|afraid|something\s+is\s+wrong|in\s+pain|hurt|sick|ill)\b"
    r"|\b(having\s+a\s+problem|have\s+a\s+problem|trouble|problem)\b"
    r"|క్షేమంగా\s*లేను|బాగోలేను|బాగాలేను|బాగలేను|ఆరోగ్యం\s*బాగోలేదు|సమస్య\s*ఉంది|తల\s*తిరుగుతోంది|భయంగా\s*ఉంది|నొప్పిగా\s*ఉంది|ఇబ్బందిగా\s*ఉంది"
    r"|ठीक\s*नहीं\s*हूँ|ठीक\s*नहीं\s*हु|सुरक्षित\s*नहीं|तबीयत\s*ठीक\s*नहीं|परेशानी\s*हो\s*रही|परेशानी\s*है|चक्कर\s*आ|डर\s*लग|डर\s*रहा|तकलीफ"
    r"|நலமாக\s*இல்லை|பாதுகாப்பாக\s*இல்லை|நன்றாக\s*இல்லை|உடல்நிலை\s*சரியில்லை|பிரச்சனை\s*இருக்கிறது|தலை\s*சுற்றுகிறது|பயமாக\s*இருக்கிறது",
    re.IGNORECASE,
)

# Negated-problem phrases that actually mean SAFE ("no problem", "not having any problem", "ఎలాంటి సమస్య లేదు")
_NO_PROBLEM_SAFE_RE = re.compile(
    r"\b(no\s+problem|no\s+problems|not\s+having\s+any\s+problem|no\s+issue|nothing\s+wrong)\b"
    r"|సమస్య\s*లేదు|ఎలాంటి\s*సమస్య\s*లేదు|ఇబ్బంది\s*లేదు"
    r"|कोई\s*परेशानी\s*नहीं|कोई\s*समस्या\s*नहीं|कोई\s*दिक्कत\s*नहीं"
    r"|எந்த\s*பிரச்சனையும்\s*இல்லை|பிரச்சனை\s*இல்லை",
    re.IGNORECASE,
)

# "I don't need help" / "मदद नहीं चाहिए" (safe ONLY if paired with explicit wellbeing confirmation)
_NO_HELP_NEEDED_RE = re.compile(
    r"\b(don'?t\s+need\s+help|do\s+not\s+need\s+help|no\s+help\s+needed)\b"
    r"|సహాయం\s*అవసరం\s*లేదు|సహాయం\s*వద్దు"
    r"|मदद\s*नहीं\s*चाहिए"
    r"|உதவி\s*தேவையில்லை",
    re.IGNORECASE,
)

# Positive wellbeing phrases (only checked after negation & distress checks)
_POSITIVE_SAFE_RE = re.compile(
    r"\b(i\s+am\s+safe|i'?m\s+safe|i\s+am\s+fine|i'?m\s+fine|doing\s+well|everything\s+is\s+okay|everything\s+is\s+ok|i\s+am\s+alright|i'?m\s+alright|i\s+am\s+healthy|i'?m\s+okay|i'?m\s+ok|i\s+am\s+okay|i\s+am\s+ok|i\s+am\s+good|i'?m\s+good|all\s+good|all\s+well)\b"
    r"|క్షేమంగా\s*ఉన్నాను|బాగున్నాను|బాగానే\s*ఉన్నాను|అంతా\s*బాగుంది|ఆరోగ్యంగా\s*ఉన్నాను|సురక్షితంగా\s*ఉన్నాను"
    r"|मैं\s*सुरक्षित\s*हूँ|मैं\s*ठीक\s*हूँ|बिल्कुल\s*ठीक\s*हूँ|सब\s*ठीक\s*है|मैं\s*स्वस्थ\s*हूँ"
    r"|நான்\s*நலமாக\s*இருக்கிறேன்|நான்\s*பாதுகாப்பாக\s*இருக்கிறேன்|நன்றாக\s*இருக்கிறேன்|எல்லாம்\s*நன்றாக\s*இருக்கிறது|சரியாக\s*இருக்கிறேன்",
    re.IGNORECASE,
)

_YES_ONLY_RE = re.compile(
    r"^(yes|yeah|yep|ok|okay|sure|అవును|ఆ|సరే|हाँ|जी|जी\s*हाँ|ठीक\s*है|ஆம்|ஆமாம்|சரி)[\s.!?,]*$",
    re.IGNORECASE,
)

_NO_ONLY_RE = re.compile(
    r"^(no|nope|nah|కాదు|లేదు|వద్దు|नहीं|जी\s*नहीं|இல்லை|வேண்டாம்)[\s.!?,]*$",
    re.IGNORECASE,
)


def classify_checkin_response(
    transcript: str,
    language: str = "en",
    *,
    active_question: Optional[str] = None,
) -> CheckinClassification:
    """Deterministically classify a Daily Safety Check-in utterance."""
    _ = resolve_language_code(language)
    normalized = normalize_transcript(transcript)
    if not normalized:
        return CheckinClassification(
            category="UNRECOGNIZED",
            confidence=0.0,
            original_transcript=transcript,
            normalized_transcript=normalized,
            reason="empty_transcript",
        )

    # 1. Negated-problem ("no problem", "ఎలాంటి సమస్య లేదు") is explicitly SAFE unless help is also requested
    has_no_problem = bool(_NO_PROBLEM_SAFE_RE.search(normalized))
    has_no_help_needed = bool(_NO_HELP_NEEDED_RE.search(normalized))
    has_positive = bool(_POSITIVE_SAFE_RE.search(normalized))

    # 2. Check NEED_HELP (but respect explicit "I don't need help" / "मुझे मदद नहीं चाहिए")
    if _NEED_HELP_RE.search(normalized) and not has_no_help_needed:
        if has_positive and not _NOT_SAFE_RE.search(normalized):
            return CheckinClassification(
                category="AMBIGUOUS",
                confidence=0.5,
                original_transcript=transcript,
                normalized_transcript=normalized,
                reason="conflicting_positive_and_help",
            )
        return CheckinClassification(
            category="NEED_HELP",
            confidence=0.95,
            original_transcript=transcript,
            normalized_transcript=normalized,
            reason="explicit_help_or_distress",
        )

    # 3. Check explicit NOT_SAFE (unless neutralized by "no problem" / "not having any problem")
    if _NOT_SAFE_RE.search(normalized) and not has_no_problem:
        if has_positive:
            return CheckinClassification(
                category="AMBIGUOUS",
                confidence=0.5,
                original_transcript=transcript,
                normalized_transcript=normalized,
                reason="conflicting_positive_and_negative",
            )
        return CheckinClassification(
            category="NOT_SAFE",
            confidence=0.93,
            original_transcript=transcript,
            normalized_transcript=normalized,
            reason="explicit_negative_wellbeing",
        )

    # 4. "I don't need help" without positive wellbeing -> clarify; with positive wellbeing -> SAFE
    if has_no_help_needed:
        if has_positive or has_no_problem:
            return CheckinClassification(
                category="SAFE",
                confidence=0.92,
                original_transcript=transcript,
                normalized_transcript=normalized,
                reason="no_help_needed_with_wellbeing",
            )
        return CheckinClassification(
            category="AMBIGUOUS",
            confidence=0.55,
            original_transcript=transcript,
            normalized_transcript=normalized,
            reason="no_help_needed_without_wellbeing_confirmation",
        )

    # 5. Positive wellbeing or explicit no-problem
    if has_positive or has_no_problem:
        return CheckinClassification(
            category="SAFE",
            confidence=0.94,
            original_transcript=transcript,
            normalized_transcript=normalized,
            reason="explicit_positive_wellbeing",
        )

    # 6. Context-dependent "Yes" / "No"
    if _YES_ONLY_RE.match(normalized):
        if active_question in ("CHECKIN_PROMPT", "CHECKIN_HELP_CONFIRM"):
            return CheckinClassification(
                category="NEED_HELP" if active_question == "CHECKIN_HELP_CONFIRM" else "SAFE",
                confidence=0.88,
                original_transcript=transcript,
                normalized_transcript=normalized,
                reason=f"yes_to_{active_question.lower()}",
            )
        return CheckinClassification(
            category="AMBIGUOUS",
            confidence=0.5,
            original_transcript=transcript,
            normalized_transcript=normalized,
            reason="yes_without_checkin_context",
        )

    if _NO_ONLY_RE.match(normalized):
        return CheckinClassification(
            category="AMBIGUOUS",
            confidence=0.55,
            original_transcript=transcript,
            normalized_transcript=normalized,
            reason="bare_no_requires_clarification",
        )

    return CheckinClassification(
        category="UNRECOGNIZED",
        confidence=0.3,
        original_transcript=transcript,
        normalized_transcript=normalized,
        reason="unrelated_or_unrecognized",
    )
