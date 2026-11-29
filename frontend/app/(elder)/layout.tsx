import type { ReactNode } from "react";
import { GlobalElderVoiceOverlay } from "@/components/elder/GlobalElderVoiceOverlay";

export default function ElderPortalLayout({ children }: { children: ReactNode }) {
  return (
    <>
      {children}
      <GlobalElderVoiceOverlay />
    </>
  );
}
