import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { LanguageCode } from "./api-types";

interface ElderStore {
  elderId: string;
  elderName: string;
  language: LanguageCode;
  audioUnlocked: boolean;
  micPermission: "unknown" | "granted" | "denied";
  demoMode: boolean;
  setElder: (elderId: string, elderName: string, language?: LanguageCode) => void;
  setLanguage: (lang: LanguageCode) => void;
  unlockAudio: () => void;
  setMicPermission: (status: "unknown" | "granted" | "denied") => void;
  setDemoMode: (enabled: boolean) => void;
}

export const useElderStore = create<ElderStore>()(
  persist(
    (set) => ({
      elderId: "elder-1",
      elderName: "Lakshmi Devi",
      language: "te",
      audioUnlocked: false,
      micPermission: "unknown",
      demoMode: false,
      setElder: (elderId, elderName, language) =>
        set((state) => ({
          elderId,
          elderName,
          language: language ?? state.language,
        })),
      setLanguage: (language) => set({ language }),
      unlockAudio: () => set({ audioUnlocked: true }),
      setMicPermission: (micPermission) => set({ micPermission }),
      setDemoMode: (demoMode) => set({ demoMode }),
    }),
    {
      name: "eldershield-elder-store",
      // Audio unlock must be re-tapped per browser session (autoplay policy)
      partialize: (state) => ({
        elderId: state.elderId,
        elderName: state.elderName,
        language: state.language,
        micPermission: state.micPermission,
        demoMode: state.demoMode,
      }),
    }
  )
);
