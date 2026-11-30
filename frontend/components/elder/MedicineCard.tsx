import { Check, Clock, HelpCircle, Volume2 } from "lucide-react";
import { BigButton } from "@/components/ui/BigButton";

export interface MedicineCardProps {
  question: string;
  label: string;
  scheduledTime?: string;
  attemptCount?: number;
  spokenText?: string;
  takenText: string;
  laterText: string;
  busy?: boolean;
  onTaken: () => void;
  onLater: () => void;
  onSpeak?: () => void;
  onHelp?: () => void;
}

export function MedicineCard({
  question,
  label,
  scheduledTime,
  attemptCount,
  spokenText,
  takenText,
  laterText,
  busy = false,
  onTaken,
  onLater,
  onSpeak,
  onHelp,
}: MedicineCardProps) {
  return (
    <section className="flex flex-col gap-4 rounded-3xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] p-6">
      <div className="flex items-start justify-between gap-2">
        <div className="flex flex-col gap-1">
          {attemptCount && attemptCount > 1 ? (
            <span className="self-start rounded-full bg-[var(--color-warn-bg)] px-2.5 py-0.5 text-xs font-extrabold text-[var(--color-warn)]">
              Follow-up Reminder • Attempt #{attemptCount}
            </span>
          ) : null}
          <p className="text-3xl font-extrabold text-[var(--color-text)]">{label}</p>
          {scheduledTime ? (
            <p className="text-base font-bold text-[var(--color-brand)]">
              Scheduled: {scheduledTime}
            </p>
          ) : null}
          <p className="text-[var(--font-elder-body)] font-bold">
            {spokenText || question}
          </p>
        </div>
        {onSpeak && (
          <button
            type="button"
            onClick={onSpeak}
            aria-label="Speak reminder"
            className="inline-flex items-center gap-1.5 rounded-xl border-2 border-[var(--color-primary)] px-3 py-2.5 text-sm font-extrabold text-[var(--color-primary)]"
          >
            <Volume2 className="h-5 w-5" aria-hidden="true" />
            <span>Speak</span>
          </button>
        )}
      </div>
      <BigButton
        icon={<Check className="h-8 w-8" />}
        label={takenText}
        variant="safe"
        disabled={busy}
        onClick={onTaken}
      />
      <BigButton
        icon={<Clock className="h-8 w-8" />}
        label={laterText}
        variant="neutral"
        disabled={busy}
        onClick={onLater}
      />
      {onHelp && (
        <BigButton
          icon={<HelpCircle className="h-7 w-7" />}
          label="Help / SOS"
          variant="sos"
          disabled={busy}
          onClick={onHelp}
        />
      )}
    </section>
  );
}
