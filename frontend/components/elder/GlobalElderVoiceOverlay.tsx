"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { ShieldCheck, X } from "lucide-react";
import { MedicineCard } from "@/components/elder/MedicineCard";
import { BigButton } from "@/components/ui/BigButton";
import { VoiceAssistant } from "@/components/voice/VoiceAssistant";
import {
  getElderCheckinStatus,
  getElderMedicines,
  getElderSchedules,
  reportMedicineDelivery,
  respondElderCheckin,
  respondElderMedicine,
  triggerSos,
  type BackendMedicineItem,
} from "@/lib/api";
import { playReminderChime } from "@/lib/audio";
import { getMessages } from "@/lib/i18n";
import { useElderStore } from "@/lib/store";
import { speakActionFeedback } from "@/lib/voice/actionFeedback";
import { speakText } from "@/lib/voice/speechSynthesis";

type ActivePrompt =
  | {
      kind: "medicine";
      logId: number;
      name: string;
      scheduledTime?: string;
    }
  | {
      kind: "checkin";
      scheduleId: number;
      scheduledTime: string;
    };

function isScheduleTimeReached(hhmm: string): boolean {
  const parts = hhmm.split(":");
  if (parts.length !== 2) return false;
  const h = Number(parts[0]);
  const m = Number(parts[1]);
  if (Number.isNaN(h) || Number.isNaN(m)) return false;
  const now = new Date();
  return now.getHours() > h || (now.getHours() === h && now.getMinutes() >= m);
}

export function GlobalElderVoiceOverlay() {
  const router = useRouter();
  const elderId = useElderStore((s) => s.elderId);
  const language = useElderStore((s) => s.language);
  const demoMode = useElderStore((s) => s.demoMode);
  const elderDeviceToken = useElderStore((s) => s.elderDeviceToken);
  const t = getMessages(language);

  const [activePrompt, setActivePrompt] = useState<ActivePrompt | null>(null);
  const [autoListenKey, setAutoListenKey] = useState(0);
  const [speechNotice, setSpeechNotice] = useState<string | null>(null);
  const promptedLogIdsRef = useRef<Set<number>>(new Set());
  const promptedCheckinDateRef = useRef<string | null>(null);

  function buildLocalizedMedicineReminder(medName: string): string {
    switch (language) {
      case "te":
        return `నమస్కారం. మీ మందు వేసుకునే సమయం అయింది. మీ మందు ${medName}. మీరు మందు వేసుకున్నారా?`;
      case "hi":
        return `नमस्ते। आपकी दवा लेने का समय हो गया है। आपकी दवा ${medName} है। क्या आपने दवा ले ली है?`;
      case "ta":
        return `வணக்கம். உங்கள் மருந்தை எடுத்துக்கொள்ளும் நேரம் வந்துவிட்டது. உங்கள் மருந்து ${medName}. நீங்கள் மருந்தை எடுத்துக்கொண்டீர்களா?`;
      default:
        return `Hello. It is time for your medicine. Your scheduled medicine is ${medName}. Have you taken it?`;
    }
  }

  function buildLocalizedCheckinPrompt(): string {
    switch (language) {
      case "te":
        return "నమస్కారం. మీరు ఈరోజు క్షేమంగా ఉన్నారా?";
      case "hi":
        return "नमस्ते। क्या आप आज ठीक महसूस कर रहे हैं?";
      case "ta":
        return "வணக்கம். நீங்கள் இன்று நலமாக இருக்கிறீர்களா?";
      default:
        return "Hello. Are you feeling okay today?";
    }
  }

  useEffect(() => {
    if ((!elderDeviceToken && !demoMode) || !elderId) {
      setActivePrompt(null);
      return;
    }

    let cancelled = false;

    async function checkDueReminders() {
      try {
        const [meds, scheds, chk] = await Promise.all([
          getElderMedicines(elderId).catch(() => ({ items: [] as BackendMedicineItem[] })),
          getElderSchedules(elderId).catch(() => []),
          getElderCheckinStatus(elderId).catch(() => ({ status: "PENDING" })),
        ]);
        if (cancelled) return;

        for (const m of meds.items) {
          if (m.active_log_id != null && m.today_status === "LATER") {
            promptedLogIdsRef.current.delete(m.active_log_id);
          }
        }

        if (activePrompt) return;

        const dueMed = meds.items.find(
          (m) =>
            m.active_log_id != null &&
            m.today_status === "PENDING" &&
            !promptedLogIdsRef.current.has(m.active_log_id)
        );
        if (dueMed && dueMed.active_log_id != null) {
          const logId = dueMed.active_log_id;
          promptedLogIdsRef.current.add(logId);
          const matchingSched = scheds.find((s) => s.medicine_id === dueMed.id);
          const label = dueMed.dosage_label
            ? `${dueMed.name} (${dueMed.dosage_label})`
            : dueMed.name;

          setActivePrompt({
            kind: "medicine",
            logId,
            name: label,
            scheduledTime: matchingSched?.scheduled_time,
          });
          setSpeechNotice(null);

          reportMedicineDelivery(logId, "delivered_to_active_session").catch(() => {});
          playReminderChime();
          if (typeof navigator !== "undefined" && "vibrate" in navigator) {
            navigator.vibrate([300, 150, 300]);
          }
          if (typeof Notification !== "undefined" && Notification.permission === "granted") {
            new Notification("ElderShield Medicine Reminder", {
              body: `${label} (${matchingSched?.scheduled_time ?? "Now"}) — ${t.medicineQuestion}`,
            });
          } else if (typeof Notification !== "undefined" && Notification.permission === "denied") {
            reportMedicineDelivery(logId, "notification_permission_denied").catch(() => {});
          }

          reportMedicineDelivery(logId, "speech_started").catch(() => {});
          const ttsRes = await speakText(buildLocalizedMedicineReminder(dueMed.name), language);
          if (ttsRes.delivered) {
            reportMedicineDelivery(logId, "speech_completed").catch(() => {});
          } else if (ttsRes.reason === "no_voice_for_language") {
            setSpeechNotice(
              `No native ${language.toUpperCase()} voice pack found on this device. Silent English fallback was prevented.`
            );
          }
          setAutoListenKey((k) => k + 1);
          return;
        }

        if (chk.status === "PENDING") {
          const todayKey = new Date().toISOString().slice(0, 10);
          const dueCheckin = scheds.find(
            (s) => s.kind === "CHECKIN" && s.enabled && isScheduleTimeReached(s.scheduled_time)
          );
          if (dueCheckin && promptedCheckinDateRef.current !== todayKey) {
            promptedCheckinDateRef.current = todayKey;
            setActivePrompt({
              kind: "checkin",
              scheduleId: dueCheckin.id,
              scheduledTime: dueCheckin.scheduled_time,
            });
            setSpeechNotice(null);
            playReminderChime();
            if (typeof Notification !== "undefined" && Notification.permission === "granted") {
              new Notification("ElderShield Daily Check-in", {
                body: t.checkinQuestion,
              });
            }
            const ttsRes = await speakText(buildLocalizedCheckinPrompt(), language);
            if (!ttsRes.delivered && ttsRes.reason === "no_voice_for_language") {
              setSpeechNotice(
                `No native ${language.toUpperCase()} voice pack found on this device. Silent English fallback was prevented.`
              );
            }
            setAutoListenKey((k) => k + 1);
          }
        }
      } catch {
        // Ignore transient network failures
      }
    }

    checkDueReminders();
    const timer = setInterval(checkDueReminders, 3000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [elderId, elderDeviceToken, demoMode, language, activePrompt]);

  if (!activePrompt) return null;

  const elderNumericId = Number(elderId.replace(/\D/g, "") || "1");

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="ElderShield Reminder"
      className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-black/70 p-4"
    >
      <div className="flex w-full max-w-xl flex-col gap-4 rounded-3xl border-4 border-[var(--color-primary)] bg-[var(--color-surface)] p-5 shadow-2xl">
        <div className="flex items-center justify-between">
          <span className="rounded-full bg-[var(--color-primary)] px-3 py-1 text-xs font-extrabold uppercase tracking-wide text-white">
            {activePrompt.kind === "medicine" ? "Medicine Reminder" : "Daily Safety Check-in"}
          </span>
          <button
            type="button"
            aria-label="Close reminder overlay"
            onClick={() => setActivePrompt(null)}
            className="rounded-full border border-[var(--color-border)] p-1.5"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {speechNotice && (
          <p className="rounded-xl bg-[var(--color-warn-bg)] p-3 text-xs font-bold text-[var(--color-warn)]">
            {speechNotice}
          </p>
        )}

        {activePrompt.kind === "medicine" ? (
          <MedicineCard
            question={t.medicineQuestion}
            label={activePrompt.name}
            scheduledTime={activePrompt.scheduledTime}
            takenText={t.taken}
            laterText={t.later}
            onSpeak={() => {
              speakText(buildLocalizedMedicineReminder(activePrompt.name), language).then(() => {
                setAutoListenKey((k) => k + 1);
              });
            }}
            onHelp={async () => {
              await speakActionFeedback("sos", language);
              await triggerSos(elderId, demoMode).catch(() => {});
              setActivePrompt(null);
              router.push("/elder");
            }}
            onTaken={async () => {
              await respondElderMedicine(activePrompt.logId, "TAKEN", "touch").catch(() => {});
              setActivePrompt(null);
              await speakActionFeedback("medicine_taken", language);
            }}
            onLater={async () => {
              await respondElderMedicine(activePrompt.logId, "LATER", "touch").catch(() => {});
              setActivePrompt(null);
              await speakActionFeedback("medicine_later", language);
            }}
          />
        ) : (
          <div className="flex flex-col gap-4 rounded-3xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] p-5">
            <p className="text-lg font-semibold text-[var(--color-text-muted)]">
              {t.checkinQuestion} ({activePrompt.scheduledTime})
            </p>
            <BigButton
              icon={<ShieldCheck className="h-9 w-9" />}
              label={t.safe}
              variant="safe"
              onClick={async () => {
                await respondElderCheckin(elderId).catch(() => {});
                setActivePrompt(null);
                await speakActionFeedback("safe", language);
              }}
            />
          </div>
        )}

        <VoiceAssistant
          elderNumericId={elderNumericId}
          autoListenKey={autoListenKey}
          onActionCompleted={(res) => {
            if (res.intent === "TAKEN" || res.intent === "LATER" || res.intent === "SAFE") {
              setActivePrompt(null);
            }
          }}
        />
      </div>
    </div>
  );
}
