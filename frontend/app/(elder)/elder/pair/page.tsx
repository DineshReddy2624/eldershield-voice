"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Link2 } from "lucide-react";
import { BigButton } from "@/components/ui/BigButton";
import { pairElderDevice } from "@/lib/api";
import { useElderStore } from "@/lib/store";

export default function ElderPairPage() {
  const router = useRouter();
  const setElder = useElderStore((s) => s.setElder);
  const [code, setCode] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handlePair(e: React.FormEvent) {
    e.preventDefault();
    const cleaned = code.trim();
    if (cleaned.length < 4) {
      setError("Please enter the pairing code from your family.");
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const res = await pairElderDevice(cleaned);
      if (!res.paired || !res.elder) {
        setError("Invalid pairing code. Please check and try again.");
        setLoading(false);
        return;
      }
      setElder(res.elder.id, res.elder.name, res.elder.language, true, res.access_token);
      router.push("/elder");
    } catch {
      setError("Could not connect to server. Please try again.");
      setLoading(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col justify-center gap-6 p-6">
      <h1 className="text-[var(--font-elder-title)] font-extrabold">
        Pair This Phone
      </h1>
      <p className="text-[var(--font-elder-body)] text-[var(--color-text-muted)]">
        Enter the code shown on your family&apos;s setup screen.
      </p>

      <form onSubmit={handlePair} className="flex flex-col gap-5">
        <label className="flex flex-col gap-2">
          <span className="text-2xl font-bold">Pairing Code</span>
          <input
            type="text"
            inputMode="numeric"
            autoComplete="one-time-code"
            value={code}
            onChange={(e) => setCode(e.target.value)}
            placeholder="DEMO-PAIR-1001"
            className="min-h-[76px] w-full rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] px-5 text-center font-mono text-4xl font-extrabold tracking-widest"
          />
        </label>

        {error && (
          <p className="rounded-xl bg-[var(--color-warn-bg)] p-4 text-2xl font-bold text-[var(--color-warn)]">
            {error}
          </p>
        )}

        <BigButton
          type="submit"
          icon={<Link2 className="h-9 w-9" />}
          label={loading ? "Pairing..." : "Connect Phone"}
          variant="primary"
          disabled={loading}
        />
      </form>
    </main>
  );
}
