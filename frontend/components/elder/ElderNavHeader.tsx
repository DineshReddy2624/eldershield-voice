"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { ArrowLeft, Bell, BellOff, Home, Languages } from "lucide-react";
import { useElderStore } from "@/lib/store";
import { getElderNavLabels, resolveSafeElderBackRoute } from "@/lib/voice/navigation";
import { speakText } from "@/lib/voice/speechSynthesis";

export function ElderNavHeader() {
  const pathname = usePathname();
  const router = useRouter();
  const language = useElderStore((s) => s.language);
  const labels = getElderNavLabels(language);
  const isHome = pathname === "/elder";
  const backTarget = resolveSafeElderBackRoute(pathname);

  const [notifPerm, setNotifPerm] = useState<string>("default");
  const [swReady, setSwReady] = useState<boolean>(false);

  useEffect(() => {
    if (typeof Notification !== "undefined") {
      setNotifPerm(Notification.permission);
    } else {
      setNotifPerm("unsupported");
    }
    if (typeof navigator !== "undefined" && "serviceWorker" in navigator) {
      navigator.serviceWorker.ready
        .then(() => setSwReady(true))
        .catch(() => setSwReady(false));
    }
  }, []);

  async function handleEnableNotifications() {
    if (typeof Notification === "undefined") return;
    try {
      const result = await Notification.requestPermission();
      setNotifPerm(result);
      if (typeof navigator !== "undefined" && "serviceWorker" in navigator) {
        await navigator.serviceWorker.register("/sw.js").catch(() => {});
        await navigator.serviceWorker.ready.then(() => setSwReady(true)).catch(() => {});
      }
    } catch {
      setNotifPerm(Notification.permission);
    }
  }

  return (
    <header
      aria-label="Elder Portal Navigation"
      className="sticky top-0 z-40 border-b-2 border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2 shadow-sm"
    >
      <div className="mx-auto flex max-w-3xl flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          {!isHome && (
            <button
              type="button"
              onClick={() => {
                speakText(labels.backSpoken, language).catch(() => {});
                router.push(backTarget);
              }}
              aria-label={labels.back}
              className="flex min-h-[48px] items-center gap-2 rounded-xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] px-4 py-2 text-lg font-extrabold text-[var(--color-text)] focus:outline-none focus:ring-4 focus:ring-[var(--color-primary)]"
            >
              <ArrowLeft className="h-5 w-5" aria-hidden="true" />
              <span>{labels.back}</span>
            </button>
          )}

          <button
            type="button"
            onClick={() => {
              speakText(labels.homeSpoken, language).catch(() => {});
              router.push("/elder");
            }}
            aria-label={labels.home}
            className="flex min-h-[48px] items-center gap-2 rounded-xl bg-[var(--color-primary)] px-4 py-2 text-lg font-extrabold text-white focus:outline-none focus:ring-4 focus:ring-[var(--color-primary)]"
          >
            <Home className="h-5 w-5" aria-hidden="true" />
            <span>{labels.home}</span>
          </button>
        </div>

        <div className="flex items-center gap-2">
          <Link
            href="/elder/language"
            aria-label={`Language ${language.toUpperCase()}`}
            className="flex min-h-[44px] items-center gap-1.5 rounded-xl border-2 border-[var(--color-border)] bg-[var(--color-surface-muted)] px-3 py-1.5 text-sm font-extrabold text-[var(--color-text)] focus:outline-none focus:ring-4 focus:ring-[var(--color-primary)]"
          >
            <Languages className="h-4 w-4" aria-hidden="true" />
            <span>{language.toUpperCase()}</span>
          </Link>

          {notifPerm === "default" ? (
            <button
              type="button"
              onClick={handleEnableNotifications}
              className="flex min-h-[44px] items-center gap-1.5 rounded-xl border-2 border-[var(--color-primary)] bg-[var(--color-surface)] px-3 py-1.5 text-sm font-extrabold text-[var(--color-primary)] focus:outline-none focus:ring-4 focus:ring-[var(--color-primary)]"
            >
              <Bell className="h-4 w-4" aria-hidden="true" />
              <span>{labels.enableAlerts}</span>
            </button>
          ) : notifPerm === "granted" ? (
            <span
              title={swReady ? "Service Worker ready" : "Browser notifications enabled"}
              className="inline-flex min-h-[44px] items-center gap-1.5 rounded-xl bg-[var(--color-safe-bg)] px-3 py-1.5 text-xs font-extrabold text-[var(--color-safe)]"
            >
              <Bell className="h-4 w-4" aria-hidden="true" />
              <span>{labels.alertsOn}</span>
            </span>
          ) : (
            <span className="inline-flex min-h-[44px] items-center gap-1.5 rounded-xl bg-[var(--color-warn-bg)] px-3 py-1.5 text-xs font-extrabold text-[var(--color-warn)]">
              <BellOff className="h-4 w-4" aria-hidden="true" />
              <span>{labels.alertsBlocked}</span>
            </span>
          )}
        </div>
      </div>
    </header>
  );
}
