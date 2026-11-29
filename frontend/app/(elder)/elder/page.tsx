"use client";

import Link from "next/link";
import { useEffect, useReducer, useRef, useState } from "react";
import {
  Check,
  Languages,
  Mic,
  MicOff,
  PhoneCall,
  Pill,
  Play,
  RotateCcw,
  ShieldCheck,
} from "lucide-react";
import { Countdown } from "@/components/elder/Countdown";
import { MedicineCard } from "@/components/elder/MedicineCard";
import { SosButton } from "@/components/elder/SosButton";
import { StateBanner } from "@/components/elder/StateBanner";
import { VoiceAssistant } from "@/components/voice/VoiceAssistant";
import { BigButton } from "@/components/ui/BigButton";
import {
  cancelSos,
  getElderCheckinStatus,
  getElderDeviceMe,
  getElderMedicines,
  getElderSchedules,
  reportMedicineDelivery,
  respondElderCheckin,
  respondElderMedicine,
  triggerSos,
  type BackendMedicineItem,
  type BackendScheduleItem,
} from "@/lib/api";
import {
  playReminderChime,
  requestWakeLock,
  speakLine,
  startVoiceRecording,
  stopSpeaking,
  unlockAudioContext,
  type RecorderHandle,
} from "@/lib/audio";
import { speakText } from "@/lib/voice/speechSynthesis";
import { elderReducer, initialElderContext } from "@/lib/elderMachine";
import { getMessages } from "@/lib/i18n";
import { useElderStore } from "@/lib/store";
import { useIncidentStream } from "@/lib/useIncidentStream";

export default function ElderMainPage() {
  const elderId = useElderStore((s) => s.elderId);
  const language = useElderStore((s) => s.language);
  const audioUnlocked = useElderStore((s) => s.audioUnlocked);
  const micPermission = useElderStore((s) => s.micPermission);
  const demoMode = useElderStore((s) => s.demoMode);
  const setDemoMode = useElderStore((s) => s.setDemoMode);
  const elderDeviceToken = useElderStore((s) => s.elderDeviceToken);
  const clearElderDeviceSession = useElderStore((s) => s.clearElderDeviceSession);
  const setElder = useElderStore((s) => s.setElder);
  const unlockAudio = useElderStore((s) => s.unlockAudio);
  const setMicPermission = useElderStore((s) => s.setMicPermission);

  const [ctx, dispatch] = useReducer(elderReducer, {
    ...initialElderContext,
    language,
  });
  const t = getMessages(language);

  const [realMedicines, setRealMedicines] = useState<BackendMedicineItem[]>([]);
  const [realSchedules, setRealSchedules] = useState<BackendScheduleItem[]>([]);
  const [checkinStatus, setCheckinStatus] = useState<string>("PENDING");
  const [activeMedicineLogId, setActiveMedicineLogId] = useState<number | null>(null);
  const [activeScheduledTime, setActiveScheduledTime] = useState<string | undefined>(undefined);
  const [autoListenKey, setAutoListenKey] = useState(0);
  const [notifDenied, setNotifDenied] = useState(false);
  const promptedLogIdsRef = useRef<Set<number>>(new Set());
  const promptedCheckinDateRef = useRef<string | null>(null);

  function isScheduleTimeReached(hhmm: string): boolean {
    const parts = hhmm.split(":");
    if (parts.length !== 2) return false;
    const h = Number(parts[0]);
    const m = Number(parts[1]);
    if (Number.isNaN(h) || Number.isNaN(m)) return false;
    const now = new Date();
    return now.getHours() > h || (now.getHours() === h && now.getMinutes() >= m);
  }

  function buildLocalizedMedicineReminder(medName: string): string {
    switch (language) {
      case "te":
        return `నమస్కారం. మీ మందు వేసుకునే సమయం అయింది. మీ మందు ${medName}. మీరు మందు వేసుకున్నారా?`;
      case "hi":
        return `नमस्ते। आपकी दवा लेने का समय हो गया है। आपकी दवा ${medName} है। क्या आपने दवा ले ली है?`;
      case "ta":
        return `வணக்கம். உங்கள் மருந்தை எடுத்துக்கொள்ளும் நேரம் வந்துவிட்டது. உங்கள் மருந்து ${medName}. நீங்கள் மருந்தை எடுத்துக்கொண்டீர்களா?`;
      default:
        return `Hello. It is time for your scheduled medicine. Your medicine is ${medName}. Have you taken your medicine?`;
    }
  }

  useEffect(() => {
    if (!elderDeviceToken) return;
    getElderDeviceMe()
      .then((res) => {
        setElder(String(res.elder.id), res.elder.display_name);
      })
      .catch(() => {
        clearElderDeviceSession();
      });
  }, [elderDeviceToken, setElder, clearElderDeviceSession]);

  const refreshElderScheduleData = async () => {
    if ((!elderDeviceToken && !demoMode) || !elderId) {
      return;
    }
    try {
      const [meds, scheds, chk] = await Promise.all([
        getElderMedicines(elderId).catch(() => ({ items: [] })),
        getElderSchedules(elderId).catch(() => []),
        getElderCheckinStatus(elderId).catch(() => ({ status: "PENDING" })),
      ]);
      setRealMedicines(meds.items);
      setRealSchedules(scheds);
      setCheckinStatus(chk.status);

      // Allow re-prompting if a LATER log transitions back to PENDING after 10 minutes
      for (const m of meds.items) {
        if (m.active_log_id != null && m.today_status === "LATER") {
          promptedLogIdsRef.current.delete(m.active_log_id);
        }
      }

      // Automatically notify & prompt when a scheduled medicine becomes due (PENDING with active_log_id)
      const dueMed = meds.items.find(
        (m) =>
          m.active_log_id != null &&
          m.today_status === "PENDING" &&
          !promptedLogIdsRef.current.has(m.active_log_id)
      );
      if (
        dueMed &&
        dueMed.active_log_id != null &&
        (ctx.state === "idle" || ctx.state === "confirmed")
      ) {
        const logId = dueMed.active_log_id;
        promptedLogIdsRef.current.add(logId);
        setActiveMedicineLogId(logId);
        const matchingSched = scheds.find((s) => s.medicine_id === dueMed.id);
        setActiveScheduledTime(matchingSched?.scheduled_time);

        dispatch({
          type: "SHOW_MEDICINE",
          scheduleId: String(logId),
          label: dueMed.dosage_label
            ? `${dueMed.name} (${dueMed.dosage_label})`
            : dueMed.name,
        });

        reportMedicineDelivery(logId, "delivered_to_active_session").catch(() => {});
        playReminderChime();
        if (typeof navigator !== "undefined" && "vibrate" in navigator) {
          navigator.vibrate([300, 150, 300]);
        }
        if (typeof Notification !== "undefined") {
          if (Notification.permission === "granted") {
            setNotifDenied(false);
            new Notification("ElderShield Medicine Reminder", {
              body: `${dueMed.name} (${matchingSched?.scheduled_time ?? "Now"}) — ${t.medicineQuestion}`,
            });
          } else if (Notification.permission === "denied") {
            setNotifDenied(true);
            reportMedicineDelivery(logId, "notification_permission_denied").catch(() => {});
          }
        }

        const spokenPrompt = buildLocalizedMedicineReminder(dueMed.name);
        reportMedicineDelivery(logId, "speech_started").catch(() => {});
        speakText(spokenPrompt, language).then(() => {
          reportMedicineDelivery(logId, "speech_completed").catch(() => {});
          setAutoListenKey((k) => k + 1);
        });
      } else if (
        chk.status === "PENDING" &&
        (ctx.state === "idle" || ctx.state === "confirmed")
      ) {
        const todayKey = new Date().toISOString().slice(0, 10);
        const dueCheckin = scheds.find(
          (s) => s.kind === "CHECKIN" && s.enabled && isScheduleTimeReached(s.scheduled_time)
        );
        if (dueCheckin && promptedCheckinDateRef.current !== todayKey) {
          promptedCheckinDateRef.current = todayKey;
          dispatch({
            type: "SHOW_CHECKIN",
            scheduleId: String(dueCheckin.id),
            label: t.checkinQuestion,
          });
          playReminderChime();
          if (typeof Notification !== "undefined" && Notification.permission === "granted") {
            new Notification("ElderShield Daily Check-in", {
              body: t.checkinQuestion,
            });
          }
          speakText(t.checkinQuestion, language).then(() => {
            setAutoListenKey((k) => k + 1);
          });
        }
      }
    } catch {
      // Ignore offline/transient errors
    }
  };

  useEffect(() => {
    refreshElderScheduleData();
    const timer = setInterval(refreshElderScheduleData, 3000);
    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [elderId, elderDeviceToken, demoMode, ctx.state, language]);

  const recorderRef = useRef<RecorderHandle | null>(null);
  const sosSentRef = useRef(false);

  useEffect(() => {
    dispatch({ type: "SET_LANGUAGE", language });
  }, [language]);

  // Keep screen awake on the elder screen
  useEffect(() => {
    if (!audioUnlocked) return;
    let release = () => {};
    requestWakeLock().then((fn) => {
      release = fn;
    });
    return () => release();
  }, [audioUnlocked]);

  // Detect offline/online transitions so Call 112 is always immediately reachable
  useEffect(() => {
    const handleOffline = () => {
      dispatch({ type: "NETWORK_ERROR", message: t.sosFailed });
    };
    const handleOnline = () => {
      dispatch({ type: "RESET_TO_IDLE" });
    };

    if (typeof navigator !== "undefined" && !navigator.onLine) {
      handleOffline();
    }
    window.addEventListener("offline", handleOffline);
    window.addEventListener("online", handleOnline);
    return () => {
      window.removeEventListener("offline", handleOffline);
      window.removeEventListener("online", handleOnline);
    };
  }, [t.sosFailed]);

  // Countdown timer for SOS
  useEffect(() => {
    if (ctx.state !== "sos_countdown") {
      sosSentRef.current = false;
      return;
    }

    if (ctx.countdown > 0) {
      speakLine(String(ctx.countdown), null, language);
      const timer = setTimeout(() => {
        dispatch({ type: "TICK_COUNTDOWN" });
      }, 1000);
      return () => clearTimeout(timer);
    }

    if (ctx.countdown === 0 && !sosSentRef.current) {
      sosSentRef.current = true;
      triggerSos(elderId, demoMode)
        .then((incident) => {
          const firstAlert =
            incident.events.find((e) => e.contact_name)?.contact_name ??
            "Family Contact";
          dispatch({
            type: "SOS_SENT",
            incidentId: incident.id,
            alertedContact: firstAlert,
          });
          speakLine(`${t.helpSent}. ${t.alerted}: ${firstAlert}`, null, language);
        })
        .catch(() => {
          dispatch({ type: "SOS_FAILED", message: t.sosFailed });
          speakLine(t.sosFailed, null, language);
        });
    }
  }, [ctx.state, ctx.countdown, elderId, language, t]);

  // Live SSE stream (with polling fallback) while SOS is active
  const { data: streamData } = useIncidentStream(
    elderId,
    ctx.state === "sos_active" && Boolean(ctx.incidentId)
  );

  useEffect(() => {
    if (ctx.state !== "sos_active" || !ctx.incidentId || !streamData) return;
    const current = streamData.incidents.find((i) => i.id === ctx.incidentId);
    if (current?.status === "acknowledged") {
      const who = current.acknowledged_by ?? "Family";
      dispatch({ type: "SOS_ACKNOWLEDGED", acknowledgedBy: who });
      speakLine(`${t.acknowledged}: ${who} ${t.isOnTheWay}`, null, language);
    }
  }, [ctx.state, ctx.incidentId, streamData, language, t]);

  async function handleStartTap() {
    unlockAudioContext();
    unlockAudio();
    if (
      typeof Notification !== "undefined" &&
      Notification.permission === "default"
    ) {
      Notification.requestPermission().catch(() => {});
    }
    await speakText(t.ready, language);
  }

  async function handleRequestMic() {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      stream.getTracks().forEach((track) => track.stop());
      setMicPermission("granted");
      await speakLine(t.ready, null, language);
    } catch {
      setMicPermission("denied");
      await speakLine(t.buttonOnlyNotice, null, language);
    }
  }

  async function handleMicPress() {
    if (ctx.state === "listening") {
      recorderRef.current?.stop();
      return;
    }

    stopSpeaking();
    dispatch({ type: "TAP_MIC" });

    try {
      const handle = await startVoiceRecording({ silenceMs: 1500, maxMs: 8000 });
      recorderRef.current = handle;
      const clip = await handle.result;
      recorderRef.current = null;
      dispatch({ type: "STOP_LISTENING" });

      const result = { intent: "UNKNOWN" as const, reply_text: t.retry, reply_audio: null };
      dispatch({
        type: "VOICE_RESULT",
        intent: result.intent,
        replyText: result.reply_text,
      });
      await speakLine(result.reply_text, result.reply_audio, language);
    } catch {
      recorderRef.current = null;
      dispatch({ type: "NETWORK_ERROR", message: t.retry });
      await speakLine(t.retry, null, language);
    }
  }

  function handleSosPress() {
    stopSpeaking();
    dispatch({ type: "TAP_SOS", countdownSeconds: demoMode ? 3 : 5 });
  }

  async function handleCancelSos() {
    stopSpeaking();
    if (ctx.incidentId) {
      cancelSos(ctx.incidentId).catch(() => {});
    }
    dispatch({ type: "CANCEL_SOS" });
    await speakLine(t.ready, null, language);
  }

  function getBannerText(): string {
    switch (ctx.state) {
      case "listening":
        return t.listening;
      case "processing":
        return t.thinking;
      case "sos_countdown":
        return `${t.sendingIn} ${ctx.countdown}`;
      case "sos_active":
        return `${t.helpSent}. ${t.alerted}: ${ctx.alertedContact ?? ""}`;
      case "sos_acknowledged":
        return `${t.acknowledged}: ${ctx.acknowledgedBy ?? ""} ${t.isOnTheWay}`;
      case "sos_failed":
        return ctx.errorMessage ?? t.sosFailed;
      case "medicine_prompt":
        return t.medicineQuestion;
      case "checkin_prompt":
        return t.checkinQuestion;
      case "confirmed":
        return ctx.lastSpokenText || t.confirmed;
      case "retry":
        return t.retry;
      case "offline_or_error":
        return ctx.errorMessage ?? t.sosFailed;
      default:
        return t.ready;
    }
  }

  // Gate: unpaired device outside explicit Demo Mode cannot access any elder profile
  if (!elderDeviceToken && !demoMode) {
    return (
      <main className="mx-auto flex min-h-screen max-w-xl flex-col justify-center gap-6 p-6">
        <h1 className="text-[var(--font-elder-title)] font-extrabold">
          {t.appName}
        </h1>
        <p className="text-[var(--font-elder-body)]">
          This phone is not paired with an elder profile yet. Please pair it using your family&apos;s QR code or pairing code.
        </p>
        <Link
          href="/elder/pair"
          className="flex min-h-[72px] items-center justify-center gap-3 rounded-2xl bg-[var(--color-primary)] px-6 py-4 text-[var(--font-elder-body)] font-bold text-white"
        >
          Pair Elder Device
        </Link>
        <button
          type="button"
          onClick={() => setDemoMode(true)}
          className="flex min-h-[64px] items-center justify-center rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] px-6 py-3 text-base font-bold"
        >
          Enable Demo Mode
        </button>
      </main>
    );
  }

  // Screen 1: Big Start tap to unlock audio
  if (!audioUnlocked) {
    return (
      <main className="mx-auto flex min-h-screen max-w-xl flex-col justify-center gap-6 p-6">
        <h1 className="text-[var(--font-elder-title)] font-extrabold">
          {t.appName}
        </h1>
        <p className="text-[var(--font-elder-body)]">{t.startHint}</p>
        <BigButton
          icon={<Play className="h-9 w-9" />}
          label={t.startTap}
          variant="primary"
          onClick={handleStartTap}
        />
        <Link
          href="/elder/language"
          className="flex min-h-[72px] items-center justify-center gap-3 rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] px-6 py-4 text-[var(--font-elder-body)] font-bold"
        >
          <Languages className="h-8 w-8" aria-hidden="true" />
          <span>{t.chooseLanguage}</span>
        </Link>
      </main>
    );
  }

  // Screen 2: Friendly microphone permission screen
  if (micPermission === "unknown") {
    return (
      <main className="mx-auto flex min-h-screen max-w-xl flex-col justify-center gap-6 p-6">
        <h1 className="text-[var(--font-elder-title)] font-extrabold">
          {t.micAskTitle}
        </h1>
        <p className="text-[var(--font-elder-body)]">{t.micAskBody}</p>
        <BigButton
          icon={<Mic className="h-9 w-9" />}
          label={t.allowMic}
          variant="primary"
          onClick={handleRequestMic}
        />
        <BigButton
          icon={<MicOff className="h-9 w-9" />}
          label={t.buttonsOnly}
          variant="neutral"
          onClick={() => setMicPermission("denied")}
        />
      </main>
    );
  }

  // Main Elder Screen (one state at a time)
  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col justify-between gap-5 p-5">
      <div className="flex flex-col gap-4">
        <div className="flex items-center justify-between gap-3">
          <span className="text-xl font-bold text-[var(--color-text-muted)]">
            {t.appName}
          </span>
          <Link
            href="/elder/language"
            className="flex min-h-[48px] items-center gap-2 rounded-xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] px-4 py-2 text-lg font-bold"
          >
            <Languages className="h-5 w-5" aria-hidden="true" />
            <span>{language.toUpperCase()}</span>
          </Link>
        </div>

        <StateBanner state={ctx.state} text={getBannerText()} />
      </div>

      {ctx.state === "sos_countdown" && (
        <Countdown
          seconds={ctx.countdown}
          promptText={t.sendingIn}
          cancelLabel={t.cancel}
          onCancel={handleCancelSos}
        />
      )}

      {ctx.state === "sos_active" && (
        <div className="flex flex-col gap-4">
          <BigButton
            icon={<RotateCcw className="h-8 w-8" />}
            label={t.cancel}
            variant="neutral"
            onClick={handleCancelSos}
          />
        </div>
      )}

      {ctx.state === "sos_acknowledged" && (
        <BigButton
          icon={<Check className="h-8 w-8" />}
          label={t.backToHome}
          variant="safe"
          onClick={() => dispatch({ type: "RESET_TO_IDLE" })}
        />
      )}

      {(ctx.state === "sos_failed" || ctx.state === "offline_or_error") && (
        <div className="flex flex-col gap-4">
          <a
            href="tel:112"
            className="flex min-h-[96px] w-full items-center justify-center gap-4 rounded-2xl bg-[var(--color-sos)] px-6 py-5 text-[var(--font-elder-title)] font-extrabold text-white"
          >
            <PhoneCall className="h-10 w-10" aria-hidden="true" />
            <span>{t.call112}</span>
          </a>
          <BigButton
            icon={<RotateCcw className="h-8 w-8" />}
            label={t.backToHome}
            variant="neutral"
            onClick={() => dispatch({ type: "RESET_TO_IDLE" })}
          />
        </div>
      )}

      {notifDenied && (
        <p className="rounded-xl bg-[var(--color-warn-bg)] p-3 text-sm font-bold text-[var(--color-warn)]">
          Browser notifications are blocked. In-app visual and voice reminders will still appear while this page is open.
        </p>
      )}

      {ctx.state === "medicine_prompt" && (
        <div className="flex flex-col gap-4">
          <MedicineCard
            question={t.medicineQuestion}
            label={ctx.scheduleLabel ?? ""}
            scheduledTime={activeScheduledTime}
            takenText={t.taken}
            laterText={t.later}
            onSpeak={() => {
              const spokenPrompt = buildLocalizedMedicineReminder(ctx.scheduleLabel ?? "");
              speakText(spokenPrompt, language).then(() => {
                setAutoListenKey((k) => k + 1);
              });
            }}
            onHelp={handleSosPress}
            onTaken={async () => {
              if (activeMedicineLogId != null) {
                await respondElderMedicine(activeMedicineLogId, "TAKEN", "touch").catch(() => {});
                setActiveMedicineLogId(null);
              }
              dispatch({ type: "CONFIRM_ACTION", replyText: t.confirmed });
              await speakText(t.confirmed, language);
              refreshElderScheduleData();
            }}
            onLater={async () => {
              if (activeMedicineLogId != null) {
                await respondElderMedicine(activeMedicineLogId, "LATER", "touch").catch(() => {});
                setActiveMedicineLogId(null);
              }
              dispatch({ type: "CONFIRM_ACTION", replyText: t.confirmed });
              await speakText(t.confirmed, language);
              refreshElderScheduleData();
            }}
          />
          <VoiceAssistant
            elderNumericId={Number(elderId.replace(/\D/g, "") || "1")}
            autoListenKey={autoListenKey}
            onActionCompleted={(res) => {
              if (res.intent === "TAKEN" || res.intent === "LATER" || res.intent === "SAFE") {
                setActiveMedicineLogId(null);
                dispatch({ type: "CONFIRM_ACTION", replyText: res.reply_text });
              }
              refreshElderScheduleData();
            }}
          />
        </div>
      )}

      {ctx.state === "checkin_prompt" && (
        <BigButton
          icon={<ShieldCheck className="h-9 w-9" />}
          label={t.safe}
          variant="safe"
          onClick={() => {
            dispatch({ type: "CONFIRM_ACTION", replyText: t.confirmed });
            speakLine(t.confirmed, null, language);
          }}
        />
      )}

      {(ctx.state === "idle" ||
        ctx.state === "listening" ||
        ctx.state === "processing" ||
        ctx.state === "retry" ||
        ctx.state === "confirmed") && (
        <div className="flex flex-col gap-4">
          <VoiceAssistant
            elderNumericId={Number(elderId.replace(/\D/g, "") || "1")}
            onActionCompleted={(res) => {
              if (res.intent === "TAKEN" || res.intent === "LATER" || res.intent === "SAFE") {
                setActiveMedicineLogId(null);
                dispatch({ type: "CONFIRM_ACTION", replyText: res.reply_text });
              } else if (res.intent === "CANCEL") {
                dispatch({ type: "CANCEL_SOS" });
              }
              refreshElderScheduleData();
            }}
          />

          <SosButton label={t.sos} onPress={handleSosPress} />

          {/* Real Scheduled Medicines & Daily Check-in */}
          {(realMedicines.length > 0 || realSchedules.length > 0) && (
            <section className="flex flex-col gap-2 rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] p-4">
              <h2 className="text-lg font-extrabold">{t.medicineQuestion}</h2>
              {realSchedules.map((s) => {
                const med = s.medicine_id
                  ? realMedicines.find((m) => m.id === s.medicine_id)
                  : undefined;
                const rowStatus =
                  s.kind === "MEDICINE"
                    ? (s.today_status ?? "PENDING")
                    : (s.today_status ?? checkinStatus);
                const rowLogId = s.active_log_id ?? undefined;
                return (
                  <div
                    key={s.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--color-border)] px-3 py-2"
                  >
                    <div>
                      <p className="font-bold">
                        {s.kind === "MEDICINE" ? (s.medicine_name ?? med?.name ?? "Medicine") : "Daily Safety Check-in"}
                      </p>
                      <p className="text-sm text-[var(--color-text-muted)]">
                        {s.scheduled_time} · {rowStatus}
                      </p>
                    </div>
                    {s.kind === "MEDICINE" && rowLogId != null && rowStatus === "PENDING" && (
                      <div className="flex gap-2">
                        <button
                          type="button"
                          onClick={async () => {
                            await respondElderMedicine(rowLogId, "TAKEN", "touch");
                            await speakLine(t.confirmed, null, language);
                            refreshElderScheduleData();
                          }}
                          className="rounded-xl bg-[var(--color-safe)] px-3 py-1.5 text-sm font-bold text-white"
                        >
                          {t.taken}
                        </button>
                        <button
                          type="button"
                          onClick={async () => {
                            await respondElderMedicine(rowLogId, "LATER", "touch");
                            await speakLine(t.confirmed, null, language);
                            refreshElderScheduleData();
                          }}
                          className="rounded-xl border border-[var(--color-border)] px-3 py-1.5 text-sm font-bold"
                        >
                          {t.later}
                        </button>
                      </div>
                    )}
                  </div>
                );
              })}
            </section>
          )}

          <div className="grid grid-cols-2 gap-3">
            <BigButton
              icon={<ShieldCheck className="h-7 w-7" />}
              label={t.safe}
              variant="safe"
              onClick={async () => {
                await respondElderCheckin(elderId).catch(() => {});
                dispatch({ type: "CONFIRM_ACTION", replyText: t.confirmed });
                await speakLine(t.confirmed, null, language);
                refreshElderScheduleData();
              }}
            />
            <BigButton
              icon={<Pill className="h-7 w-7" />}
              label={t.testMedicine}
              variant="neutral"
              onClick={() => {
                const firstMed = realMedicines[0];
                dispatch({
                  type: "SHOW_MEDICINE",
                  scheduleId: String(firstMed?.id ?? "sched-1"),
                  label: firstMed?.name ?? "Morning Tablet",
                });
                speakLine(t.medicineQuestion, null, language);
              }}
            />
          </div>
        </div>
      )}
    </main>
  );
}
