import type { LanguageCode } from "@/lib/api-types";
import { speakText, type SpeechResult } from "./speechSynthesis";

export type ElderButtonAction =
  | "safe"
  | "medicine_check"
  | "repeat"
  | "sos"
  | "cancel_sos"
  | "language_updated"
  | "back"
  | "medicine_taken"
  | "medicine_later";

const ACTION_FEEDBACK_MESSAGES: Record<ElderButtonAction, Record<LanguageCode, string>> = {
  safe: {
    en: "Thank you. Your safety confirmation has been recorded.",
    te: "ధన్యవాదాలు. మీరు సురక్షితంగా ఉన్నారని నమోదు చేయబడింది.",
    hi: "धन्यवाद। आपकी सुरक्षा की पुष्टि दर्ज कर ली गई है।",
    ta: "நன்றி. நீங்கள் பாதுகாப்பாக உள்ளீர்கள் என்பது பதிவு செய்யப்பட்டது.",
  },
  medicine_check: {
    en: "Let me check your medicine schedule.",
    te: "మీ మందుల సమయం చూస్తున్నాను.",
    hi: "मैं आपकी दवा का समय देख रहा हूँ।",
    ta: "உங்கள் மருந்து நேரத்தைச் சரிபார்க்கிறேன்.",
  },
  repeat: {
    en: "Repeating the previous message.",
    te: "ముందు చెప్పిన సందేశాన్ని మళ్ళీ చెబుతున్నాను.",
    hi: "पिछला संदेश दोहराया जा रहा है।",
    ta: "முந்தைய செய்தியை மீண்டும் சொல்கிறேன்.",
  },
  sos: {
    en: "Emergency assistance is being requested.",
    te: "అత్యవసర సహాయం కోసం కుటుంబానికి సందేశం పంపబడుతోంది.",
    hi: "आपातकालीन सहायता का अनुरोध भेजा जा रहा है।",
    ta: "அவசர உதவிக்கான தகவல் அனுப்பப்படுகிறது.",
  },
  cancel_sos: {
    en: "Your cancellation request is being processed.",
    te: "అత్యవసర అభ్యర్థనను రద్దు చేస్తున్నాము.",
    hi: "आपका रद्दीकरण अनुरोध संसाधित किया जा रहा है।",
    ta: "உங்கள் ரத்து கோரிக்கை செயல்படுத்தப்படுகிறது.",
  },
  language_updated: {
    en: "Your language preference has been updated.",
    te: "మీ భాష తెలుగులోకి మార్చబడింది.",
    hi: "आपकी भाषा हिन्दी में बदल दी गई है।",
    ta: "உங்கள் மொழி தமிழாக மாற்றப்பட்டது.",
  },
  back: {
    en: "Returning to the previous screen.",
    te: "మునుపటి స్క్రీన్‌కు తిరిగి వెళ్తున్నాము.",
    hi: "पिछली स्क्रीन पर वापस जा रहे हैं।",
    ta: "முந்தைய திரைக்குத் திரும்புகிறோம்.",
  },
  medicine_taken: {
    en: "Thank you. Your medicine has been recorded as taken.",
    te: "ధన్యవాదాలు. మీరు మందు వేసుకున్నారని నమోదు చేయబడింది.",
    hi: "धन्यवाद। आपकी दवा ली गई के रूप में दर्ज हो गई है।",
    ta: "நன்றி. உங்கள் மருந்து எடுத்துக்கொள்ளப்பட்டதாகப் பதிவு செய்யப்பட்டது.",
  },
  medicine_later: {
    en: "Okay, I will remind you again later.",
    te: "సరే, తరువాత మళ్ళీ గుర్తు చేస్తాను.",
    hi: "ठीक है, मैं आपको बाद में फिर याद दिलाऊँगा।",
    ta: "சரி, பின்னர் மீண்டும் நினைவூட்டுகிறேன்.",
  },
};

export function getActionFeedbackText(
  action: ElderButtonAction,
  language: LanguageCode
): string {
  return ACTION_FEEDBACK_MESSAGES[action][language] ?? ACTION_FEEDBACK_MESSAGES[action].en;
}

export async function speakActionFeedback(
  action: ElderButtonAction,
  language: LanguageCode,
  options?: { allowFallback?: boolean }
): Promise<SpeechResult> {
  const text = getActionFeedbackText(action, language);
  return speakText(text, language, "normal", options);
}
