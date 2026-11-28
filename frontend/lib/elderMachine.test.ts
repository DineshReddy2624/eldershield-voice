import { describe, expect, it } from "vitest";
import { elderReducer, initialElderContext } from "./elderMachine";

describe("elderReducer", () => {
  it("transitions idle -> listening -> processing -> sos_countdown", () => {
    const s1 = elderReducer(initialElderContext, { type: "TAP_MIC" });
    expect(s1.state).toBe("listening");

    const s2 = elderReducer(s1, { type: "STOP_LISTENING" });
    expect(s2.state).toBe("processing");

    const s3 = elderReducer(s2, {
      type: "VOICE_RESULT",
      intent: "SOS",
      replyText: "Sending help",
    });
    expect(s3.state).toBe("sos_countdown");
    expect(s3.countdown).toBe(5);
  });

  it("transitions processing -> retry on UNKNOWN intent", () => {
    const processing = { ...initialElderContext, state: "processing" as const };
    const next = elderReducer(processing, {
      type: "VOICE_RESULT",
      intent: "UNKNOWN",
      replyText: "Please say that again",
    });
    expect(next.state).toBe("retry");
  });

  it("transitions processing -> confirmed on SAFE/TAKEN/LATER", () => {
    const processing = { ...initialElderContext, state: "processing" as const };
    const next = elderReducer(processing, {
      type: "VOICE_RESULT",
      intent: "SAFE",
      replyText: "Marked safe",
    });
    expect(next.state).toBe("confirmed");
  });

  it("moves to sos_countdown immediately on TAP_SOS and ignores double tap", () => {
    const s1 = elderReducer(initialElderContext, { type: "TAP_SOS" });
    expect(s1.state).toBe("sos_countdown");
    expect(s1.countdown).toBe(5);

    const s2 = elderReducer(s1, { type: "TICK_COUNTDOWN" });
    expect(s2.countdown).toBe(4);

    // Double tap should not reset countdown or change state
    const s3 = elderReducer(s2, { type: "TAP_SOS" });
    expect(s3.state).toBe("sos_countdown");
    expect(s3.countdown).toBe(4);
  });

  it("cancels sos_countdown back to idle", () => {
    const countdown = { ...initialElderContext, state: "sos_countdown" as const, countdown: 3 };
    const next = elderReducer(countdown, { type: "CANCEL_SOS" });
    expect(next.state).toBe("idle");
    expect(next.countdown).toBe(5);
  });

  it("transitions sos_countdown -> sos_active -> sos_acknowledged", () => {
    const countdown = { ...initialElderContext, state: "sos_countdown" as const, countdown: 1 };
    const active = elderReducer(countdown, {
      type: "SOS_SENT",
      incidentId: "inc-1",
      alertedContact: "Ravi (Son)",
    });
    expect(active.state).toBe("sos_active");
    expect(active.incidentId).toBe("inc-1");
    expect(active.alertedContact).toBe("Ravi (Son)");

    const ack = elderReducer(active, {
      type: "SOS_ACKNOWLEDGED",
      acknowledgedBy: "Ravi (Son)",
    });
    expect(ack.state).toBe("sos_acknowledged");
    expect(ack.acknowledgedBy).toBe("Ravi (Son)");
  });

  it("transitions sos_countdown -> sos_failed on API failure", () => {
    const countdown = { ...initialElderContext, state: "sos_countdown" as const, countdown: 1 };
    const failed = elderReducer(countdown, {
      type: "SOS_FAILED",
      message: "Could not reach family server",
    });
    expect(failed.state).toBe("sos_failed");
    expect(failed.errorMessage).toBe("Could not reach family server");
  });

  it("handles medicine_prompt and checkin_prompt -> confirmed", () => {
    const med = elderReducer(initialElderContext, {
      type: "SHOW_MEDICINE",
      scheduleId: "sched-1",
      label: "Morning Tablet",
    });
    expect(med.state).toBe("medicine_prompt");

    const done = elderReducer(med, {
      type: "CONFIRM_ACTION",
      replyText: "Medicine recorded",
    });
    expect(done.state).toBe("confirmed");
  });

  it("supports short demo countdownSeconds on TAP_SOS", () => {
    const fast = elderReducer(initialElderContext, {
      type: "TAP_SOS",
      countdownSeconds: 3,
    });
    expect(fast.state).toBe("sos_countdown");
    expect(fast.countdown).toBe(3);
  });
});
