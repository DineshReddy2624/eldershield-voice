"use client";

import { CheckCircle2, AlertTriangle, X } from "lucide-react";

export interface ToastProps {
  message: string;
  tone?: "info" | "warn" | "safe";
  onDismiss: () => void;
}

export function Toast({ message, tone = "info", onDismiss }: ToastProps) {
  const toneClass =
    tone === "safe"
      ? "bg-[var(--color-safe)] text-white"
      : tone === "warn"
      ? "bg-[var(--color-warn-bg)] text-[var(--color-warn)] border-2 border-[var(--color-warn)]"
      : "bg-[var(--color-primary)] text-white";

  return (
    <div
      role="status"
      aria-live="polite"
      className={`fixed bottom-4 left-4 right-4 z-50 mx-auto flex max-w-xl items-center justify-between gap-3 rounded-2xl px-5 py-4 shadow-lg ${toneClass}`}
    >
      <div className="flex items-center gap-3 text-lg font-bold">
        {tone === "warn" ? (
          <AlertTriangle className="h-6 w-6 shrink-0" aria-hidden="true" />
        ) : (
          <CheckCircle2 className="h-6 w-6 shrink-0" aria-hidden="true" />
        )}
        <span>{message}</span>
      </div>
      <button
        type="button"
        onClick={onDismiss}
        aria-label="Dismiss notification"
        className="flex min-h-[44px] min-w-[44px] items-center justify-center rounded-xl border border-current/30 px-2"
      >
        <X className="h-5 w-5" aria-hidden="true" />
      </button>
    </div>
  );
}
