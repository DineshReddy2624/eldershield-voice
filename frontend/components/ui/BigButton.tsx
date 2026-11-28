import type { ButtonHTMLAttributes, ReactNode } from "react";

type Variant = "primary" | "sos" | "safe" | "neutral" | "warn";

const VARIANT_CLASSES: Record<Variant, string> = {
  primary:
    "bg-[var(--color-primary)] hover:bg-[var(--color-primary-hover)] text-[var(--color-text-inverse)] border-transparent",
  sos: "bg-[var(--color-sos)] hover:bg-[var(--color-sos-hover)] text-[var(--color-text-inverse)] border-transparent",
  safe: "bg-[var(--color-safe)] hover:bg-[var(--color-safe-hover)] text-[var(--color-text-inverse)] border-transparent",
  neutral:
    "bg-[var(--color-surface)] hover:bg-[var(--color-surface-muted)] text-[var(--color-text)] border-2 border-[var(--color-border)]",
  warn: "bg-[var(--color-warn-bg)] text-[var(--color-warn)] border-2 border-[var(--color-warn)]",
};

export interface BigButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  icon: ReactNode;
  label: string;
  variant?: Variant;
}

export function BigButton({
  icon,
  label,
  variant = "primary",
  className = "",
  type = "button",
  ...rest
}: BigButtonProps) {
  return (
    <button
      type={type}
      className={`flex min-h-[72px] w-full items-center justify-center gap-3 rounded-2xl px-6 py-4 text-[var(--font-elder-body)] font-bold leading-tight transition-colors disabled:opacity-60 ${VARIANT_CLASSES[variant]} ${className}`}
      {...rest}
    >
      <span className="shrink-0" aria-hidden="true">
        {icon}
      </span>
      <span>{label}</span>
    </button>
  );
}
