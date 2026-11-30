"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  Bell,
  ExternalLink,
  HandHeart,
  LogOut,
  PhoneCall,
  RefreshCw,
  RotateCcw,
  Settings,
  ShieldCheck,
  ShieldOff,
  Timer,
  Wifi,
  WifiOff,
} from "lucide-react";
import { CheckinStatusCard } from "@/components/family/CheckinStatusCard";
import { MedicineStatusPanel } from "@/components/family/MedicineStatusPanel";
import { NotificationsPanel } from "@/components/family/NotificationsPanel";
import { StatusCard } from "@/components/family/StatusCard";
import { Timeline } from "@/components/family/Timeline";
import { VoiceAssistant } from "@/components/voice/VoiceAssistant";
import { BigButton } from "@/components/ui/BigButton";
import { Toast } from "@/components/ui/Toast";
import {
  listElderDevices,
  listElders,
  logoutUser,
  removeElderDevice,
  resetDemoState,
  respondToIncident,
  updateElder,
  USE_MOCKS,
  type ElderDeviceItem,
} from "@/lib/api";
import { isIosNonStandalone, subscribeFamilyPush } from "@/lib/push";
import { useAuthStore, useElderStore } from "@/lib/store";
import { useIncidentStream } from "@/lib/useIncidentStream";

export default function FamilyDashboardPage() {
  const router = useRouter();
  const accessToken = useAuthStore((s) => s.accessToken);
  const authUser = useAuthStore((s) => s.user);
  const logout = useAuthStore((s) => s.logout);

  const elderId = useElderStore((s) => s.elderId);
  const setElder = useElderStore((s) => s.setElder);
  const demoMode = useElderStore((s) => s.demoMode);
  const setDemoMode = useElderStore((s) => s.setDemoMode);
  const { data, status, isReconnecting, error, refresh } =
    useIncidentStream(elderId, Boolean(accessToken));
  const [notifRefreshKey, setNotifRefreshKey] = useState(0);
  useEffect(() => {
    setNotifRefreshKey((k) => k + 1);
  }, [data]);
  const numericElderId = Number(elderId.replace(/\D/g, "") || "1");

  useEffect(() => {
    if (!accessToken) {
      router.replace("/family/login");
      return;
    }
    listElders()
      .then((elders) => {
        const first = elders[0];
        if (first && first.id !== elderId) {
          setElder(first.id, first.name, first.language, false);
        }
      })
      .catch(() => {});
  }, [accessToken, elderId, router, setElder]);

  async function handleLogout() {
    await logoutUser().catch(() => {});
    logout();
    router.replace("/family/login");
  }

  const [pushMessage, setPushMessage] = useState<string | null>(null);
  const [togglingShare, setTogglingShare] = useState(false);
  const [resetting, setResetting] = useState(false);
  const [acknowledging, setAcknowledging] = useState(false);
  const [toast, setToast] = useState<string | null>(null);
  const [devices, setDevices] = useState<ElderDeviceItem[]>([]);
  const [removingDeviceId, setRemovingDeviceId] = useState<number | null>(null);
  const iosWarning = isIosNonStandalone();

  useEffect(() => {
    if (!accessToken || !numericElderId) return;
    listElderDevices(numericElderId)
      .then((rows) => setDevices(rows.filter((d) => d.is_active)))
      .catch(() => {});
  }, [accessToken, numericElderId, notifRefreshKey]);

  async function handleRemoveDevice(deviceId: number) {
    if (!numericElderId) return;
    setRemovingDeviceId(deviceId);
    try {
      await removeElderDevice(numericElderId, deviceId);
      setDevices((prev) => prev.filter((d) => d.id !== deviceId));
      setToast("Elder phone removed. You can now pair a new phone from Setup.");
    } finally {
      setRemovingDeviceId(null);
    }
  }

  if (!accessToken) return null;

  const latestIncident = data?.incidents[0];
  const hasUrgentSos =
    latestIncident?.status === "active" || latestIncident?.status === "countdown";
  const sharingEnabled = data?.elder.sharing_enabled ?? true;

  async function handleUrgentAck() {
    if (!latestIncident) return;
    setAcknowledging(true);
    try {
      await respondToIncident(latestIncident.id, "Family Member");
      await refresh();
      setToast("Acknowledged: Elder has been notified that you are on it.");
    } finally {
      setAcknowledging(false);
    }
  }

  async function handleResetDemo() {
    setResetting(true);
    try {
      await resetDemoState();
      await refresh();
      setToast("Demo data reset to initial state.");
    } finally {
      setResetting(false);
    }
  }

  async function handleEnablePush() {
    const res = await subscribeFamilyPush();
    setPushMessage(res.message);
  }

  async function handleToggleSharing() {
    if (!data?.elder) return;
    setTogglingShare(true);
    try {
      await updateElder(data.elder.id, {
        sharing_enabled: !sharingEnabled,
      });
      await refresh();
    } finally {
      setTogglingShare(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-2xl flex-col gap-6 p-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-3xl font-extrabold">Family Dashboard</h1>
          <p className="text-sm font-semibold text-[var(--color-text-muted)]">
            Signed in as {authUser?.full_name ?? "Family Member"}
          </p>
          <div className="mt-1 flex items-center gap-2 text-sm text-[var(--color-text-muted)]">
            {isReconnecting ? (
              <span className="inline-flex items-center gap-1 rounded-lg bg-[var(--color-warn-bg)] px-2.5 py-1 font-bold text-[var(--color-warn)]">
                <WifiOff className="h-4 w-4" aria-hidden="true" />
                <span>Reconnecting...</span>
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 font-semibold">
                <Wifi className="h-4 w-4 text-[var(--color-safe)]" aria-hidden="true" />
                <span>
                  {status === "live" ? "Live" : "Syncing"} ·{" "}
                  {data?.elder.name ?? "Elder"}
                </span>
              </span>
            )}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={refresh}
            className="flex min-h-[44px] items-center gap-2 rounded-xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2 text-sm font-bold"
          >
            <RefreshCw className="h-4 w-4" aria-hidden="true" />
            <span>Refresh</span>
          </button>
          <button
            type="button"
            onClick={handleEnablePush}
            className="flex min-h-[44px] items-center gap-2 rounded-xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2 text-sm font-bold"
          >
            <Bell className="h-4 w-4" aria-hidden="true" />
            <span>Alerts</span>
          </button>
          <Link
            href="/family/setup"
            className="flex min-h-[44px] items-center gap-2 rounded-xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2 text-sm font-bold"
          >
            <Settings className="h-4 w-4" aria-hidden="true" />
            <span>Setup</span>
          </Link>
          {USE_MOCKS && (
            <Link
              href="/ack/demo-token"
              className="flex min-h-[44px] items-center gap-2 rounded-xl bg-[var(--color-primary)] px-3 py-2 text-sm font-bold text-white"
            >
              <ExternalLink className="h-4 w-4" aria-hidden="true" />
              <span>Ack Link</span>
            </Link>
          )}
          <button
            type="button"
            role="switch"
            aria-checked={!sharingEnabled}
            disabled={togglingShare}
            onClick={handleToggleSharing}
            className={`flex min-h-[44px] items-center gap-2 rounded-xl border-2 px-3 py-2 text-sm font-bold ${
              sharingEnabled
                ? "border-[var(--color-safe)] bg-[var(--color-surface)] text-[var(--color-text)]"
                : "border-[var(--color-warn)] bg-[var(--color-warn-bg)] text-[var(--color-warn)]"
            }`}
          >
            {sharingEnabled ? (
              <ShieldCheck className="h-4 w-4 text-[var(--color-safe)]" aria-hidden="true" />
            ) : (
              <ShieldOff className="h-4 w-4" aria-hidden="true" />
            )}
            <span>{sharingEnabled ? "Stop sharing" : "Sharing stopped"}</span>
          </button>
          <button
            type="button"
            onClick={() => setDemoMode(!demoMode)}
            className={`flex min-h-[44px] items-center gap-2 rounded-xl border-2 px-3 py-2 text-sm font-bold ${
              demoMode
                ? "border-[var(--color-primary)] bg-[var(--color-primary)] text-white"
                : "border-[var(--color-border)] bg-[var(--color-surface)] text-[var(--color-text)]"
            }`}
          >
            <Timer className="h-4 w-4" aria-hidden="true" />
            <span>{demoMode ? "Demo 3s: ON" : "Demo 3s: OFF"}</span>
          </button>
          <button
            type="button"
            disabled={resetting}
            onClick={handleResetDemo}
            className="flex min-h-[44px] items-center gap-2 rounded-xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2 text-sm font-bold"
          >
            <RotateCcw className="h-4 w-4" aria-hidden="true" />
            <span>{resetting ? "Resetting..." : "Reset Demo"}</span>
          </button>
          <button
            type="button"
            onClick={handleLogout}
            className="flex min-h-[44px] items-center gap-2 rounded-xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2 text-sm font-bold"
          >
            <LogOut className="h-4 w-4" aria-hidden="true" />
            <span>Logout</span>
          </button>
        </div>
      </header>

      {iosWarning && (
        <p className="rounded-xl bg-[var(--color-warn-bg)] p-3 text-sm font-semibold text-[var(--color-warn)]">
          On iPhone (iOS 16.4+), push notifications only work after adding this
          app to your Home Screen.
        </p>
      )}

      {pushMessage && (
        <p className="rounded-xl border border-[var(--color-border)] bg-[var(--color-surface)] p-3 text-sm font-semibold">
          {pushMessage}
        </p>
      )}

      {error && (
        <p className="rounded-xl bg-[var(--color-warn-bg)] p-4 font-bold text-[var(--color-warn)]">
          Connection issue: {error}
        </p>
      )}

      {hasUrgentSos && latestIncident && (
        <section
          aria-live="assertive"
          className="flex flex-col gap-4 rounded-2xl border-4 border-[var(--color-sos)] bg-[var(--color-surface)] p-5 shadow-md"
        >
          <div>
            <p className="text-sm font-extrabold uppercase tracking-wide text-[var(--color-sos)]">
              Urgent Contact Needed
            </p>
            <h2 className="text-2xl font-extrabold">
              {data?.elder.name ?? "Elder"} asked for help
            </h2>
          </div>

          <BigButton
            icon={<HandHeart className="h-8 w-8" />}
            label={acknowledging ? "Confirming..." : "I am on it (Acknowledge)"}
            variant="sos"
            disabled={acknowledging}
            onClick={handleUrgentAck}
          />

          <a
            href="tel:112"
            className="flex min-h-[56px] items-center justify-center gap-2 rounded-xl border-2 border-[var(--color-border)] bg-[var(--color-surface-muted)] px-4 py-3 text-lg font-bold"
          >
            <PhoneCall className="h-5 w-5" aria-hidden="true" />
            <span>Call 112</span>
          </a>
        </section>
      )}

      {latestIncident ? (
        <div className="flex flex-col gap-2">
          <Timeline incident={latestIncident} />
          <Link
            href={`/family/incidents/${latestIncident.id}`}
            className="text-sm font-bold text-[var(--color-primary)] underline"
          >
            Open incident details →
          </Link>
        </div>
      ) : (
        data && (
          <section className="rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] p-5">
            <h3 className="text-xl font-bold">SOS Timeline</h3>
            <p className="mt-1 text-base text-[var(--color-text-muted)]">
              No SOS alerts raised yet for {data.elder.name}.
            </p>
          </section>
        )
      )}

      <NotificationsPanel elderNumericId={numericElderId} refreshKey={notifRefreshKey} />

      {numericElderId && (
        <section className="rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] p-5">
          <h2 className="text-xl font-bold">Elder Phone Connection</h2>
          {devices.length > 0 ? (
            <div className="mt-2 flex flex-col gap-2">
              {devices.map((dev) => (
                <div
                  key={dev.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-surface-muted)] px-4 py-3 text-sm"
                >
                  <div>
                    <p className="font-bold text-[var(--color-safe)]">
                      Phone Paired &amp; Linked Permanently
                    </p>
                    <p className="text-xs text-[var(--color-text-muted)]">
                      {dev.device_label} • Paired {new Date(dev.paired_at).toLocaleDateString()}
                    </p>
                  </div>
                  <button
                    type="button"
                    disabled={removingDeviceId === dev.id}
                    onClick={() => handleRemoveDevice(dev.id)}
                    className="rounded-lg border border-[var(--color-danger)] px-3 py-1.5 text-xs font-bold text-[var(--color-danger)] hover:bg-[var(--color-danger)] hover:text-white"
                  >
                    {removingDeviceId === dev.id ? "Removing..." : "Remove Device"}
                  </button>
                </div>
              ))}
            </div>
          ) : (
            <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-sm">
              <p className="text-[var(--color-text-muted)]">
                No Elder phone is currently paired.
              </p>
              <Link
                href="/family/setup"
                className="rounded-lg bg-[var(--color-primary)] px-3 py-1.5 text-xs font-bold text-white"
              >
                Open Setup to Pair
              </Link>
            </div>
          )}
        </section>
      )}

      {data && (
        <section className="flex flex-col gap-3">
          <h2 className="text-xl font-bold">Medicine &amp; Check-in Status</h2>
          <CheckinStatusCard elderId={elderId} refreshKey={notifRefreshKey} />
          <MedicineStatusPanel elderId={elderId} refreshKey={notifRefreshKey} onChanged={() => refresh()} />
          {data.schedules.map((sched) => (
            <StatusCard key={sched.id} schedule={sched} />
          ))}
        </section>
      )}

      <section className="flex flex-col gap-2">
        <h2 className="text-xl font-bold">Voice Status Assistant</h2>
        <VoiceAssistant elderNumericId={numericElderId} onActionCompleted={() => refresh()} />
      </section>

      {toast && (
        <Toast message={toast} tone="safe" onDismiss={() => setToast(null)} />
      )}
    </main>
  );
}
