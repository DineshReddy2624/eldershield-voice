import { describe, expect, it } from "vitest";
import { DEFAULT_RECORDER_CONFIG } from "./audioRecorder";
import { resolveSafeElderBackRoute } from "./navigation";
import { buildMedicineReminderSpeech, buildNoSpeechRetrySpeech } from "./reminderPrompts";

describe("Phase 5B Elder Voice & Navigation", () => {
  it("generates complete localized medicine reminder sentences", () => {
    const te = buildMedicineReminderSpeech("Gas Tablet", "te");
    const hi = buildMedicineReminderSpeech("Gas Tablet", "hi");
    const ta = buildMedicineReminderSpeech("Gas Tablet", "ta");
    const en = buildMedicineReminderSpeech("Gas Tablet", "en");

    expect(te).toContain("Gas Tablet");
    expect(te.length).toBeGreaterThan(25);
    expect(hi).toContain("Gas Tablet");
    expect(hi.length).toBeGreaterThan(25);
    expect(ta).toContain("Gas Tablet");
    expect(ta.length).toBeGreaterThan(25);
    expect(en).toContain("Gas Tablet");
    expect(en.length).toBeGreaterThan(25);
  });

  it("provides localized no-speech retry prompts for all 4 languages", () => {
    for (const lang of ["te", "hi", "ta", "en"] as const) {
      expect(buildNoSpeechRetrySpeech(lang).length).toBeGreaterThan(15);
    }
  });

  it("resolves safe Elder Portal back routes without leaving Elder Portal", () => {
    expect(resolveSafeElderBackRoute("/elder/medicine")).toBe("/elder");
    expect(resolveSafeElderBackRoute("/elder/checkin")).toBe("/elder");
    expect(resolveSafeElderBackRoute("/elder/language")).toBe("/elder");
    expect(resolveSafeElderBackRoute("/elder/pair")).toBe("/elder");
    expect(resolveSafeElderBackRoute("/elder/diagnostics")).toBe("/elder");
    expect(resolveSafeElderBackRoute("/elder/unknown")).toBe("/elder");
  });

  it("configures elderly-friendly listening window defaults", () => {
    expect(DEFAULT_RECORDER_CONFIG.initialWindowMs).toBe(20_000);
    expect(DEFAULT_RECORDER_CONFIG.maxDurationMs).toBe(30_000);
    expect(DEFAULT_RECORDER_CONFIG.silenceDurationMs).toBe(2_500);
    expect(DEFAULT_RECORDER_CONFIG.minSpeechDurationMs).toBe(500);
  });
});
