"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft, LogOut } from "lucide-react";
import { SetupStepper } from "@/components/family/SetupStepper";
import { logoutAdult } from "@/lib/api";
import { useElderStore } from "@/lib/store";

export default function FamilySetupPage() {
  const router = useRouter();
  const adultToken = useElderStore((s) => s.adultToken);
  const clearAdultSession = useElderStore((s) => s.clearAdultSession);

  async function handleLogout() {
    await logoutAdult().catch(() => {});
    clearAdultSession();
    router.push("/family/auth");
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-2xl flex-col gap-6 p-6">
      <div className="flex items-center justify-between gap-3">
        <h1 className="text-3xl font-extrabold">Family Setup</h1>
        <div className="flex items-center gap-3">
          <Link
            href="/family"
            className="flex min-h-[44px] items-center gap-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2 text-sm font-bold text-[var(--color-primary)]"
          >
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            <span>Dashboard</span>
          </Link>
          {adultToken && (
            <button
              type="button"
              onClick={handleLogout}
              className="flex min-h-[44px] items-center gap-2 rounded-xl bg-[var(--color-warn-bg)] px-3 py-2 text-sm font-bold text-[var(--color-warn)]"
            >
              <LogOut className="h-4 w-4" aria-hidden="true" />
              <span>Logout</span>
            </button>
          )}
        </div>
      </div>

      <SetupStepper />
    </main>
  );
}
