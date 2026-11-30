export type VoiceUiState =
  | "idle"
  | "initializing_mic"
  | "listening"
  | "detecting_speech"
  | "still_listening"
  | "transcribing"
  | "transcript_received"
  | "understanding"
  | "processing"
  | "confirmation_required"
  | "executing"
  | "speaking"
  | "completed"
  | "needs_clarification"
  | "action_failed"
  | "asr_failed"
  | "failed"
  | "error"
  | "sos_active";

export interface VoiceUiSession {
  state: VoiceUiState;
  lastTranscript: string;
  lastReply: string;
  pendingAction: string | null;
  speechRate: "normal" | "slow";
  errorMessage: string | null;
}

export const initialVoiceUiSession: VoiceUiSession = {
  state: "idle",
  lastTranscript: "",
  lastReply: "",
  pendingAction: null,
  speechRate: "normal",
  errorMessage: null,
};
