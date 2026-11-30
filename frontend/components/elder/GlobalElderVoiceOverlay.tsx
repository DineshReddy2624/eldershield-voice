"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { ShieldCheck, Volume2, X } from "lucide-react";
import { MedicineCard } from "@/components/elder/MedicineCard";
import { BigButton } from "@/components/ui/BigButton";
import { VoiceAssistant } from "@/components/voice/VoiceAssistant";
import {
  fetchElderDeviceSession,
  getElderCheckinStatus,
  getElderMedicines,
  getElderSchedules,
  postVoiceDiagnostic,
  reportMedicineDelivery,
  respondElderCheckin,
  respondElderMedicine,
  triggerSos,
  type BackendMedicineItem,
} from "@/lib/api";
import { playReminderChime } from "@/lib/audio";
import { getMessages } from "@/lib/i18n";
import { useElderStore } from "@/lib/store";
import { useIncidentStream } from "@/lib/useIncidentStream";
import { speakActionFeedback } from "@/lib/voice/actionFeedback";
import {
  buildCheckinReminderSpeech,
  buildMedicineReminderSpeech,
  transliterateMedicineForSpeech,
} from "@/lib/voice/reminderPrompts";
import { speakText } from "@/lib/voice/speechSynthesis";

type ActivePrompt =
  | {
      kind: "medicine";
      logId: number;
      scheduleId?: number;
      name: string;
      rawName: string;
      scheduledTime?: string;
      attemptCount: number;
      spokenText: string;
      ttsText: string;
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

function buildNotTakenConfirmation(medName: string, language: "te" | "hi" | "ta" | "en"): string {
  const cleanName = transliterateMedicineForSpeech(medName, language);
  switch (language) {
    case "te":
      return `సరే, మీ ${cleanName} కోసం 10 నిమిషాల తర్వాత మళ్లీ గుర్తు చేస్తాను.`;
    case "hi":
      return `ठीक है, मैं आपको आपकी ${cleanName} की याद 10 मिनट बाद फिर दिलाऊँगा।`;
    case "ta":
      return `சரி, உங்கள் ${cleanName} பற்றி 10 நிமிடங்களுக்குப் பிறகு மீண்டும் நினைவூட்டுகிறேன்.`;
    default:
      return `Okay, I'll remind you about your ${cleanName} again in 10 minutes.`;
  }
}

export function GlobalElderVoiceOverlay() {
  const router = useRouter();
  const elderId = useElderStore((s) => s.elderId);
  const language = useElderStore((s) => s.language);
  const paired = useElderStore((s) => s.paired);
  const demoMode = useElderStore((s) => s.demoMode);
  const elderDeviceToken = useElderStore((s) => s.deviceToken);
  const setElder = useElderStore((s) => s.setElder);
  const t = getMessages(language);

  const [activePrompt, setActivePrompt] = useState<ActivePrompt | null>(null);
  const [autoListenKey, setAutoListenKey] = useState(0);
  const [speechNotice, setSpeechNotice] = useState<string | null>(null);
  const [autoplayBlocked, setAutoplayBlocked] = useState(false);
  const [actionBusy, setActionBusy] = useState(false);

  const promptedAttemptsRef = useRef<Set<string>>(new Set());
  const promptQueueRef = useRef<ActivePrompt[]>([]);
  const promptedCheckinDateRef = useRef<string | null>(null);
  const greetedSessionRef = useRef<boolean>(false);
  const activePromptRef = useRef<ActivePrompt | null>(null);
  activePromptRef.current = activePrompt;

  useEffect(() => {
    if (paired && elderId) return;
    fetchElderDeviceSession()
      .then((sess) => {
        if (sess?.elder_id) {
          setElder(String(sess.elder_id), sess.elder_name, sess.language, true);
        }
      })
      .catch(() => {});
  }, [paired, elderId, setElder]);

  const isElderActive = Boolean((paired || elderDeviceToken || demoMode) && elderId);
  const { data: streamSnapshot, lastEventAt } = useIncidentStream(elderId, isElderActive);

  const presentMedicinePrompt = useCallback(
    async (prompt: Extract<ActivePrompt, { kind: "medicine" }>) => {
      setActivePrompt(prompt);
      setSpeechNotice(null);
      setAutoplayBlocked(false);
      setActionBusy(false);

      reportMedicineDelivery(prompt.logId, "delivered_to_active_session").catch(() => {});
      reportMedicineDelivery(prompt.logId, "displayed").catch(() => {});
      playReminderChime();
      if (typeof navigator !== "undefined" && "vibrate" in navigator) {
        navigator.vibrate([300, 150, 300]);
      }

      const notifPerm =
        typeof Notification !== "undefined" ? Notification.permission : "unsupported";
      let notifAttempted = false;
      if (typeof Notification !== "undefined" && Notification.permission === "granted") {
        notifAttempted = true;
        new Notification("ElderShield Medicine Reminder", {
          body: `${prompt.name} (${prompt.scheduledTime ?? "Now"}) — ${prompt.spokenText}`,
        });
      } else if (typeof Notification !== "undefined" && Notification.permission === "denied") {
        reportMedicineDelivery(prompt.logId, "notification_permission_denied").catch(() => {});
      }

      reportMedicineDelivery(prompt.logId, "speech_started").catch(() => {});
      const ttsRes = await speakText(prompt.ttsText, language, "normal", {
        playbackId: `med-reminder-${prompt.logId}-att-${prompt.attemptCount}-${language}`,
      });
      if (ttsRes.delivered) {
        reportMedicineDelivery(prompt.logId, "speech_completed").catch(() => {});
      } else if (ttsRes.reason === "no_voice_for_language") {
        setSpeechNotice(
          `No native ${language.toUpperCase()} voice pack found on this device. Silent English fallback was prevented.`
        );
      } else if (ttsRes.reason === "playback_blocked") {
        setAutoplayBlocked(true);
        setSpeechNotice("Tap Speak Reminder to hear this reminder aloud (browser blocked autoplay).");
      }

      const numericElder = Number(elderId.replace(/\D/g, "") || "1");
      postVoiceDiagnostic({
        elder_id: numericElder,
        language,
        reminder_id: `med-${prompt.logId}-att-${prompt.attemptCount}`,
        schedule_id: prompt.scheduleId,
        reminder_triggered: true,
        reminder_triggered_at: new Date().toISOString(),
        popup_displayed: true,
        notification_permission: notifPerm,
        notification_attempted: notifAttempted,
        tts_provider: ttsRes.provider ?? ttsRes.voiceName,
        tts_playback_started: Boolean(ttsRes.delivered),
        tts_error: ttsRes.delivered ? undefined : ttsRes.reason,
        response_language: language,
      });

      setAutoListenKey((k) => k + 1);
    },
    [elderId, language]
  );

  const advanceQueueOrClose = useCallback(() => {
    const next = promptQueueRef.current.shift() ?? null;
    if (!next) {
      greetedSessionRef.current = false;
      setActivePrompt(null);
      return;
    }
    if (next.kind === "medicine") {
      presentMedicinePrompt(next);
    } else {
      setActivePrompt(next);
    }
  }, [presentMedicinePrompt]);

  const checkDueReminders = useCallback(async () => {
    if (!isElderActive) {
      setActivePrompt(null);
      return;
    }

    try {
      const [meds, scheds, chk] = await Promise.all([
        getElderMedicines(elderId).catch(() => ({ items: [] as BackendMedicineItem[] })),
        getElderSchedules(elderId).catch(() => []),
        getElderCheckinStatus(elderId).catch(() => ({ status: "PENDING" })),
      ]);

      // If the currently displayed medicine log was closed/missed/taken on the backend, clear it
      const current = activePromptRef.current;
      if (current && current.kind === "medicine") {
        const currentMed = meds.items.find((m) => m.active_log_id === current.logId);
        if (
          !currentMed ||
          currentMed.today_status === "TAKEN" ||
          currentMed.today_status === "MISSED_UNCONFIRMED" ||
          currentMed.delivery_status === "not_taken" ||
          currentMed.delivery_status === "cancelled_by_adult"
        ) {
          advanceQueueOrClose();
        }
      }

      // Collect all due PENDING medicine logs not yet prompted for this attempt
      const dueMeds = meds.items.filter(
        (m) =>
          m.active_log_id != null &&
          m.today_status === "PENDING" &&
          m.delivery_status !== "not_taken"
      );

      for (const dueMed of dueMeds) {
        const logId = dueMed.active_log_id!;
        const attemptCount = dueMed.attempt_count ?? 1;
        const attemptKey = `${logId}:${attemptCount}`;
        if (promptedAttemptsRef.current.has(attemptKey)) continue;

        promptedAttemptsRef.current.add(attemptKey);
        const matchingSched = scheds.find(
          (s) => s.kind === "MEDICINE" && s.active_log_id === logId
        ) ?? scheds.find((s) => s.kind === "MEDICINE" && s.medicine_id === dueMed.id);

        const label = dueMed.dosage_label
          ? `${dueMed.name} (${dueMed.dosage_label})`
          : dueMed.name;
        const includeGreeting = !greetedSessionRef.current;
        greetedSessionRef.current = true;
        const spokenText = buildMedicineReminderSpeech(
          dueMed.name,
          language,
          matchingSched?.scheduled_time,
          attemptCount > 1,
          undefined,
          false,
          includeGreeting
        );
        const ttsText = buildMedicineReminderSpeech(
          dueMed.name,
          language,
          matchingSched?.scheduled_time,
          attemptCount > 1,
          undefined,
          true,
          includeGreeting
        );

        const promptObj: Extract<ActivePrompt, { kind: "medicine" }> = {
          kind: "medicine",
          logId,
          scheduleId: matchingSched?.id,
          name: label,
          rawName: dueMed.name,
          scheduledTime: matchingSched?.scheduled_time,
          attemptCount,
          spokenText,
          ttsText,
        };

        if (!activePromptRef.current) {
          await presentMedicinePrompt(promptObj);
          return;
        }
        promptQueueRef.current.push(promptObj);
      }

      if (!activePromptRef.current && chk.status === "PENDING") {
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
          const ttsRes = await speakText(buildCheckinReminderSpeech(language), language);
          if (!ttsRes.delivered && ttsRes.reason === "no_voice_for_language") {
            setSpeechNotice(
              `No native ${language.toUpperCase()} voice pack found on this device. Silent English fallback was prevented.`
            );
          } else if (!ttsRes.delivered && ttsRes.reason === "playback_blocked") {
            setAutoplayBlocked(true);
            setSpeechNotice("Tap Speak Reminder to hear this check-in aloud.");
          }
          setAutoListenKey((k) => k + 1);
        }
      }
    } catch {
      // Ignore transient network failures
    }
  }, [advanceQueueOrClose, elderId, isElderActive, language, presentMedicinePrompt, t.checkinQuestion]);

  useEffect(() => {
    checkDueReminders();
  }, [checkDueReminders, streamSnapshot, lastEventAt]);

  useEffect(() => {
    if (!isElderActive) {
      setActivePrompt(null);
      return;
    }
    const timer = setInterval(checkDueReminders, 3000);
    return () => clearInterval(timer);
  }, [checkDueReminders, isElderActive]);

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
            onClick={() => advanceQueueOrClose()}
            className="rounded-full border border-[var(--color-border)] p-1.5"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {speechNotice && (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-[var(--color-warn-bg)] p-3 text-xs font-bold text-[var(--color-warn)]">
            <span>{speechNotice}</span>
            {autoplayBlocked && activePrompt.kind === "medicine" && (
              <button
                type="button"
                onClick={() => {
                  setAutoplayBlocked(false);
                  setSpeechNotice(null);
                  speakText(activePrompt.ttsText, language).then((res) => {
                    if (res.delivered) {
                      reportMedicineDelivery(activePrompt.logId, "speech_completed").catch(() => {});
                    }
                    setAutoListenKey((k) => k + 1);
                  });
                }}
                className="inline-flex items-center gap-1 rounded-lg bg-[var(--color-primary)] px-3 py-1.5 text-white"
              >
                <Volume2 className="h-4 w-4" aria-hidden="true" />
                Speak Reminder
              </button>
            )}
          </div>
        )}

        {activePrompt.kind === "medicine" ? (
          <MedicineCard
            question={t.medicineQuestion}
            label={activePrompt.name}
            scheduledTime={activePrompt.scheduledTime}
            attemptCount={activePrompt.attemptCount}
            spokenText={activePrompt.spokenText}
            takenText={t.taken}
            laterText={
              language === "te"
                ? "వేసుకోలేదు"
                : language === "hi"
                  ? "नहीं ली"
                  : language === "ta"
                    ? "எடுக்கவில்லை"
                    : "NOT TAKEN"
            }
            busy={actionBusy}
            onSpeak={() => {
              setAutoplayBlocked(false);
              setSpeechNotice(null);
              speakText(activePrompt.ttsText, language).then((res) => {
                if (res.delivered) {
                  reportMedicineDelivery(activePrompt.logId, "speech_completed").catch(() => {});
                }
                setAutoListenKey((k) => k + 1);
              });
            }}
            onHelp={async () => {
              if (actionBusy) return;
              setActionBusy(true);
              await speakActionFeedback("sos", language);
              await triggerSos(elderId, demoMode).catch(() => {});
              setActivePrompt(null);
              router.push("/elder");
            }}
            onTaken={async () => {
              if (actionBusy) return;
              setActionBusy(true);
              await respondElderMedicine(activePrompt.logId, "TAKEN", "touch").catch(() => {});
              await speakActionFeedback("medicine_taken", language);
              advanceQueueOrClose();
            }}
            onLater={async () => {
              if (actionBusy) return;
              setActionBusy(true);
              const medRawName = activePrompt.rawName;
              await respondElderMedicine(activePrompt.logId, "NOT_TAKEN", "touch").catch(() => {});
              await speakText(buildNotTakenConfirmation(medRawName, language), language);
              advanceQueueOrClose();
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
                advanceQueueOrClose();
                await speakActionFeedback("safe", language);
              }}
            />
          </div>
        )}

        <VoiceAssistant
          elderNumericId={elderNumericId}
          autoListenKey={autoListenKey}
          activeMedicineLogId={activePrompt.kind === "medicine" ? activePrompt.logId : undefined}
          activeScheduleId={activePrompt.scheduleId}
          activeQuestion={activePrompt.kind === "medicine" ? "MEDICINE_PROMPT" : "CHECKIN_PROMPT"}
          onActionCompleted={(res) => {
            if (
              res.intent === "TAKEN" ||
              res.intent === "NOT_TAKEN" ||
              res.intent === "LATER" ||
              res.intent === "SAFE"
            ) {
              if (!res.requires_confirmation || res.intent === "NOT_TAKEN") {
                advanceQueueOrClose();
              }
            }
          }}
        />
      </div>
    </div>
  );
}
