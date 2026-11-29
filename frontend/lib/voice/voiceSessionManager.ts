export type VoiceUiState =
  | "idle"
  | "listening"
  | "processing"
  | "confirmation_required"
  | "speaking"
  | "completed"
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
