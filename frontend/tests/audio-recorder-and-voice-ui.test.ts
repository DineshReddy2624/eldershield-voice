import { describe, expect, it } from "vitest";
import { DEFAULT_RECORDER_CONFIG } from "../lib/voice/audioRecorder";
import { getVoiceStatusBadge } from "../components/voice/VoiceStatus";

describe("Phase 8 voice recorder config and status phases", () => {
  it("uses elderly-friendly utterance duration and trailing buffer", () => {
    expect(DEFAULT_RECORDER_CONFIG.maxDurationMs).toBeGreaterThanOrEqual(30_000);
    expect(DEFAULT_RECORDER_CONFIG.silenceDurationMs).toBeGreaterThanOrEqual(1_500);
    expect(DEFAULT_RECORDER_CONFIG.trailingBufferMs).toBeGreaterThanOrEqual(300);
  });

  it("exposes clear UI status labels for initializing, detecting, and still listening", () => {
    expect(getVoiceStatusBadge("initializing_mic").label).toContain("Initializing");
    expect(getVoiceStatusBadge("detecting_speech").label).toContain("Hearing You");
    expect(getVoiceStatusBadge("still_listening", 12).label).toContain("Still Listening");
  });
});
