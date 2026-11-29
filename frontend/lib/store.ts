import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { LanguageCode } from "./api-types";

export interface AdultUserSummary {
  id: number;
  full_name: string;
  email: string;
  role: string;
  preferred_language: string;
  phone_number?: string | null;
  relationship_to_elder?: string | null;
  address?: string | null;
  emergency_contact_name?: string | null;
  emergency_contact_phone?: string | null;
  profile_completed?: boolean;
}

interface ElderStore {
  elderId: string;
  elderName: string;
  language: LanguageCode;
  audioUnlocked: boolean;
  micPermission: "unknown" | "granted" | "denied";
  demoMode: boolean;

  // Separate Adult & Elder Device sessions (never shared)
  adultToken: string | null;
  adultUser: AdultUserSummary | null;
  elderDeviceToken: string | null;
  elderRefreshToken: string | null;

  setElder: (elderId: string, elderName: string, language?: LanguageCode) => void;
  setLanguage: (lang: LanguageCode) => void;
  unlockAudio: () => void;
  setMicPermission: (status: "unknown" | "granted" | "denied") => void;
  setDemoMode: (enabled: boolean) => void;
  setAdultSession: (token: string, user: AdultUserSummary) => void;
  clearAdultSession: () => void;
  setElderDeviceSession: (
    accessToken: string,
    refreshToken: string,
    elderId: string,
    elderName: string,
    language?: LanguageCode
  ) => void;
  clearElderDeviceSession: () => void;
}

export const useElderStore = create<ElderStore>()(
  persist(
    (set) => ({
      elderId: "",
      elderName: "",
      language: "te",
      audioUnlocked: false,
      micPermission: "unknown",
      demoMode: false,

      adultToken: null,
      adultUser: null,
      elderDeviceToken: null,
      elderRefreshToken: null,

      setElder: (elderId, elderName, language) =>
        set((state) => ({
          elderId,
          elderName,
          language: language ?? state.language,
        })),
      setLanguage: (language) => set({ language }),
      unlockAudio: () => set({ audioUnlocked: true }),
      setMicPermission: (micPermission) => set({ micPermission }),
      setDemoMode: (demoMode) =>
        set((state) => ({
          demoMode,
          elderId: demoMode
            ? state.elderId || "1"
            : state.elderDeviceToken
              ? state.elderId
              : "",
          elderName: demoMode
            ? state.elderName || "Lakshmi Devi"
            : state.elderDeviceToken
              ? state.elderName
              : "",
        })),
      setAdultSession: (adultToken, adultUser) => set({ adultToken, adultUser }),
      clearAdultSession: () => set({ adultToken: null, adultUser: null }),
      setElderDeviceSession: (
        elderDeviceToken,
        elderRefreshToken,
        elderId,
        elderName,
        language
      ) =>
        set((state) => ({
          elderDeviceToken,
          elderRefreshToken,
          elderId,
          elderName,
          language: language ?? state.language,
        })),
      clearElderDeviceSession: () =>
        set((state) => ({
          elderDeviceToken: null,
          elderRefreshToken: null,
          elderId: state.demoMode ? "1" : "",
          elderName: state.demoMode ? "Lakshmi Devi" : "",
        })),
    }),
    {
      name: "eldershield-elder-store",
      partialize: (state) => ({
        elderId: state.elderId,
        elderName: state.elderName,
        language: state.language,
        micPermission: state.micPermission,
        demoMode: state.demoMode,
        adultToken: state.adultToken,
        adultUser: state.adultUser,
        elderDeviceToken: state.elderDeviceToken,
        elderRefreshToken: state.elderRefreshToken,
      }),
    }
  )
);
