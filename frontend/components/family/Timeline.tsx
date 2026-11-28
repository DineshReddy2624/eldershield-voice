"use client";

import { useEffect, useState } from "react";
import {
  AlertTriangle,
  BellRing,
  CheckCircle2,
  Clock,
  PhoneOff,
  XCircle,
} from "lucide-react";
import type { Incident } from "@/lib/api-types";

function formatDuration(ms: number): string {
  const totalSec = Math.max(0, Math.floor(ms / 1000));
  const mins = Math.floor(totalSec / 60);
  const secs = totalSec % 60;
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

function getEventIcon(type: Incident["events"][number]["type"]) {
  switch (type) {
    case "sos_raised":
      return <AlertTriangle className="h-5 w-5 text-[var(--color-sos)]" aria-hidden="true" />;
    case "contact_alerted":
      return <BellRing className="h-5 w-5 text-[var(--color-primary)]" aria-hidden="true" />;
    case "no_response":
      return <PhoneOff className="h-5 w-5 text-[var(--color-warn)]" aria-hidden="true" />;
    case "acknowledged":
      return <CheckCircle2 className="h-5 w-5 text-[var(--color-safe)]" aria-hidden="true" />;
    case "cancelled":
    case "failed":
      return <XCircle className="h-5 w-5 text-[var(--color-text-muted)]" aria-hidden="true" />;
  }
}

export interface TimelineProps {
  incident: Incident;
}

export function Timeline({ incident }: TimelineProps) {
  const [now, setNow] = useState(() => Date.now());
  const isRunning = incident.status === "active" || incident.status === "countdown";

  useEffect(() => {
    if (!isRunning) return;
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, [isRunning]);

  const startedAt = new Date(incident.created_at).getTime();
  const lastEventAt =
    incident.events.length > 0
      ? new Date(incident.events[incident.events.length - 1].timestamp).getTime()
      : startedAt;
  const elapsedMs = (isRunning ? now : lastEventAt) - startedAt;

  return (
    <section className="rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b border-[var(--color-surface-muted)] pb-3">
        <div>
          <h3 className="text-xl font-bold">SOS Timeline</h3>
          <p className="text-sm text-[var(--color-text-muted)]">
            Status: <span className="font-bold uppercase">{incident.status}</span>
            {incident.acknowledged_by ? ` · ${incident.acknowledged_by}` : ""}
          </p>
        </div>

        <div className="flex items-center gap-2 rounded-xl bg-[var(--color-surface-muted)] px-3 py-2 font-mono text-base font-bold">
          <Clock className="h-4 w-4" aria-hidden="true" />
          <span>{formatDuration(elapsedMs)}</span>
        </div>
      </div>

      <ol className="flex flex-col gap-4">
        {incident.events.map((ev) => (
          <li key={ev.id} className="flex items-start gap-3">
            <div className="mt-0.5 rounded-full bg-[var(--color-surface-muted)] p-2">
              {getEventIcon(ev.type)}
            </div>
            <div className="flex-1">
              <p className="text-base font-bold">{ev.message}</p>
              <p className="text-sm text-[var(--color-text-muted)]">
                {new Date(ev.timestamp).toLocaleTimeString([], {
                  hour: "2-digit",
                  minute: "2-digit",
                  second: "2-digit",
                })}
              </p>
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}
