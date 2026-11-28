import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Info,
  Loader2,
  Mic,
  WifiOff,
} from "lucide-react";
import type { ElderState } from "@/lib/elderMachine";

export interface StateBannerProps {
  state: ElderState;
  text: string;
}

export function StateBanner({ state, text }: StateBannerProps) {
  const icon = (() => {
    switch (state) {
      case "listening":
        return <Mic className="h-9 w-9 shrink-0" aria-hidden="true" />;
      case "processing":
        return <Loader2 className="h-9 w-9 shrink-0 animate-spin" aria-hidden="true" />;
      case "sos_countdown":
      case "sos_active":
        return <Clock className="h-9 w-9 shrink-0" aria-hidden="true" />;
      case "sos_acknowledged":
      case "confirmed":
        return <CheckCircle2 className="h-9 w-9 shrink-0" aria-hidden="true" />;
      case "sos_failed":
      case "retry":
        return <AlertTriangle className="h-9 w-9 shrink-0" aria-hidden="true" />;
      case "offline_or_error":
        return <WifiOff className="h-9 w-9 shrink-0" aria-hidden="true" />;
      default:
        return <Info className="h-9 w-9 shrink-0" aria-hidden="true" />;
    }
  })();

  const toneClass = (() => {
    switch (state) {
      case "sos_acknowledged":
      case "confirmed":
        return "bg-[var(--color-safe)] text-[var(--color-text-inverse)] border-transparent";
      case "sos_failed":
      case "offline_or_error":
      case "retry":
        return "bg-[var(--color-warn-bg)] text-[var(--color-warn)] border-2 border-[var(--color-warn)]";
      case "sos_countdown":
      case "sos_active":
        return "bg-[var(--color-primary)] text-[var(--color-text-inverse)] border-transparent";
      default:
        return "bg-[var(--color-surface)] text-[var(--color-text)] border-2 border-[var(--color-border)]";
    }
  })();

  return (
    <div
      role="status"
      aria-live="polite"
      className={`flex min-h-[88px] w-full items-center gap-4 rounded-2xl px-5 py-4 text-[var(--font-elder-body)] font-bold leading-snug ${toneClass}`}
    >
      {icon}
      <span>{text}</span>
    </div>
  );
}
