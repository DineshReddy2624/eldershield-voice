import Link from "next/link";
import { ShieldCheck, Users, Wrench } from "lucide-react";
import { PwaInstallBanner } from "@/components/ui/PwaInstallBanner";

export default function HomePage() {
  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col justify-center gap-6 p-6">
      <h1 className="text-4xl font-bold tracking-tight">ElderShield Voice</h1>
      <p className="text-xl text-[var(--color-text-muted)]">
        Voice-first safety and family check-in platform.
      </p>

      <div className="flex flex-col gap-4">
        <Link
          href="/elder"
          className="flex min-h-[72px] items-center justify-center gap-3 rounded-2xl bg-[var(--color-primary)] px-6 py-4 text-2xl font-bold text-white"
        >
          <ShieldCheck className="h-7 w-7" aria-hidden="true" />
          <span>Elder Screen</span>
        </Link>

        <Link
          href="/family"
          className="flex min-h-[72px] items-center justify-center gap-3 rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] px-6 py-4 text-2xl font-bold"
        >
          <Users className="h-7 w-7" aria-hidden="true" />
          <span>Family Dashboard</span>
        </Link>

        <Link
          href="/dev/incidents"
          className="flex min-h-[56px] items-center justify-center gap-2 rounded-xl bg-[var(--color-surface-muted)] px-4 py-3 text-lg font-semibold"
        >
          <Wrench className="h-5 w-5" aria-hidden="true" />
          <span>Dev: Mock Incidents Viewer</span>
        </Link>

        <PwaInstallBanner />
      </div>
    </main>
  );
}
