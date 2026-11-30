"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Clock } from "lucide-react";
import { getElderCheckinStatus } from "../../lib/api";
import { formatCheckinDisplay, type CheckinStatusData } from "../../lib/checkinDisplay";

export function CheckinStatusCard({
  elderId,
  refreshKey,
}: {
  elderId: string;
  refreshKey: number;
}) {
  const [statusData, setStatusData] = useState<CheckinStatusData | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!elderId) return;
    let active = true;
    getElderCheckinStatus(elderId)
      .then((res) => {
        if (!active) return;
        setStatusData(res as unknown as CheckinStatusData);
        setError(null);
      })
      .catch((err) => {
        if (!active) return;
        setStatusData(null);
        setError((err as Error).message || "Could not load check-in status");
      });
    return () => {
      active = false;
    };
  }, [elderId, refreshKey]);

  if (error) {
    return (
      <div className="rounded-2xl border-2 border-[var(--color-warn)] bg-[var(--color-warn-bg)] p-4 text-sm font-bold text-[var(--color-warn)]">
        Could not refresh check-in status: {error}
      </div>
    );
  }

  if (!statusData) return null;
  const badge = formatCheckinDisplay(statusData);
  const Icon =
    badge.label === "SAFE"
      ? CheckCircle2
      : badge.label === "HELP REQUESTED" || badge.label === "MISSED CHECK-IN"
        ? AlertTriangle
        : Clock;

  return (
    <div className="rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] p-4 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="inline-flex items-center gap-2 text-base font-extrabold">
          <Icon className="h-5 w-5" aria-hidden="true" />
          <span>Daily Safety Check-in</span>
        </span>
        <span className={`rounded-lg px-2.5 py-1 text-xs font-extrabold ${badge.tone}`}>
          {badge.label}
        </span>
      </div>
      {statusData.responded_at && (
        <p className="mt-1.5 text-xs text-[var(--color-text-muted)]">
          Updated at:{" "}
          {new Date(statusData.responded_at).toLocaleTimeString([], {
            hour: "2-digit",
            minute: "2-digit",
          })}
        </p>
      )}
    </div>
  );
}
