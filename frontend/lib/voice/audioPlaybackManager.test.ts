import { describe, expect, it, vi } from "vitest";

vi.mock("../api", () => ({
  synthesizeVoiceAudioDetailed: vi.fn().mockResolvedValue(null),
}));

import { audioPlaybackManager } from "./audioPlaybackManager";

describe("AudioPlaybackManager", () => {
  it("tracks state cleanly and handles stop/cancel/repeatLast when empty", async () => {
    audioPlaybackManager.stop();
    expect(audioPlaybackManager.isSpeaking()).toBe(false);
    expect(audioPlaybackManager.currentPlaybackId).toBeNull();

    const emptyRepeat = await audioPlaybackManager.repeatLast();
    expect(emptyRepeat.delivered).toBe(false);
    expect(emptyRepeat.reason).toBe("empty");
  });

  it("ignores empty text and enforces unsupported outside browser", async () => {
    const res = await audioPlaybackManager.speak("   ", "te");
    expect(res.delivered).toBe(false);
    expect(["empty", "unsupported"]).toContain(res.reason);
  });

  it("suppresses duplicate playbackId for same occurrence while allowing new occurrence", async () => {
    const prevWindow = (globalThis as { window?: unknown }).window;
    const prevFetch = globalThis.fetch;
    (globalThis as { window?: unknown }).window = {};
    globalThis.fetch = vi.fn().mockRejectedValue(new Error("offline"));
    try {
      const first = await audioPlaybackManager.speak("Hello", "en", "normal", {
        playbackId: "med-reminder-10-occ-1-en",
      });
      expect(first.reason).not.toBe("duplicate_ignored");

      const dup = await audioPlaybackManager.speak("Hello", "en", "normal", {
        playbackId: "med-reminder-10-occ-1-en",
      });
      expect(dup.delivered).toBe(false);
      expect(dup.reason).toBe("duplicate_ignored");
      expect(audioPlaybackManager.getDiagnostics().duplicatePreventedCount).toBeGreaterThanOrEqual(1);

      const followUp = await audioPlaybackManager.speak("Hello again", "en", "normal", {
        playbackId: "med-reminder-10-occ-2-en",
      });
      expect(followUp.reason).not.toBe("duplicate_ignored");
    } finally {
      (globalThis as { window?: unknown }).window = prevWindow;
      globalThis.fetch = prevFetch;
      vi.restoreAllMocks();
    }
  });
});
