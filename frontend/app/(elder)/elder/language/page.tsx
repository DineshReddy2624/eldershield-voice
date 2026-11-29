"use client";

import { useRouter } from "next/navigation";
import { Languages } from "lucide-react";
import { BigButton } from "@/components/ui/BigButton";
import { setElderLanguage } from "@/lib/api";
import type { LanguageCode } from "@/lib/api-types";
import { speakLine, unlockAudioContext } from "@/lib/audio";
import { getMessages } from "@/lib/i18n";
import { useElderStore } from "@/lib/store";
import { speakActionFeedback } from "@/lib/voice/actionFeedback";

const LANGUAGES: { code: LanguageCode; label: string }[] = [
  { code: "te", label: "తెలుగు (Telugu)" },
  { code: "hi", label: "हिन्दी (Hindi)" },
  { code: "ta", label: "தமிழ் (Tamil)" },
  { code: "en", label: "English" },
];

export default function ElderLanguagePage() {
  const router = useRouter();
  const elderId = useElderStore((s) => s.elderId);
  const currentLang = useElderStore((s) => s.language);
  const setLanguage = useElderStore((s) => s.setLanguage);
  const unlockAudio = useElderStore((s) => s.unlockAudio);
  const t = getMessages(currentLang);

  async function handleSelect(lang: LanguageCode) {
    unlockAudioContext();
    unlockAudio();
    setLanguage(lang);
    try {
      if (elderId) {
        await setElderLanguage(elderId, lang);
      }
    } catch {
      // Keep local selection even if offline
    }
    await speakActionFeedback("language_updated", lang);
    router.push("/elder");
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col justify-center gap-5 p-6">
      <h1 className="text-[var(--font-elder-title)] font-extrabold">
        {t.chooseLanguage}
      </h1>
      <div className="flex flex-col gap-4">
        {LANGUAGES.map((item) => (
          <BigButton
            key={item.code}
            icon={<Languages className="h-8 w-8" />}
            label={item.label}
            variant={currentLang === item.code ? "primary" : "neutral"}
            onClick={() => handleSelect(item.code)}
          />
        ))}
      </div>
    </main>
  );
}
