export interface CheckinStatusData {
  id: number | null;
  elder_id: number;
  status: "PENDING" | "SAFE" | "UNCONFIRMED" | "NOT_SCHEDULED";
  status_label: string;
  responded_at?: string | null;
  help_requested?: boolean;
}

export function formatCheckinDisplay(data: CheckinStatusData): {
  label: "SAFE" | "NOT SAFE" | "HELP REQUESTED" | "AWAITING CHECK-IN" | "MISSED CHECK-IN";
  tone: string;
} {
  if (data.status === "SAFE") {
    return {
      label: "SAFE",
      tone: "bg-[var(--color-safe-bg)] text-[var(--color-safe)]",
    };
  }
  if (data.status === "UNCONFIRMED" && data.help_requested) {
    return {
      label: "HELP REQUESTED",
      tone: "bg-[var(--color-danger)] text-white",
    };
  }
  if (data.status === "UNCONFIRMED") {
    return {
      label: "MISSED CHECK-IN",
      tone: "bg-[var(--color-warn-bg)] text-[var(--color-warn)]",
    };
  }
  return {
    label: "AWAITING CHECK-IN",
    tone: "bg-[var(--color-surface-muted)] text-[var(--color-text)]",
  };
}
