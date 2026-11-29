"use client";

import Link from "next/link";
import { Languages, ShieldCheck, Users } from "lucide-react";
import { PwaInstallBanner } from "@/components/ui/PwaInstallBanner";
import { useElderStore } from "@/lib/store";
import { SUPPORTED_LANGUAGES } from "@/lib/voice/languageManager";

export default function HomePage() {
  const language = useElderStore((s) => s.language);
  const setLanguage = useElderStore((s) => s.setLanguage);
  const adultToken = useElderStore((s) => s.adultToken);
  const elderDeviceToken = useElderStore((s) => s.elderDeviceToken);

  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col justify-center gap-6 p-6">
      <header className="flex flex-col gap-2">
        <h1 className="text-4xl font-extrabold tracking-tight">ElderShield Voice</h1>
        <p className="text-xl text-[var(--color-text-muted)]">
          Multilingual, voice-first elderly safety and family assistance platform.
        </p>
      </header>

      <section className="flex flex-col gap-3 rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] p-4">
        <div className="flex items-center gap-2 text-base font-bold">
          <Languages className="h-5 w-5 text-[var(--color-primary)]" aria-hidden="true" />
          <span>Select Preferred Language</span>
        </div>
        <div className="grid grid-cols-2 gap-2">
          {SUPPORTED_LANGUAGES.map((lang) => (
            <button
              key={lang.code}
              type="button"
              onClick={() => setLanguage(lang.code)}
              className={`flex min-h-[56px] items-center justify-between rounded-xl border-2 px-4 py-2 text-left font-bold ${
                language === lang.code
                  ? "border-[var(--color-primary)] bg-[var(--color-primary)] text-white"
                  : "border-[var(--color-border)] bg-[var(--color-surface)]"
              }`}
            >
              <span>{lang.nativeName}</span>
              <span className="text-xs opacity-80">{lang.name}</span>
            </button>
          ))}
        </div>
      </section>

      <div className="flex flex-col gap-4">
        <Link
          href={elderDeviceToken ? "/elder" : "/elder/pair"}
          className="flex min-h-[76px] items-center justify-center gap-3 rounded-2xl bg-[var(--color-primary)] px-6 py-4 text-2xl font-bold text-white"
        >
          <ShieldCheck className="h-7 w-7" aria-hidden="true" />
          <span>Elder Portal</span>
        </Link>

        <Link
          href={adultToken ? "/family" : "/family/auth"}
          className="flex min-h-[76px] items-center justify-center gap-3 rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] px-6 py-4 text-2xl font-bold"
        >
          <Users className="h-7 w-7" aria-hidden="true" />
          <span>Adult Portal</span>
        </Link>

        <PwaInstallBanner />
      </div>
    </main>
  );
}
