"use client";

import { useRef, useState } from "react";
import { Mic, Play, Square, Volume2 } from "lucide-react";
import { BigButton } from "@/components/ui/BigButton";
import {
  getPreferredRecorderMimeType,
  speakLine,
  startVoiceRecording,
  unlockAudioContext,
  type RecorderHandle,
} from "@/lib/audio";

export default function DevVoicePage() {
  const [recording, setRecording] = useState(false);
  const [clipUrl, setClipUrl] = useState<string | null>(null);
  const [info, setInfo] = useState<string>("Ready to test audio.");
  const recorderRef = useRef<RecorderHandle | null>(null);

  async function handleToggleRecord() {
    unlockAudioContext();
    if (recording) {
      recorderRef.current?.stop();
      return;
    }

    setRecording(true);
    setInfo(`Recording (preferred: ${getPreferredRecorderMimeType() || "default"})...`);
    try {
      const handle = await startVoiceRecording({ silenceMs: 1500, maxMs: 8000 });
      recorderRef.current = handle;
      const clip = await handle.result;
      recorderRef.current = null;
      setRecording(false);
      const url = URL.createObjectURL(clip.blob);
      setClipUrl(url);
      setInfo(`Recorded ${clip.blob.size} bytes (${clip.mimeType})`);
    } catch (err) {
      setRecording(false);
      setInfo(`Error: ${(err as Error).message}`);
    }
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col gap-5 p-6">
      <h1 className="text-3xl font-bold">Dev: Voice Record &amp; Play</h1>
      <p className="rounded-xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] p-4 text-lg font-semibold">
        {info}
      </p>

      <BigButton
        icon={recording ? <Square className="h-8 w-8" /> : <Mic className="h-8 w-8" />}
        label={recording ? "Stop Recording" : "Record (1.5s silence / 8s max)"}
        variant={recording ? "warn" : "primary"}
        onClick={handleToggleRecord}
      />

      {clipUrl && (
        <BigButton
          icon={<Play className="h-8 w-8" />}
          label="Play Recorded Clip"
          variant="safe"
          onClick={() => new Audio(clipUrl).play()}
        />
      )}

      <BigButton
        icon={<Volume2 className="h-8 w-8" />}
        label="Test Fallback TTS (Telugu)"
        variant="neutral"
        onClick={() => speakLine("సహాయ సందేశం పంపబడింది", null, "te")}
      />
    </main>
  );
}
