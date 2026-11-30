import { describe, expect, it } from "vitest";
import {
  buildMedicineReminderSpeech,
  transliterateMedicineForSpeech,
} from "../lib/voice/reminderPrompts";

describe("Phase 10 voice-first greetings and distinct follow-up speech", () => {
  it("speaks time-of-day greeting + dynamic medicine name + scheduled time for initial reminder", () => {
    const teEvening = buildMedicineReminderSpeech("Gas Tablet", "te", "20:05", false, 20);
    expect(teEvening).toContain("శుభ సాయంత్రం!");
    expect(teEvening).toContain("Gas Tablet");
    expect(teEvening).toContain("20:05");

    const hiMorning = buildMedicineReminderSpeech("Dolo 650", "hi", "08:00", false, 8);
    expect(hiMorning).toContain("सुप्रभात!");
    expect(hiMorning).toContain("Dolo 650");

    const taAfternoon = buildMedicineReminderSpeech("Sugar Tablets", "ta", "13:00", false, 13);
    expect(taAfternoon).toContain("மதிய வணக்கம்!");
    expect(taAfternoon).toContain("Sugar Tablets");

    const enNight = buildMedicineReminderSpeech("Metformin 500mg", "en", "21:00", false, 21);
    expect(enNight).toContain("Good evening!");
    expect(enNight).toContain("Metformin 500mg");
  });

  it("uses a distinct gentle reminder message for 10-minute follow-ups across all 4 languages", () => {
    const teFollow = buildMedicineReminderSpeech("Gas Tablet", "te", "20:05", true, 20);
    expect(teFollow).toContain("మళ్లీ గుర్తు చేస్తున్నాను");
    expect(teFollow).toContain("Gas Tablet");

    const hiFollow = buildMedicineReminderSpeech("Gas Tablet", "hi", "20:05", true, 20);
    expect(hiFollow).toContain("मैं फिर से याद दिला रहा हूँ");
    expect(hiFollow).toContain("Gas Tablet");

    const taFollow = buildMedicineReminderSpeech("Gas Tablet", "ta", "20:05", true, 20);
    expect(taFollow).toContain("மீண்டும் நினைவூட்டுகிறேன்");
    expect(taFollow).toContain("Gas Tablet");

    const enFollow = buildMedicineReminderSpeech("Gas Tablet", "en", "20:05", true, 20);
    expect(enFollow).toContain("This is a gentle reminder.");
    expect(enFollow).toContain("Gas Tablet");
  });

  it("transliterates English medicine names into regional phonetic script for TTS", () => {
    expect(transliterateMedicineForSpeech("Sugar Tablets", "te")).toBe("షుగర్ టాబ్లెట్స్");
    expect(transliterateMedicineForSpeech("Gas Tablet", "te")).toBe("గ్యాస్ టాబ్లెట్");
    expect(transliterateMedicineForSpeech("Sugar Tablets", "hi")).toBe("शुगर टैबलेट्स");
    expect(transliterateMedicineForSpeech("Sugar Tablets", "ta")).toBe("சுகர் டேப்லெட்ஸ்");
    const ttsTe = buildMedicineReminderSpeech("Sugar Tablets", "te", "20:55", true, 21, true);
    expect(ttsTe).toContain("షుగర్ టాబ్లెట్స్");
  });
});
