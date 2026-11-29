import { CheckCircle2, Clock, HelpCircle } from "lucide-react";
import type { Schedule } from "@/lib/api-types";

interface StatusCardProps {
  schedule: Schedule;
}

export function StatusCard({ schedule }: StatusCardProps) {
  const statusConfig = {
    pending: {
      label: "Pending",
      bg: "bg-[var(--color-surface-muted)]",
      text: "text-[var(--color-text)]",
      Icon: Clock,
    },
    taken: {
      label: "Taken",
      bg: "bg-[var(--color-safe-bg)]",
      text: "text-[var(--color-safe)]",
      Icon: CheckCircle2,
    },
    later: {
      label: "Deferred (Later)",
      bg: "bg-[var(--color-warn-bg)]",
      text: "text-[var(--color-warn)]",
      Icon: Clock,
    },
    safe: {
      label: "Safe",
      bg: "bg-[var(--color-safe-bg)]",
      text: "text-[var(--color-safe)]",
      Icon: CheckCircle2,
    },
  }[schedule.status] ?? {
    label: schedule.status,
    bg: "bg-[var(--color-surface-muted)]",
    text: "text-[var(--color-text)]",
    Icon: HelpCircle,
  };

  const Icon = statusConfig.Icon;

  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] px-4 py-3">
      <div>
        <p className="text-lg font-bold">
          {schedule.type === "medicine" ? "Medicine" : "Check-in"}: {schedule.label}
        </p>
        <p className="text-sm text-[var(--color-text-muted)]">
          Scheduled: {schedule.time_of_day}
          {schedule.response_method ? ` · Via: ${schedule.response_method}` : ""}
          {schedule.delivery_status ? ` · Delivery: ${schedule.delivery_status}` : ""}
          {typeof schedule.retry_count === "number" && schedule.retry_count > 0
            ? ` · Retries: ${schedule.retry_count}`
            : ""}
        </p>
      </div>
      <span
        className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-bold ${statusConfig.bg} ${statusConfig.text}`}
      >
        <Icon className="h-4 w-4" aria-hidden="true" />
        <span>{statusConfig.label}</span>
      </span>
    </div>
  );
}
