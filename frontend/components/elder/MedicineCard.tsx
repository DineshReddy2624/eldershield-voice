import { Check, Clock } from "lucide-react";
import { BigButton } from "@/components/ui/BigButton";

export interface MedicineCardProps {
  question: string;
  label: string;
  takenText: string;
  laterText: string;
  onTaken: () => void;
  onLater: () => void;
}

export function MedicineCard({
  question,
  label,
  takenText,
  laterText,
  onTaken,
  onLater,
}: MedicineCardProps) {
  return (
    <section className="flex flex-col gap-5 rounded-3xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] p-6">
      <p className="text-[var(--font-elder-body)] font-bold">{question}</p>
      <p className="text-2xl font-semibold text-[var(--color-text-muted)]">
        {label}
      </p>
      <BigButton
        icon={<Check className="h-8 w-8" />}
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
    </section>
  );
}
