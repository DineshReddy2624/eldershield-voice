"use client";

import { useEffect, useState } from "react";
import { getElderMedicines, respondElderMedicine, triggerSos, type BackendMedicineItem } from "@/lib/api";
import { MedicineCard } from "@/components/elder/MedicineCard";
import { VoiceAssistant } from "@/components/voice/VoiceAssistant";
import { getMessages } from "@/lib/i18n";
import { useElderStore } from "@/lib/store";
import { speakActionFeedback } from "@/lib/voice/actionFeedback";
import { buildMedicineReminderSpeech } from "@/lib/voice/reminderPrompts";
import { speakText } from "@/lib/voice/speechSynthesis";

export default function ElderMedicinePage() {
  const elderId = useElderStore((s) => s.elderId);
  const language = useElderStore((s) => s.language);
  const demoMode = useElderStore((s) => s.demoMode);
  const elderDeviceToken = useElderStore((s) => s.deviceToken);
  const t = getMessages(language);

  const [medicines, setMedicines] = useState<BackendMedicineItem[]>([]);
  const [autoListenKey, setAutoListenKey] = useState(0);

  const loadMedicines = () => {
    if ((!elderDeviceToken && !demoMode) || !elderId) return;
    getElderMedicines(elderId)
      .then((res) => setMedicines(res.items))
      .catch(() => {});
  };

  useEffect(() => {
    loadMedicines();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [elderId, elderDeviceToken, demoMode]);

  const elderNumericId = Number((elderId || "1").replace(/\D/g, "") || "1");
  const pendingMed = medicines.find(
    (m) => m.active_log_id != null && (m.today_status === "PENDING" || m.today_status === "LATER")
  );

  return (
    <main className="mx-auto flex min-h-screen max-w-2xl flex-col gap-5 px-4 py-6">
      <h1 className="text-3xl font-extrabold">{t.medicineQuestion}</h1>

      {pendingMed && pendingMed.active_log_id != null ? (
        <MedicineCard
          question={t.medicineQuestion}
          label={pendingMed.dosage_label ? `${pendingMed.name} (${pendingMed.dosage_label})` : pendingMed.name}
          takenText={t.taken}
          laterText={t.later}
          onSpeak={() => {
            speakText(buildMedicineReminderSpeech(pendingMed.name, language), language).then(() => {
              setAutoListenKey((k) => k + 1);
            });
          }}
          onHelp={async () => {
            await speakActionFeedback("sos", language);
            await triggerSos(elderId, demoMode).catch(() => {});
          }}
          onTaken={async () => {
            await respondElderMedicine(pendingMed.active_log_id!, "TAKEN", "touch");
            await speakActionFeedback("medicine_taken", language);
            loadMedicines();
          }}
          onLater={async () => {
            await respondElderMedicine(pendingMed.active_log_id!, "LATER", "touch");
            await speakActionFeedback("medicine_later", language);
            loadMedicines();
          }}
        />
      ) : (
        <div className="rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] p-5 text-xl font-bold">
          {medicines.length === 0
            ? "No medicines scheduled."
            : "All scheduled medicines for now are handled."}
        </div>
      )}

      <VoiceAssistant
        elderNumericId={elderNumericId}
        autoListenKey={autoListenKey}
        activeMedicineLogId={pendingMed?.active_log_id ?? undefined}
        activeQuestion={pendingMed ? "MEDICINE_PROMPT" : undefined}
        onActionCompleted={() => loadMedicines()}
      />
    </main>
  );
}
