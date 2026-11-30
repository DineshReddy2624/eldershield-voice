"use client";

import Link from "next/link";
import { useEffect, useReducer, useRef, useState } from "react";
import {
  Check,
  Languages,
  Link2,
  LogOut,
  Menu,
  Mic,
  MicOff,
  PhoneCall,
  Pill,
  Play,
  RotateCcw,
  ShieldCheck,
  Unlink,
  X,
} from "lucide-react";
import { Countdown } from "@/components/elder/Countdown";
import { MedicineCard } from "@/components/elder/MedicineCard";
import { MicButton } from "@/components/elder/MicButton";
import { SosButton } from "@/components/elder/SosButton";
import { StateBanner } from "@/components/elder/StateBanner";
import { VoiceAssistant } from "@/components/voice/VoiceAssistant";
import { BigButton } from "@/components/ui/BigButton";
import {
  cancelSos,
  fetchElderContacts,
  fetchElderDeviceSession,
  fetchElderMedicines,
  logoutElderDevice,
  interpretVoice,
  pairElderDevice,
  respondCheckin,
  respondMedicine,
  triggerSos,
  type ElderMedicineItem,
  type VoicePromptContext,
} from "@/lib/api";
import type { Contact } from "@/lib/api-types";
import {
  captureSpeechTranscript,
  hasSpeechRecognition,
  requestWakeLock,
  speakLine,
  startVoiceRecording,
  stopSpeaking,
  unlockAudioContext,
  type RecorderHandle,
} from "@/lib/audio";
import { elderReducer, initialElderContext } from "@/lib/elderMachine";
import { getMessages } from "@/lib/i18n";
import { useElderStore } from "@/lib/store";
import { useIncidentStream } from "@/lib/useIncidentStream";

export default function ElderMainPage() {
  const elderId = useElderStore((s) => s.elderId);
  const elderName = useElderStore((s) => s.elderName);
  const language = useElderStore((s) => s.language);
  const paired = useElderStore((s) => s.paired);
  const deviceToken = useElderStore((s) => s.deviceToken);
  const audioUnlocked = useElderStore((s) => s.audioUnlocked);
  const micPermission = useElderStore((s) => s.micPermission);
  const demoMode = useElderStore((s) => s.demoMode);
  const setElder = useElderStore((s) => s.setElder);
  const unpair = useElderStore((s) => s.unpair);
  const unlockAudio = useElderStore((s) => s.unlockAudio);
  const setMicPermission = useElderStore((s) => s.setMicPermission);

  const [pairCode, setPairCode] = useState("");
  const [pairBusy, setPairBusy] = useState(false);
  const [pairError, setPairError] = useState<string | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const [contacts, setContacts] = useState<Contact[]>([]);
  const [medicines, setMedicines] = useState<ElderMedicineItem[]>([]);
  const [activeMedicineId, setActiveMedicineId] = useState<number | null>(null);

  const [ctx, dispatch] = useReducer(elderReducer, {
    ...initialElderContext,
    language,
  });

  const recorderRef = useRef<RecorderHandle | null>(null);
  const sosSentRef = useRef(false);
  const t = getMessages(language);

  useEffect(() => {
    dispatch({ type: "SET_LANGUAGE", language });
  }, [language]);

  // Restore permanent device pairing from HTTP-only cookie if local store is empty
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

  // Load priority emergency contacts and medicines once paired
  useEffect(() => {
    if (!paired || !elderId) return;
    fetchElderContacts(elderId)
      .then((rows) => {
        if (Array.isArray(rows)) setContacts(rows);
      })
      .catch(() => {});
    fetchElderMedicines(elderId)
      .then((items) => {
        setMedicines(items);
        const pendingMed = items.find(
          (m) => m.today_status === "PENDING" || m.active_log_id
        );
        if (pendingMed) {
          setActiveMedicineId(pendingMed.id);
        }
      })
      .catch(() => {});
  }, [paired, elderId]);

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
      // Try with current elderId; if auth fails (401), retry as demo elder
      triggerSos(elderId, demoMode)
        .catch(() => triggerSos("1", true))
        .then((incident) => {
          const firstAlert =
            incident.events.find((e) => e.contact_name)?.contact_name ??
            contacts[0]?.name ??
            "Family Contact";
          dispatch({
            type: "SOS_SENT",
            incidentId: incident.id,
            alertedContact: firstAlert,
          });
          speakLine(`${t.helpSent}. ${t.alerted}: ${firstAlert}`, null, language);
        })
        .catch((err) => {
          const reason = (err as Error)?.message;
          const msg = reason ? `${t.sosFailed} (${reason})` : t.sosFailed;
          dispatch({ type: "SOS_FAILED", message: msg });
          speakLine(t.sosFailed, null, language);
        });
    }
  }, [ctx.state, ctx.countdown, elderId, demoMode, contacts, language, t]);

  // Live SSE stream (with polling fallback) for SOS and medicine/check-in updates
  const { data: streamData, lastEventAt } = useIncidentStream(
    elderId,
    Boolean((paired || deviceToken || demoMode) && elderId)
  );

  useEffect(() => {
    if (!paired || !elderId || !lastEventAt) return;
    fetchElderMedicines(elderId)
      .then((items) => setMedicines(items))
      .catch(() => {});
  }, [paired, elderId, lastEventAt]);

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
    await speakLine(t.ready, null, language);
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
      let clipBlob = new Blob();
      let clipMime = "audio/webm";
      let transcript = "";

      if (hasSpeechRecognition()) {
        // Run SpeechRecognition alone on Android Chrome so MediaRecorder doesn't steal the mic
        transcript = await captureSpeechTranscript(language, 7000);
      } else {
        const handle = await startVoiceRecording({ silenceMs: 1500, maxMs: 8000 });
        recorderRef.current = handle;
        const clip = await handle.result;
        recorderRef.current = null;
        clipBlob = clip.blob;
        clipMime = clip.mimeType;
      }

      dispatch({ type: "STOP_LISTENING" });

      if (hasSpeechRecognition() && !transcript.trim()) {
        dispatch({ type: "VOICE_RESULT", intent: "UNKNOWN", replyText: t.retry });
        await speakLine(t.retry, null, language);
        return;
      }

      const voiceCtx: VoicePromptContext =
        ctx.state === "medicine_prompt"
          ? "MEDICINE_PROMPT"
          : ctx.state === "checkin_prompt"
            ? "CHECKIN_PROMPT"
            : ctx.state === "sos_countdown"
              ? "SOS_CANCEL_WINDOW"
              : "NONE";

      const result = await interpretVoice(
        clipBlob,
        clipMime,
        language,
        transcript || "help",
        voiceCtx
      );
      if (result.intent === "TAKEN" || result.intent === "LATER") {
        respondMedicine(elderId, result.intent).catch(() => {});
      } else if (result.intent === "SAFE") {
        respondCheckin(elderId).catch(() => {});
      }
      dispatch({
        type: "VOICE_RESULT",
        intent: result.intent,
        replyText: result.reply_text,
      });
      await speakLine(result.reply_text, result.reply_audio, language);
    } catch {
      recorderRef.current = null;
      dispatch({ type: "VOICE_RESULT", intent: "UNKNOWN", replyText: t.retry });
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

  async function handlePairSubmit(e: React.FormEvent) {
    e.preventDefault();
    const cleaned = pairCode.trim();
    if (cleaned.length < 4) {
      setPairError("Please enter the pairing code from your family.");
      return;
    }
    setPairBusy(true);
    setPairError(null);
    try {
      const res = await pairElderDevice(cleaned);
      setElder(
        res.elder.id,
        res.elder.name,
        res.elder.language,
        true,
        res.access_token
      );
    } catch (err) {
      const msg = (err as Error).message || "";
      if (
        cleaned.toUpperCase() === "DEMO-PAIR-1001" &&
        msg.toLowerCase().includes("already been used")
      ) {
        setElder("1", "Lakshmi Devi", "te", true);
        return;
      }
      setPairError(msg);
    } finally {
      setPairBusy(false);
    }
  }

  // Screen 0: Unique pairing code gate (no login required for elder)
  // Also re-prompts if an older paired session lacks a deviceToken for non-demo elders
  if (!paired || (!deviceToken && elderId !== "1")) {
    return (
      <main className="mx-auto flex min-h-screen max-w-xl flex-col justify-center gap-6 p-6">
        <h1 className="text-[var(--font-elder-title)] font-extrabold">
          {t.appName}
        </h1>
        <p className="text-[var(--font-elder-body)]">
          Enter the unique pairing code from your family&apos;s setup screen.
        </p>

        <form onSubmit={handlePairSubmit} className="flex flex-col gap-5">
          <input
            type="text"
            value={pairCode}
            onChange={(e) => setPairCode(e.target.value)}
            placeholder="DEMO-PAIR-1001"
            className="min-h-[76px] w-full rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] px-5 text-center font-mono text-3xl font-extrabold tracking-wider"
          />

          {pairError && (
            <p className="rounded-xl bg-[var(--color-warn-bg)] p-4 text-2xl font-bold text-[var(--color-warn)]">
              {pairError}
            </p>
          )}

          <BigButton
            type="submit"
            icon={<Link2 className="h-9 w-9" />}
            label={pairBusy ? "Connecting..." : "Connect Phone"}
            variant="primary"
            disabled={pairBusy}
          />
        </form>
      </main>
    );
  }

  // Screen 1: Big Start tap to unlock audio
  if (!audioUnlocked) {
    return (
      <main className="mx-auto flex min-h-screen max-w-xl flex-col justify-center gap-6 p-6">
        <p className="text-2xl font-bold text-[var(--color-primary)]">
          {elderName}
        </p>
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
          <div className="flex flex-col">
            <span className="text-2xl font-extrabold text-[var(--color-text)]">
              {elderName}
            </span>
            <span className="text-sm font-semibold text-[var(--color-text-muted)]">
              {t.appName}
            </span>
          </div>
          <div className="flex items-center gap-2">
            <Link
              href="/elder/language"
              className="flex min-h-[48px] items-center gap-2 rounded-xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2 text-lg font-bold"
            >
              <Languages className="h-5 w-5" aria-hidden="true" />
              <span>{language.toUpperCase()}</span>
            </Link>
            <button
              type="button"
              onClick={() => setMenuOpen((v) => !v)}
              className="flex min-h-[48px] items-center gap-2 rounded-xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2 text-lg font-bold"
            >
              {menuOpen ? (
                <X className="h-5 w-5" aria-hidden="true" />
              ) : (
                <Menu className="h-5 w-5" aria-hidden="true" />
              )}
              <span>Menu</span>
            </button>
          </div>
        </div>

        {menuOpen && (
          <nav
            aria-label="Elder Menu"
            className="flex flex-col gap-3 rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] p-4"
          >
            <p className="text-xl font-extrabold">
              Elder: {elderName}
            </p>
            <Link
              href="/elder/language"
              onClick={() => setMenuOpen(false)}
              className="flex min-h-[56px] items-center gap-3 rounded-xl border-2 border-[var(--color-border)] px-4 text-xl font-bold"
            >
              <Languages className="h-6 w-6" aria-hidden="true" />
              <span>{t.chooseLanguage}</span>
            </Link>
            <button
              type="button"
              onClick={async () => {
                setMenuOpen(false);
                await logoutElderDevice().catch(() => {});
                unpair();
              }}
              className="flex min-h-[56px] items-center gap-3 rounded-xl border-2 border-[var(--color-danger)] px-4 text-xl font-bold text-[var(--color-danger)]"
            >
              <LogOut className="h-6 w-6" aria-hidden="true" />
              <span>Logout</span>
            </button>
          </nav>
        )}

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
          {contacts[0]?.phone && (
            <a
              href={`tel:${contacts[0].phone}`}
              className="flex min-h-[88px] w-full items-center justify-center gap-4 rounded-2xl bg-[var(--color-primary)] px-6 py-5 text-[var(--font-elder-body)] font-extrabold text-white"
            >
              <PhoneCall className="h-9 w-9 shrink-0" aria-hidden="true" />
              <span>{contacts[0].name}</span>
            </a>
          )}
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
          {/* Re-pair button: clears stale token so elder can pair again */}
          <button
            type="button"
            onClick={() => {
              unpair();
              dispatch({ type: "RESET_TO_IDLE" });
            }}
            className="flex min-h-[72px] items-center justify-center gap-3 rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] px-6 py-4 text-[var(--font-elder-body)] font-bold"
          >
            <Link2 className="h-7 w-7" aria-hidden="true" />
            <span>Re-connect Phone</span>
          </button>
        </div>
      )}

      {ctx.state === "medicine_prompt" && (
        <MedicineCard
          question={t.medicineQuestion}
          label={ctx.scheduleLabel ?? ""}
          takenText={t.taken}
          laterText={t.later}
          onTaken={() => {
            respondMedicine(
              elderId,
              "TAKEN",
              ctx.scheduleId,
              activeMedicineId
            ).catch(() => {});
            dispatch({ type: "CONFIRM_ACTION", replyText: t.confirmed });
            speakLine(t.confirmed, null, language);
          }}
          onLater={() => {
            respondMedicine(
              elderId,
              "LATER",
              ctx.scheduleId,
              activeMedicineId
            ).catch(() => {});
            dispatch({ type: "CONFIRM_ACTION", replyText: t.confirmed });
            speakLine(t.confirmed, null, language);
          }}
        />
      )}

      {ctx.state === "checkin_prompt" && (
        <BigButton
          icon={<ShieldCheck className="h-9 w-9" />}
          label={t.safe}
          variant="safe"
          onClick={() => {
            respondCheckin(elderId).catch(() => {});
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
          <SosButton label={t.sos} onPress={handleSosPress} />

          <VoiceAssistant
            elderNumericId={Number(elderId.replace(/\D/g, "") || "1")}
            onActionCompleted={(res) => {
              if (res.intent === "TAKEN" || res.intent === "LATER" || res.intent === "SAFE") {
                dispatch({ type: "CONFIRM_ACTION", replyText: res.reply_text });
              } else if (res.intent === "CANCEL") {
                dispatch({ type: "CANCEL_SOS" });
              }
            }}
          />

          <div className="grid grid-cols-2 gap-3">
            <BigButton
              icon={<ShieldCheck className="h-7 w-7" />}
              label={t.safe}
              variant="safe"
              onClick={() => {
                dispatch({
                  type: "SHOW_CHECKIN",
                  scheduleId: "sched-2",
                  label: t.checkinQuestion,
                });
                speakLine(t.checkinQuestion, null, language);
              }}
            />
            <BigButton
              icon={<Pill className="h-7 w-7" />}
              label={t.testMedicine}
              variant="neutral"
              onClick={() => {
                const targetMed =
                  medicines.find((m) => m.active_log_id) ?? medicines[0];
                setActiveMedicineId(targetMed?.id ?? null);
                dispatch({
                  type: "SHOW_MEDICINE",
                  scheduleId: String(targetMed?.active_log_id ?? ""),
                  label: targetMed?.name ?? "Medicine Reminder",
                });
                speakLine(
                  targetMed?.name
                    ? `${t.medicineQuestion} ${targetMed.name}`
                    : t.medicineQuestion,
                  null,
                  language
                );
              }}
            />
          </div>
        </div>
      )}
    </main>
  );
}
