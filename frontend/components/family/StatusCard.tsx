import { CheckCircle2, Clock, Pill, ShieldCheck } from "lucide-react";
import type { Schedule } from "@/lib/api-types";

export interface StatusCardProps {
  schedule: Schedule;
}

export function StatusCard({ schedule }: StatusCardProps) {
  const isDone = schedule.status === "taken" || schedule.status === "safe";

  return (
    <div className="flex items-center justify-between gap-4 rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] p-4">
      <div className="flex items-center gap-3">
        {schedule.type === "medicine" ? (
          <Pill className="h-6 w-6 text-[var(--color-primary)]" aria-hidden="true" />
        ) : (
          <ShieldCheck className="h-6 w-6 text-[var(--color-safe)]" aria-hidden="true" />
        )}
        <div>
          <p className="text-lg font-bold">{schedule.label}</p>
          <p className="text-sm text-[var(--color-text-muted)]">
            Scheduled: {schedule.time_of_day}
          </p>
        </div>
      </div>

      <div
        className={`flex items-center gap-1.5 rounded-xl px-3 py-2 text-sm font-bold uppercase ${
          isDone
            ? "bg-[var(--color-safe)] text-white"
            : "bg-[var(--color-surface-muted)] text-[var(--color-text)]"
        }`}
      >
        {isDone ? (
          <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
        ) : (
          <Clock className="h-4 w-4" aria-hidden="true" />
        )}
        <span>{schedule.status}</span>
      </div>
    </div>
  );
}
