import type { LanguageCode, VoiceIntent } from "./api-types";

export type ElderState =
  | "idle"
  | "listening"
  | "processing"
  | "sos_countdown"
  | "sos_active"
  | "sos_acknowledged"
  | "sos_failed"
  | "medicine_prompt"
  | "checkin_prompt"
  | "confirmed"
  | "retry"
  | "offline_or_error";

export interface ElderMachineContext {
  state: ElderState;
  countdown: number;
  incidentId: string | null;
  alertedContact: string | null;
  acknowledgedBy: string | null;
  lastSpokenText: string;
  errorMessage: string | null;
  scheduleId: string | null;
  scheduleLabel: string | null;
  language: LanguageCode;
}

export type ElderEvent =
  | { type: "TAP_MIC" }
  | { type: "STOP_LISTENING" }
  | { type: "VOICE_RESULT"; intent: VoiceIntent; replyText: string }
  | { type: "TAP_SOS"; countdownSeconds?: number }
  | { type: "TICK_COUNTDOWN" }
  | { type: "CANCEL_SOS" }
  | { type: "SOS_SENT"; incidentId: string; alertedContact: string }
  | { type: "SOS_ACKNOWLEDGED"; acknowledgedBy: string }
  | { type: "SOS_FAILED"; message: string }
  | { type: "SHOW_MEDICINE"; scheduleId: string; label: string }
  | { type: "SHOW_CHECKIN"; scheduleId: string; label: string }
  | { type: "CONFIRM_ACTION"; replyText: string }
  | { type: "RESET_TO_IDLE" }
  | { type: "NETWORK_ERROR"; message: string }
  | { type: "SET_LANGUAGE"; language: LanguageCode };

export const initialElderContext: ElderMachineContext = {
  state: "idle",
  countdown: 5,
  incidentId: null,
  alertedContact: null,
  acknowledgedBy: null,
  lastSpokenText: "",
  errorMessage: null,
  scheduleId: null,
  scheduleLabel: null,
  language: "te",
};

export function elderReducer(
  ctx: ElderMachineContext,
  event: ElderEvent
): ElderMachineContext {
  if (event.type === "SET_LANGUAGE") {
    return { ...ctx, language: event.language };
  }

  if (event.type === "NETWORK_ERROR") {
    return {
      ...ctx,
      state: "offline_or_error",
      errorMessage: event.message,
      lastSpokenText: event.message,
    };
  }

  if (event.type === "RESET_TO_IDLE") {
    return {
      ...ctx,
      state: "idle",
      countdown: 5,
      incidentId: null,
      alertedContact: null,
      acknowledgedBy: null,
      errorMessage: null,
      scheduleId: null,
      scheduleLabel: null,
    };
  }

  switch (ctx.state) {
    case "idle":
    case "retry":
    case "confirmed":
    case "offline_or_error": {
      if (event.type === "TAP_MIC") {
        return { ...ctx, state: "listening", errorMessage: null };
      }
      if (event.type === "TAP_SOS") {
        // Optimistic move to sos_countdown; ignores double tap once in countdown/active
        return {
          ...ctx,
          state: "sos_countdown",
          countdown: event.countdownSeconds ?? 5,
          incidentId: null,
          acknowledgedBy: null,
          errorMessage: null,
        };
      }
      if (event.type === "SHOW_MEDICINE") {
        return {
          ...ctx,
          state: "medicine_prompt",
          scheduleId: event.scheduleId,
          scheduleLabel: event.label,
        };
      }
      if (event.type === "SHOW_CHECKIN") {
        return {
          ...ctx,
          state: "checkin_prompt",
          scheduleId: event.scheduleId,
          scheduleLabel: event.label,
        };
      }
      if (event.type === "CONFIRM_ACTION") {
        return {
          ...ctx,
          state: "confirmed",
          lastSpokenText: event.replyText,
        };
      }
      return ctx;
    }

    case "listening": {
      if (event.type === "STOP_LISTENING") {
        return { ...ctx, state: "processing" };
      }
      if (event.type === "TAP_SOS") {
        return {
          ...ctx,
          state: "sos_countdown",
          countdown: 5,
          incidentId: null,
          acknowledgedBy: null,
        };
      }
      return ctx;
    }

    case "processing": {
      if (event.type === "VOICE_RESULT") {
        if (event.intent === "SOS") {
          return {
            ...ctx,
            state: "sos_countdown",
            countdown: 5,
            lastSpokenText: event.replyText,
          };
        }
        if (
          event.intent === "TAKEN" ||
          event.intent === "LATER" ||
          event.intent === "SAFE" ||
          event.intent === "CANCEL"
        ) {
          return {
            ...ctx,
            state: "confirmed",
            lastSpokenText: event.replyText,
          };
        }
        return {
          ...ctx,
          state: "retry",
          lastSpokenText: event.replyText,
        };
      }
      if (event.type === "TAP_SOS") {
        return { ...ctx, state: "sos_countdown", countdown: 5 };
      }
      return ctx;
    }

    case "sos_countdown": {
      if (event.type === "CANCEL_SOS") {
        return {
          ...ctx,
          state: "idle",
          countdown: 5,
          incidentId: null,
          alertedContact: null,
        };
      }
      if (event.type === "TICK_COUNTDOWN") {
        if (ctx.countdown > 1) {
          return { ...ctx, countdown: ctx.countdown - 1 };
        }
        return { ...ctx, countdown: 0 };
      }
      if (event.type === "SOS_SENT") {
        return {
          ...ctx,
          state: "sos_active",
          incidentId: event.incidentId,
          alertedContact: event.alertedContact,
        };
      }
      if (event.type === "SOS_FAILED") {
        return {
          ...ctx,
          state: "sos_failed",
          errorMessage: event.message,
          lastSpokenText: event.message,
        };
      }
      // Double-tap SOS while in countdown does nothing
      return ctx;
    }

    case "sos_active": {
      if (event.type === "SOS_ACKNOWLEDGED") {
        return {
          ...ctx,
          state: "sos_acknowledged",
          acknowledgedBy: event.acknowledgedBy,
        };
      }
      if (event.type === "SOS_FAILED") {
        return {
          ...ctx,
          state: "sos_failed",
          errorMessage: event.message,
        };
      }
      if (event.type === "CANCEL_SOS") {
        return {
          ...ctx,
          state: "idle",
          countdown: 5,
          incidentId: null,
          alertedContact: null,
        };
      }
      return ctx;
    }

    case "sos_acknowledged":
    case "sos_failed": {
      if (event.type === "TAP_SOS" && ctx.state === "sos_failed") {
        return {
          ...ctx,
          state: "sos_countdown",
          countdown: 5,
          errorMessage: null,
        };
      }
      return ctx;
    }

    case "medicine_prompt":
    case "checkin_prompt": {
      if (event.type === "CONFIRM_ACTION") {
        return {
          ...ctx,
          state: "confirmed",
          scheduleId: null,
          scheduleLabel: null,
          lastSpokenText: event.replyText,
        };
      }
      if (event.type === "TAP_SOS") {
        return {
          ...ctx,
          state: "sos_countdown",
          countdown: 5,
          scheduleId: null,
          scheduleLabel: null,
        };
      }
      return ctx;
    }

    default:
      return ctx;
  }
}
