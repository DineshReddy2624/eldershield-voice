import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { LanguageCode } from "./api-types";

export interface AuthUser {
  id: number;
  full_name: string;
  email: string;
  role: string;
  preferred_language: LanguageCode;
  phone_number?: string | null;
  relationship_to_elder?: string | null;
  address?: string | null;
  emergency_contact_name?: string | null;
  emergency_contact_phone?: string | null;
  profile_completed: boolean;
  is_email_verified: boolean;
}

interface AuthStore {
  accessToken: string | null;
  user: AuthUser | null;
  setAuth: (token: string, user: AuthUser) => void;
  setUser: (user: AuthUser) => void;
  logout: () => void;
}

export const useAuthStore = create<AuthStore>()(
  persist(
    (set) => ({
      accessToken: null,
      user: null,
      setAuth: (accessToken, user) => set({ accessToken, user }),
      setUser: (user) => set({ user }),
      logout: () => set({ accessToken: null, user: null }),
    }),
    {
      name: "eldershield-auth-store",
    }
  )
);

interface ElderStore {
  elderId: string;
  elderName: string;
  language: LanguageCode;
  paired: boolean;
  deviceToken: string | null;
  audioUnlocked: boolean;
  micPermission: "unknown" | "granted" | "denied";
  demoMode: boolean;
  setElder: (
    elderId: string,
    elderName: string,
    language?: LanguageCode,
    paired?: boolean,
    deviceToken?: string | null
  ) => void;
  unpair: () => void;
  setLanguage: (lang: LanguageCode) => void;
  unlockAudio: () => void;
  setMicPermission: (status: "unknown" | "granted" | "denied") => void;
  setDemoMode: (enabled: boolean) => void;
}

export const useElderStore = create<ElderStore>()(
  persist(
    (set) => ({
      elderId: "1",
      elderName: "Lakshmi Devi",
      language: "te",
      paired: false,
      deviceToken: null,
      audioUnlocked: false,
      micPermission: "unknown",
      demoMode: false,
      setElder: (elderId, elderName, language, paired = true, deviceToken) =>
        set((state) => ({
          elderId,
          elderName,
          language: language ?? state.language,
          paired,
          deviceToken: deviceToken !== undefined ? deviceToken : state.deviceToken,
        })),
      unpair: () => set({ paired: false, deviceToken: null }),
      setLanguage: (language) => set({ language }),
      unlockAudio: () => set({ audioUnlocked: true }),
      setMicPermission: (micPermission) => set({ micPermission }),
      setDemoMode: (demoMode) => set({ demoMode }),
    }),
    {
      name: "eldershield-elder-store",
      partialize: (state) => ({
        elderId: state.elderId,
        elderName: state.elderName,
        language: state.language,
        paired: state.paired,
        deviceToken: state.deviceToken,
        micPermission: state.micPermission,
        demoMode: state.demoMode,
      }),
    }
  )
);
