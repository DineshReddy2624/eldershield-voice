"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { ArrowLeft } from "lucide-react";
import { SetupStepper } from "@/components/family/SetupStepper";
import { useAuthStore } from "@/lib/store";

export default function FamilySetupPage() {
  const router = useRouter();
  const accessToken = useAuthStore((s) => s.accessToken);

  useEffect(() => {
    if (!accessToken) {
      router.replace("/family/login");
    }
  }, [accessToken, router]);

  if (!accessToken) return null;

  return (
    <main className="mx-auto flex min-h-screen max-w-2xl flex-col gap-6 p-6">
      <div className="flex items-center justify-between">
        <h1 className="text-3xl font-extrabold">Family Setup</h1>
        <Link
          href="/family"
          className="flex min-h-[44px] items-center gap-2 text-base font-bold text-[var(--color-primary)]"
        >
          <ArrowLeft className="h-5 w-5" aria-hidden="true" />
          <span>Dashboard</span>
        </Link>
      </div>

      <SetupStepper />
    </main>
  );
}
