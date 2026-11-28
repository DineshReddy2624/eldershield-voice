import { ShieldAlert } from "lucide-react";

export interface SosButtonProps {
  label: string;
  onPress: () => void;
  disabled?: boolean;
}

export function SosButton({ label, onPress, disabled }: SosButtonProps) {
  return (
    <button
      type="button"
      onClick={onPress}
      disabled={disabled}
      className="flex min-h-[42vh] w-full flex-col items-center justify-center gap-4 rounded-3xl bg-[var(--color-sos)] px-6 py-8 text-[var(--font-elder-title)] font-extrabold text-[var(--color-text-inverse)] shadow-md transition-colors hover:bg-[var(--color-sos-hover)] active:scale-[0.99] disabled:opacity-60"
    >
      <ShieldAlert className="h-16 w-16 shrink-0" aria-hidden="true" />
      <span className="text-center leading-tight">{label}</span>
    </button>
  );
}
