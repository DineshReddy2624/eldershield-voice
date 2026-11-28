import { XCircle } from "lucide-react";
import { BigButton } from "@/components/ui/BigButton";

export interface CountdownProps {
  seconds: number;
  promptText: string;
  cancelLabel: string;
  onCancel: () => void;
}

export function Countdown({
  seconds,
  promptText,
  cancelLabel,
  onCancel,
}: CountdownProps) {
  return (
    <section className="flex flex-col items-center gap-6 rounded-3xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] p-6 text-center">
      <p className="text-[var(--font-elder-body)] font-bold">{promptText}</p>
      <div
        aria-live="assertive"
        className="flex h-36 w-36 items-center justify-center rounded-full bg-[var(--color-primary)] text-6xl font-extrabold text-white"
      >
        {seconds}
      </div>
      <BigButton
        icon={<XCircle className="h-9 w-9" />}
        label={cancelLabel}
        variant="neutral"
        onClick={onCancel}
      />
    </section>
  );
}
