"use client";

import { useState } from "react";
import { ShieldCheck, AlertTriangle } from "lucide-react";
import { respondElderCheckin } from "@/lib/api";
import { BigButton } from "@/components/ui/BigButton";
import { VoiceAssistant } from "@/components/voice/VoiceAssistant";
import { getMessages } from "@/lib/i18n";
import { useElderStore } from "@/lib/store";
import { speakActionFeedback } from "@/lib/voice/actionFeedback";

export default function ElderCheckinPage() {
  const elderId = useElderStore((s) => s.elderId);
  const language = useElderStore((s) => s.language);
  const t = getMessages(language);
  const [saved, setSaved] = useState(false);
  const [helpNotified, setHelpNotified] = useState(false);
  const [busy, setBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const elderNumericId = Number((elderId || "1").replace(/\D/g, "") || "1");

  return (
    <main className="mx-auto flex min-h-screen max-w-2xl flex-col gap-5 px-4 py-6">
      <h1 className="text-3xl font-extrabold">{t.checkinQuestion}</h1>

      <BigButton
        icon={<ShieldCheck className="h-9 w-9" />}
        label={busy ? "Saving..." : t.safe}
        variant="safe"
        disabled={busy}
        onClick={async () => {
          setBusy(true);
          setErrorMsg(null);
          try {
            await respondElderCheckin(elderId);
            setSaved(true);
            setHelpNotified(false);
            await speakActionFeedback("safe", language);
          } catch (err) {
            setSaved(false);
            setErrorMsg((err as Error).message || "Could not save check-in.");
          } finally {
            setBusy(false);
          }
        }}
      />

      {errorMsg && (
        <p className="rounded-2xl bg-[var(--color-warn-bg)] p-4 text-lg font-bold text-[var(--color-warn)]">
          {errorMsg}
        </p>
      )}

      {saved && (
        <p className="rounded-2xl bg-[var(--color-safe-bg)] p-4 text-xl font-extrabold text-[var(--color-safe)]">
          {t.confirmed}
        </p>
      )}

      {helpNotified && (
        <p className="flex items-center gap-2 rounded-2xl bg-[var(--color-danger)] p-4 text-xl font-extrabold text-white">
          <AlertTriangle className="h-6 w-6 shrink-0" aria-hidden="true" />
          <span>Family notified for assistance.</span>
        </p>
      )}

      <VoiceAssistant
        elderNumericId={elderNumericId}
        activeQuestion="CHECKIN_PROMPT"
        onActionCompleted={(res) => {
          if (res.intent === "SAFE") {
            setSaved(true);
            setHelpNotified(false);
          } else if (res.intent === "NEED_HELP" || res.intent === "SOS") {
            setSaved(false);
            setHelpNotified(true);
          }
        }}
      />
    </main>
  );
}
