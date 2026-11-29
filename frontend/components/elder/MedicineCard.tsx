import { Check, Clock, Pill, ShieldAlert, Volume2 } from "lucide-react";
import { BigButton } from "@/components/ui/BigButton";

interface MedicineCardProps {
  question: string;
  label: string;
  scheduledTime?: string;
  takenText: string;
  laterText: string;
  helpText?: string;
  onTaken: () => void;
  onLater: () => void;
  onHelp?: () => void;
  onSpeak?: () => void;
}

export function MedicineCard({
  question,
  label,
  scheduledTime,
  takenText,
  laterText,
  helpText = "I need help",
  onTaken,
  onLater,
  onHelp,
  onSpeak,
}: MedicineCardProps) {
  return (
    <div className="flex flex-col gap-4 rounded-2xl border-2 border-[var(--color-primary)] bg-[var(--color-surface)] p-6 shadow-md">
      <div className="flex items-center justify-between gap-2">
        <span className="inline-flex items-center gap-2 rounded-lg bg-[var(--color-primary)] px-3 py-1 text-sm font-extrabold uppercase tracking-wider text-white">
          <Pill className="h-4 w-4" aria-hidden="true" />
          <span>Medicine Reminder</span>
        </span>
        {scheduledTime && (
          <span className="text-lg font-extrabold text-[var(--color-text-muted)]">
            {scheduledTime}
          </span>
        )}
      </div>

      <p className="text-[var(--font-elder-title)] font-extrabold leading-tight">
        {label}
      </p>

      <p className="text-2xl font-bold text-[var(--color-text-muted)]">
        {question}
      </p>

      {onSpeak && (
        <button
          type="button"
          onClick={onSpeak}
          className="inline-flex items-center justify-center gap-2 self-start rounded-xl border border-[var(--color-border)] px-4 py-2 text-base font-bold text-[var(--color-primary)]"
        >
          <Volume2 className="h-5 w-5" aria-hidden="true" />
          <span>Hear Reminder Again</span>
        </button>
      )}

      <div className="flex flex-col gap-3">
        <BigButton
          icon={<Check className="h-9 w-9" />}
          label={takenText}
          variant="safe"
          onClick={onTaken}
        />
        <BigButton
          icon={<Clock className="h-8 w-8" />}
          label={laterText}
          variant="neutral"
          onClick={onLater}
        />
        {onHelp && (
          <BigButton
            icon={<ShieldAlert className="h-8 w-8" />}
            label={helpText}
            variant="sos"
            onClick={onHelp}
          />
        )}
      </div>
    </div>
  );
}
