import type { LanguageCode } from "@/lib/api-types";

export const ELDER_SAFE_BACK_MAP: Record<string, string> = {
  "/elder": "/elder",
  "/elder/medicine": "/elder",
  "/elder/checkin": "/elder",
  "/elder/language": "/elder",
  "/elder/pair": "/elder",
  "/elder/diagnostics": "/elder",
};

/**
 * Resolve a safe Elder Portal back route without relying on window.history.back()
 * and without ever navigating to Adult Dashboard or clearing pairing state.
 */
export function resolveSafeElderBackRoute(pathname: string): string {
  const normalized = pathname.replace(/\/+$/, "") || "/elder";
  return ELDER_SAFE_BACK_MAP[normalized] ?? "/elder";
}

export function getElderNavLabels(language: LanguageCode): {
  back: string;
  home: string;
  enableAlerts: string;
  alertsOn: string;
  alertsBlocked: string;
  backSpoken: string;
  homeSpoken: string;
} {
  switch (language) {
    case "te":
      return {
        back: "వెనక్కి",
        home: "హోమ్",
        enableAlerts: "నోటిఫికేషన్లు ఆన్",
        alertsOn: "అలర్ట్‌లు ఆన్",
        alertsBlocked: "అలర్ట్‌లు బ్లాక్",
        backSpoken: "వెనక్కి వెళ్తున్నాను.",
        homeSpoken: "హోమ్ స్క్రీన్‌కు వెళ్తున్నాను.",
      };
    case "hi":
      return {
        back: "वापस",
        home: "होम",
        enableAlerts: "अलर्ट चालू करें",
        alertsOn: "अलर्ट चालू",
        alertsBlocked: "अलर्ट बंद",
        backSpoken: "वापस जा रहे हैं।",
        homeSpoken: "होम स्क्रीन पर जा रहे हैं।",
      };
    case "ta":
      return {
        back: "பின்னால்",
        home: "முகப்பு",
        enableAlerts: "அறிவிப்பு இயக்கு",
        alertsOn: "அறிவிப்பு ஆன்",
        alertsBlocked: "அறிவிப்பு தடை",
        backSpoken: "பின்னால் செல்கிறோம்.",
        homeSpoken: "முகப்பு திரைக்கு செல்கிறோம்.",
      };
    default:
      return {
        back: "Back",
        home: "Home",
        enableAlerts: "Enable Alerts",
        alertsOn: "Alerts On",
        alertsBlocked: "Alerts Blocked",
        backSpoken: "Going back.",
        homeSpoken: "Going to Elder Home.",
      };
  }
}
