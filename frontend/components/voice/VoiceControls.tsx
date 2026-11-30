"use client";

import { Check, Languages, RotateCcw, Volume2, X } from "lucide-react";
import Link from "next/link";

interface VoiceControlsProps {
  speechRate: "normal" | "slow";
  hasReply: boolean;
  awaitingConfirmation: boolean;
  onRepeat: () => void;
  onToggleSlow: () => void;
  onConfirm: () => void;
  onCancel: () => void;
}

export function VoiceControls({
  speechRate,
  hasReply,
  awaitingConfirmation,
  onRepeat,
  onToggleSlow,
  onConfirm,
  onCancel,
}: VoiceControlsProps) {
  return (
    <div className="flex flex-col gap-3">
      {awaitingConfirmation && (
        <div className="grid grid-cols-2 gap-3">
          <button
            type="button"
            onClick={onConfirm}
            className="flex min-h-[68px] items-center justify-center gap-2 rounded-2xl bg-[var(--color-safe)] px-4 py-3 text-2xl font-extrabold text-white"
          >
            <Check className="h-7 w-7" aria-hidden="true" />
            <span>Yes / Confirm</span>
          </button>
          <button
            type="button"
            onClick={onCancel}
            className="flex min-h-[68px] items-center justify-center gap-2 rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] px-4 py-3 text-2xl font-extrabold"
          >
            <X className="h-7 w-7" aria-hidden="true" />
            <span>No / Cancel</span>
          </button>
        </div>
      )}

      <div className="grid grid-cols-3 gap-2">
        <button
          type="button"
          onClick={onRepeat}
          disabled={!hasReply}
          className="flex min-h-[56px] items-center justify-center gap-2 rounded-xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2 text-base font-bold disabled:opacity-50"
        >
          <RotateCcw className="h-5 w-5" aria-hidden="true" />
          <span>Repeat</span>
        </button>

        <button
          type="button"
          onClick={onToggleSlow}
          className={`flex min-h-[56px] items-center justify-center gap-2 rounded-xl border-2 px-3 py-2 text-base font-bold ${
            speechRate === "slow"
              ? "border-[var(--color-primary)] bg-[var(--color-primary)] text-white"
              : "border-[var(--color-border)] bg-[var(--color-surface)]"
          }`}
        >
          <Volume2 className="h-5 w-5" aria-hidden="true" />
          <span>{speechRate === "slow" ? "Slow: ON" : "Speak Slower"}</span>
        </button>

        <Link
          href="/elder/language"
          className="flex min-h-[56px] items-center justify-center gap-2 rounded-xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2 text-base font-bold"
        >
          <Languages className="h-5 w-5" aria-hidden="true" />
          <span>Language</span>
        </Link>
      </div>
    </div>
  );
}
