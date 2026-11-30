import { describe, expect, it } from "vitest";
import { getVoiceStatusBadge } from "../components/voice/VoiceStatus";

describe("VoiceStatus error-state distinction", () => {
  it("shows Could Not Hear only for asr_failed, never for action_failed", () => {
    const asrBadge = getVoiceStatusBadge("asr_failed");
    expect(asrBadge.label).toContain("Could Not Hear");

    const actionFailedBadge = getVoiceStatusBadge("action_failed");
    expect(actionFailedBadge.label).not.toContain("Could Not Hear");
    expect(actionFailedBadge.label).toContain("Could Not Complete Action");

    const clarifyBadge = getVoiceStatusBadge("needs_clarification");
    expect(clarifyBadge.label).toContain("Needs Clarification");

    const transcriptBadge = getVoiceStatusBadge("transcript_received");
    expect(transcriptBadge.label).toContain("Heard You");
  });
});
