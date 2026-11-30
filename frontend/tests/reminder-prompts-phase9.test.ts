import { describe, expect, it } from "vitest";
import { buildMedicineReminderSpeech } from "../lib/voice/reminderPrompts";

describe("Phase 9 dynamic medicine reminder speech", () => {
  it("includes dynamic medicine name and scheduled time across te, hi, ta, en", () => {
    const te = buildMedicineReminderSpeech("Sugar Tablets", "te", "13:00");
    expect(te).toContain("Sugar Tablets");
    expect(te).toContain("13:00");

    const hi = buildMedicineReminderSpeech("Metformin 500mg", "hi", "08:00");
    expect(hi).toContain("Metformin 500mg");
    expect(hi).toContain("8:00");

    const ta = buildMedicineReminderSpeech("Amlodipine 5mg", "ta", "21:00");
    expect(ta).toContain("Amlodipine 5mg");
    expect(ta).toContain("21:00");

    const en = buildMedicineReminderSpeech("Dolo 650", "en", "09:00");
    expect(en).toContain("Dolo 650");
    expect(en).toContain("9:00");
  });

  it("works cleanly without scheduledTime", () => {
    const teNoTime = buildMedicineReminderSpeech("Dolo 650", "te");
    expect(teNoTime).toContain("Dolo 650");
  });
});
