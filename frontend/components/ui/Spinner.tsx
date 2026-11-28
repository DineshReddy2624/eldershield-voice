import { Loader2 } from "lucide-react";

export function Spinner({ label = "Loading..." }: { label?: string }) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="flex items-center gap-3 text-lg font-bold text-[var(--color-text)]"
    >
      <Loader2 className="h-6 w-6 animate-spin" aria-hidden="true" />
      <span>{label}</span>
    </div>
  );
}
