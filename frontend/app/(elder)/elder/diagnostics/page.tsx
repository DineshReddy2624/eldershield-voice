"use client";

import { useEffect, useState } from "react";
import { getVoiceDiagnostics, type VoiceDiagnosticPayload } from "@/lib/api";
import { useElderStore } from "@/lib/store";
import {
  audioPlaybackManager,
  type AudioPlaybackDiagnostics,
} from "@/lib/voice/audioPlaybackManager";
import { getRecorderDiagnostics } from "@/lib/voice/audioRecorder";

export default function ElderDiagnosticsPage() {
  const elderId = useElderStore((s) => s.elderId);
  const demoMode = useElderStore((s) => s.demoMode);
  const [items, setItems] = useState<Array<VoiceDiagnosticPayload & { timestamp: string }>>([]);
  const [audioDiag, setAudioDiag] = useState<AudioPlaybackDiagnostics>(() =>
    audioPlaybackManager.getDiagnostics()
  );
  const [recDiag, setRecDiag] = useState(() => getRecorderDiagnostics());
  const [error, setError] = useState<string | null>(null);

  const isDevAllowed = demoMode || process.env.NODE_ENV !== "production";
  const elderNumericId = Number((elderId || "1").replace(/\D/g, "") || "1");

  const refreshDiagnostics = () => {
    setAudioDiag(audioPlaybackManager.getDiagnostics());
    setRecDiag(getRecorderDiagnostics());
    getVoiceDiagnostics(elderNumericId, 50)
      .then((res) => {
        setItems(res.items);
        setError(null);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load diagnostics"));
  };

  useEffect(() => {
    if (!isDevAllowed) return;
    refreshDiagnostics();
    const timer = setInterval(() => {
      setAudioDiag(audioPlaybackManager.getDiagnostics());
      setRecDiag(getRecorderDiagnostics());
    }, 1000);
    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [elderNumericId, isDevAllowed]);

  if (!isDevAllowed) {
    return (
      <main className="mx-auto max-w-2xl p-6">
        <p className="rounded-2xl border-2 border-[var(--color-border)] p-5 text-lg font-bold">
          Developer diagnostics are only available in development or Demo Mode.
        </p>
      </main>
    );
  }

  const warnings: string[] = [];
  if (audioDiag.activeAudioCount > 1) warnings.push("More than one active audio playback detected.");
  if (recDiag.activeRecorderCount > 1 || recDiag.activeStreamCount > 1) {
    warnings.push("More than one active microphone recording/stream detected.");
  }
  if (audioDiag.duplicatePreventedCount > 0) {
    warnings.push(`${audioDiag.duplicatePreventedCount} duplicate playback request(s) prevented.`);
  }
  if (audioDiag.lastError) warnings.push(`Playback warning: ${audioDiag.lastError}`);

  return (
    <main className="mx-auto flex max-w-4xl flex-col gap-4 px-4 py-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-extrabold">Phase 6B Audio &amp; Voice Diagnostics</h1>
        <button
          type="button"
          onClick={refreshDiagnostics}
          className="rounded-xl border-2 border-[var(--color-border)] px-4 py-2 text-sm font-bold"
        >
          Refresh
        </button>
      </div>

      {warnings.length > 0 && (
        <div className="rounded-2xl border-2 border-[var(--color-warn)] bg-[var(--color-warn-bg)] p-3 text-sm font-bold text-[var(--color-warn)]">
          {warnings.map((w, i) => (
            <p key={i}>{w}</p>
          ))}
        </div>
      )}

      <section className="rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] p-4 text-sm">
        <h2 className="mb-2 text-base font-extrabold">Live Audio &amp; Microphone Manager</h2>
        <dl className="grid grid-cols-1 gap-x-4 gap-y-1.5 sm:grid-cols-2">
          <div>
            <dt className="font-bold text-[var(--color-text-muted)]">Active TTS Provider</dt>
            <dd>{audioDiag.activeTtsProvider ?? "none"}</dd>
          </div>
          <div>
            <dt className="font-bold text-[var(--color-text-muted)]">Audio State / Current Playback ID</dt>
            <dd>{audioDiag.audioState} ({audioDiag.currentPlaybackId ?? "—"})</dd>
          </div>
          <div>
            <dt className="font-bold text-[var(--color-text-muted)]">TTS Requests / Playbacks / Duplicates Prevented</dt>
            <dd>
              {audioDiag.ttsRequestCount} / {audioDiag.playbackCount} / {audioDiag.duplicatePreventedCount}
            </dd>
          </div>
          <div>
            <dt className="font-bold text-[var(--color-text-muted)]">Playback Start / End / Duration</dt>
            <dd>
              {audioDiag.playbackStartTime ?? "—"} → {audioDiag.playbackEndTime ?? "—"}
              {audioDiag.playbackDurationMs != null ? ` (${audioDiag.playbackDurationMs}ms)` : ""}
            </dd>
          </div>
          <div>
            <dt className="font-bold text-[var(--color-text-muted)]">Active MediaRecorder / Mic Streams</dt>
            <dd>{recDiag.activeRecorderCount} / {recDiag.activeStreamCount}</dd>
          </div>
          <div>
            <dt className="font-bold text-[var(--color-text-muted)]">Last Recording Duration</dt>
            <dd>{recDiag.lastRecordingDurationMs != null ? `${recDiag.lastRecordingDurationMs}ms` : "—"}</dd>
          </div>
        </dl>
      </section>

      {error && (
        <p className="rounded-xl bg-[var(--color-warn-bg)] p-3 text-sm font-bold text-[var(--color-warn)]">
          {error}
        </p>
      )}

      {items.length === 0 ? (
        <p className="rounded-2xl border border-[var(--color-border)] p-4 text-sm text-[var(--color-text-muted)]">
          No diagnostic events recorded yet.
        </p>
      ) : (
        <div className="flex flex-col gap-3">
          {items.map((ev, idx) => (
            <section
              key={`${ev.timestamp}-${idx}`}
              className="rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] p-4 text-sm"
            >
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2 border-b border-[var(--color-border)] pb-2">
                <span className="font-extrabold">
                  {ev.reminder_id ?? `Event #${idx + 1}`} {ev.schedule_id ? `(Schedule ${ev.schedule_id})` : ""}
                </span>
                <span className="text-xs text-[var(--color-text-muted)]">{ev.timestamp}</span>
              </div>

              <dl className="grid grid-cols-1 gap-x-4 gap-y-1.5 sm:grid-cols-2">
                <div>
                  <dt className="font-bold text-[var(--color-text-muted)]">Reminder Trigger Time</dt>
                  <dd>{ev.reminder_triggered_at ?? (ev.reminder_triggered ? "Triggered" : "Not triggered")}</dd>
                </div>
                <div>
                  <dt className="font-bold text-[var(--color-text-muted)]">Popup &amp; Notification</dt>
                  <dd>
                    Popup: {ev.popup_displayed ? "Yes" : "No"} | Perm: {ev.notification_permission ?? "unknown"}
                  </dd>
                </div>
                <div>
                  <dt className="font-bold text-[var(--color-text-muted)]">Selected Language &amp; TTS</dt>
                  <dd>
                    {ev.language} → {ev.tts_provider ?? "none"} ({ev.tts_playback_started ? "Started" : ev.tts_error ?? "Not started"})
                  </dd>
                </div>
                <div>
                  <dt className="font-bold text-[var(--color-text-muted)]">ASR Transcript</dt>
                  <dd>{ev.transcript ? `"${ev.transcript}"` : "—"} ({ev.asr_provider ?? "—"})</dd>
                </div>
                <div>
                  <dt className="font-bold text-[var(--color-text-muted)]">Intent &amp; State</dt>
                  <dd>{ev.intent ?? "—"} ({ev.conversation_state ?? "—"})</dd>
                </div>
                <div>
                  <dt className="font-bold text-[var(--color-text-muted)]">Backend Result &amp; Sync</dt>
                  <dd>
                    {ev.action_executed ? "Executed" : "Not executed"} | Synced: {ev.dashboard_synced ? "Yes" : "No"}
                  </dd>
                </div>
              </dl>
            </section>
          ))}
        </div>
      )}
    </main>
  );
}
