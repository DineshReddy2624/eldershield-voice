import type { ReactNode } from "react";
import { ElderNavHeader } from "@/components/elder/ElderNavHeader";
import { GlobalElderVoiceOverlay } from "@/components/elder/GlobalElderVoiceOverlay";

export default function ElderPortalLayout({ children }: { children: ReactNode }) {
  return (
    <>
      <ElderNavHeader />
      {children}
      <GlobalElderVoiceOverlay />
    </>
  );
}
