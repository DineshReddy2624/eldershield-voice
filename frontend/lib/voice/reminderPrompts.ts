import type { LanguageCode } from "@/lib/api-types";

export type DayPart = "morning" | "afternoon" | "evening" | "night";

export function getDayPart(localHour?: number): DayPart {
  const hour = typeof localHour === "number" ? localHour : new Date().getHours();
  if (hour >= 5 && hour < 12) return "morning";
  if (hour >= 12 && hour < 17) return "afternoon";
  if (hour >= 17 && hour < 21) return "evening";
  return "night";
}

export function getTimeOfDayGreeting(language: LanguageCode, localHour?: number): string {
  const part = getDayPart(localHour);
  switch (language) {
    case "te":
      return part === "morning"
        ? "శుభోదయం!"
        : part === "afternoon"
          ? "శుభ మధ్యాహ్నం!"
          : part === "evening"
            ? "శుభ సాయంత్రం!"
            : "శుభరాత్రి!";
    case "hi":
      return part === "morning"
        ? "सुप्रभात!"
        : part === "afternoon"
          ? "शुभ दोपहर!"
          : part === "evening"
            ? "शुभ संध्या!"
            : "शुभ रात्रि!";
    case "ta":
      return part === "morning"
        ? "காலை வணக்கம்!"
        : part === "afternoon"
          ? "மதிய வணக்கம்!"
          : part === "evening"
            ? "மாலை வணக்கம்!"
            : "இரவு வணக்கம்!";
    default:
      return part === "morning"
        ? "Good morning!"
        : part === "afternoon"
          ? "Good afternoon!"
          : "Good evening!";
  }
}

const MEDICINE_PHONETICS: Record<Exclude<LanguageCode, "en">, Record<string, string>> = {
  te: {
    sugar: "షుగర్",
    tablet: "టాబ్లెట్",
    tablets: "టాబ్లెట్స్",
    gas: "గ్యాస్",
    bp: "బీపీ",
    dolo: "డోలో",
    metformin: "మెట్‌ఫార్మిన్",
    amlodipine: "ఆమ్లోడిపిన్",
    paracetamol: "పారాసెటమాల్",
    crocin: "క్రోసిన్",
    capsule: "క్యాప్సూల్",
    capsules: "క్యాప్సూల్స్",
    syrup: "సిరప్",
    drops: "డ్రాప్స్",
    insulin: "ఇన్సులిన్",
    vitamin: "విటమిన్",
    calcium: "కాల్షియం",
    plus: "ప్లస్",
    mg: "ఎంజీ",
    ml: "ఎంఎల్",
  },
  hi: {
    sugar: "शुगर",
    tablet: "टैबलेट",
    tablets: "टैबलेट्स",
    gas: "गैस",
    bp: "बीपी",
    dolo: "डोलो",
    metformin: "मेटफॉर्मिन",
    amlodipine: "एम्लोडिपिन",
    paracetamol: "पैरासिटामोल",
    crocin: "क्रोसिन",
    capsule: "कैप्सूल",
    capsules: "कैप्सूल्स",
    syrup: "सिरप",
    drops: "ड्रॉप्स",
    insulin: "इंसुलिन",
    vitamin: "विटामिन",
    calcium: "कैल्शियम",
    plus: "प्लस",
    mg: "एमजी",
    ml: "एमएल",
  },
  ta: {
    sugar: "சுகர்",
    tablet: "டேப்லெட்",
    tablets: "டேப்லெட்ஸ்",
    gas: "கேஸ்",
    bp: "பிபி",
    dolo: "டோலோ",
    metformin: "மெட்ஃபார்மின்",
    amlodipine: "அம்லோடிபின்",
    paracetamol: "பாராசிட்டமால்",
    crocin: "குரோசின்",
    capsule: "கேப்சூல்",
    capsules: "கேப்சூல்ஸ்",
    syrup: "சிரப்",
    drops: "டிராப்ஸ்",
    insulin: "இன்சுலின்",
    vitamin: "வைட்டமின்",
    calcium: "கால்சியம்",
    plus: "பிளஸ்",
    mg: "எம்ஜி",
    ml: "எம்எல்",
  },
};

const LETTER_PHONETICS: Record<Exclude<LanguageCode, "en">, Record<string, string>> = {
  te: { a: "అ", b: "బ", c: "క", d: "డ", e: "ఎ", f: "ఫ", g: "గ", h: "హ", i: "ఇ", j: "జ", k: "క", l: "ల", m: "మ", n: "న", o: "ఓ", p: "ప", q: "క్వ", r: "ర", s: "స", t: "ట", u: "ఉ", v: "వ", w: "వ", x: "క్స", y: "య", z: "జ" },
  hi: { a: "अ", b: "ब", c: "क", d: "ड", e: "ए", f: "फ", g: "ग", h: "ह", i: "इ", j: "ज", k: "क", l: "ल", m: "म", n: "न", o: "ओ", p: "प", q: "क्व", r: "र", s: "स", t: "ट", u: "उ", v: "व", w: "व", x: "क्स", y: "य", z: "ज़" },
  ta: { a: "அ", b: "ப", c: "க", d: "ட", e: "எ", f: "ப", g: "க", h: "ஹ", i: "இ", j: "ஜ", k: "க", l: "ல", m: "ம", n: "ந", o: "ஓ", p: "ப", q: "க்வ", r: "ர", s: "ச", t: "ட", u: "உ", v: "வ", w: "வ", x: "க்ஸ", y: "ய", z: "ஜ" },
};

/**
 * Convert ASCII medicine names into regional phonetic script so te/hi/ta TTS voices
 * never silently skip English medicine names like "Sugar Tablets" or "Gas Tablet".
 */
export function transliterateMedicineForSpeech(medName: string, language: LanguageCode): string {
  const clean = medName.trim() || "medicine";
  if (language === "en") return clean;

  const dict = MEDICINE_PHONETICS[language];
  const letters = LETTER_PHONETICS[language];

  return clean.replace(/[A-Za-z]+/g, (word) => {
    const lower = word.toLowerCase();
    if (dict[lower]) return dict[lower];
    // Handle numbers+unit suffixes like "500mg" -> "500 ఎంజీ"
    const unitMatch = lower.match(/^([a-z]+)$/);
    if (unitMatch && dict[unitMatch[1]]) return dict[unitMatch[1]];
    return lower
      .split("")
      .map((ch) => letters[ch] ?? ch)
      .join("");
  });
}

export function buildMedicineReminderSpeech(
  medName: string,
  language: LanguageCode,
  scheduledTime?: string | null,
  isFollowUp = false,
  localHour?: number,
  forTts = false,
  includeGreeting = true
): string {
  const baseName = medName.trim() || "medicine";
  const cleanName = forTts ? transliterateMedicineForSpeech(baseName, language) : baseName;
  const cleanTime = (scheduledTime ?? "").trim();

  if (isFollowUp) {
    switch (language) {
      case "te":
        return `మళ్లీ గుర్తు చేస్తున్నాను. మీ ${cleanName} వేసుకునే సమయం వచ్చింది. మీరు మందు వేసుకున్నారా?`;
      case "hi":
        return `मैं फिर से याद दिला रहा हूँ। आपकी ${cleanName} लेने का समय है। क्या आपने दवा ले ली है?`;
      case "ta":
        return `மீண்டும் நினைவூட்டுகிறேன். உங்கள் ${cleanName} எடுத்துக்கொள்ளும் நேரம் வந்துவிட்டது. மருந்தை எடுத்துவிட்டீர்களா?`;
      default:
        return `This is a gentle reminder. It's time for your ${cleanName}. Have you taken it?`;
    }
  }

  const greetingPrefix = includeGreeting ? `${getTimeOfDayGreeting(language, localHour)} ` : "";
  const timeSuffix = cleanTime ? ` (${cleanTime})` : "";
  switch (language) {
    case "te":
      return `${greetingPrefix}ఇప్పుడు మీ ${cleanName}${timeSuffix} వేసుకునే సమయం అయింది. మీరు మందు వేసుకున్నారా?`;
    case "hi":
      return `${greetingPrefix}अब आपकी ${cleanName}${timeSuffix} लेने का समय हो गया है। क्या आपने दवा ले ली है?`;
    case "ta":
      return `${greetingPrefix}இப்போது உங்கள் ${cleanName}${timeSuffix} எடுத்துக்கொள்ளும் நேரம். மருந்தை எடுத்துவிட்டீர்களா?`;
    default:
      return `${greetingPrefix}It's time for your ${cleanName}${timeSuffix}. Have you taken your medicine?`;
  }
}

export function buildCheckinReminderSpeech(language: LanguageCode): string {
  switch (language) {
    case "te":
      return "నమస్కారం. మీరు ఈరోజు క్షేమంగా ఉన్నారా? దయచేసి చెప్పండి.";
    case "hi":
      return "नमस्ते। क्या आप आज ठीक महसूस कर रहे हैं? कृपया बताइए।";
    case "ta":
      return "வணக்கம். நீங்கள் இன்று நலமாக இருக்கிறீர்களா? தயவுசெய்து சொல்லுங்கள்.";
    default:
      return "Hello. Are you feeling okay today? Please tell me.";
  }
}

export function buildNoSpeechRetrySpeech(language: LanguageCode): string {
  switch (language) {
    case "te":
      return "మీరు మాట్లాడాలనుకుంటే మైక్రోఫోన్ దగ్గరగా మాట్లాడండి. మళ్లీ ప్రయత్నించండి.";
    case "hi":
      return "यदि आप जवाब देना चाहते हैं, तो कृपया माइक्रोफ़ोन के पास बोलें। फिर से कोशिश करें।";
    case "ta":
      return "நீங்கள் பதிலளிக்க விரும்பினால், மைக்ரோஃபோனுக்கு அருகில் பேசுங்கள். மீண்டும் முயற்சிக்கவும்.";
    default:
      return "If you would like to respond, please speak near the microphone. Let's try again.";
  }
}
