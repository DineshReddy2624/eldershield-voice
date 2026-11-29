"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  Bell,
  Check,
  ExternalLink,
  LogOut,
  Plus,
  QrCode,
  RefreshCw,
  RotateCcw,
  Settings,
  ShieldCheck,
  ShieldOff,
  Smartphone,
  Timer,
  Trash2,
  UserCheck,
  Wifi,
  WifiOff,
  X,
} from "lucide-react";
import { StatusCard } from "@/components/family/StatusCard";
import { Timeline } from "@/components/family/Timeline";
import { VoiceAssistant } from "@/components/voice/VoiceAssistant";
import { Toast } from "@/components/ui/Toast";
import {
  approvePairing,
  createElder,
  createPairingSession,
  listElderContacts,
  listElderDevices,
  listElders,
  listPendingPairings,
  logoutAdult,
  rejectPairing,
  resetDemoState,
  revokeElderDevice,
  type BackendElder,
  type ElderDeviceInfo,
  type PairingCreateResponse,
  type PairingPendingItem,
} from "@/lib/api";
import type { Contact } from "@/lib/api-types";
import { isIosNonStandalone, subscribeFamilyPush } from "@/lib/push";
import { useElderStore } from "@/lib/store";
import { useIncidentStream } from "@/lib/useIncidentStream";

export default function FamilyDashboardPage() {
  const elderId = useElderStore((s) => s.elderId);
  const language = useElderStore((s) => s.language);
  const demoMode = useElderStore((s) => s.demoMode);
  const setDemoMode = useElderStore((s) => s.setDemoMode);
  const setElder = useElderStore((s) => s.setElder);
  const adultToken = useElderStore((s) => s.adultToken);
  const adultUser = useElderStore((s) => s.adultUser);
  const clearAdultSession = useElderStore((s) => s.clearAdultSession);

  const { data, status, isReconnecting, error, refresh } = useIncidentStream(elderId);
  const [pushMessage, setPushMessage] = useState<string | null>(null);
  const [togglingShare, setTogglingShare] = useState(false);
  const [resetting, setResetting] = useState(false);
  const [toast, setToast] = useState<string | null>(null);

  const [elders, setElders] = useState<BackendElder[]>([]);
  const [contacts, setContacts] = useState<Contact[]>([]);
  const [pendingPairings, setPendingPairings] = useState<PairingPendingItem[]>([]);
  const [devices, setDevices] = useState<ElderDeviceInfo[]>([]);
  const [qrPairing, setQrPairing] = useState<PairingCreateResponse | null>(null);
  const [showAddElder, setShowAddElder] = useState(false);
  const [newElderName, setNewElderName] = useState("");
  const [newElderAge, setNewElderAge] = useState("");

  const iosWarning = isIosNonStandalone();
  const latestIncident = data?.incidents[0];
  const sharingEnabled = data?.elder.sharing_enabled ?? true;
  const numericElderId = Number(elderId.replace(/\D/g, "") || "1");

  const loadAdultResources = useCallback(async () => {
    if (!adultToken) return;
    try {
      const [elderList, pending, devList, contactList] = await Promise.all([
        listElders(),
        listPendingPairings(),
        listElderDevices(numericElderId).catch(() => []),
        listElderContacts(numericElderId).catch(() => []),
      ]);
      const uniqueElders = Array.from(
        new Map(elderList.map((item) => [item.id, item])).values()
      );
      setElders(uniqueElders);
      if (
        uniqueElders.length > 0 &&
        !uniqueElders.some((e) => e.id === numericElderId)
      ) {
        setElder(String(uniqueElders[0].id), uniqueElders[0].display_name, uniqueElders[0].language);
      }
      setPendingPairings(pending);
      setDevices(devList);
      setContacts(contactList);
    } catch {
      // Ignore transient errors during polling
    }
  }, [adultToken, numericElderId]);

  useEffect(() => {
    loadAdultResources();
    if (!adultToken) return;
    const timer = setInterval(loadAdultResources, 5000);
    return () => clearInterval(timer);
  }, [adultToken, loadAdultResources]);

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
      await createElder({
        name: data.elder.name,
        language: data.elder.language,
        sharing_enabled: !sharingEnabled,
      });
      await refresh();
    } finally {
      setTogglingShare(false);
    }
  }

  async function handleAddElder(e: React.FormEvent) {
    e.preventDefault();
    if (!newElderName.trim()) return;
    try {
      const created = await createElder({
        display_name: newElderName.trim(),
        language,
        age: newElderAge ? Number(newElderAge) : undefined,
      });
      setNewElderName("");
      setNewElderAge("");
      setShowAddElder(false);
      setElder(String(created.id), created.display_name, created.language);
      await loadAdultResources();
      setToast(`Created elder profile: ${created.display_name}`);
    } catch (err) {
      setToast(err instanceof Error ? err.message : "Could not create elder profile.");
    }
  }

  async function handleGenerateQr() {
    try {
      const res = await createPairingSession(numericElderId);
      setQrPairing(res);
    } catch (err) {
      setToast(err instanceof Error ? err.message : "Please sign in again to generate a pairing code.");
    }
  }

  async function handleApprovePairing(pairingId: number) {
    try {
      await approvePairing(pairingId);
      setToast("Elder device approved and connected.");
      await loadAdultResources();
    } catch (err) {
      setToast(err instanceof Error ? err.message : "Could not approve pairing.");
    }
  }

  async function handleRejectPairing(pairingId: number) {
    try {
      await rejectPairing(pairingId);
      setToast("Pairing request rejected.");
      await loadAdultResources();
    } catch (err) {
      setToast(err instanceof Error ? err.message : "Could not reject pairing.");
    }
  }

  async function handleRevokeDevice(deviceId: number) {
    try {
      await revokeElderDevice(numericElderId, deviceId);
      setToast("Elder device revoked.");
      await loadAdultResources();
    } catch (err) {
      setToast(err instanceof Error ? err.message : "Could not revoke device.");
    }
  }

  async function handleLogout() {
    await logoutAdult().catch(() => {});
    clearAdultSession();
    window.location.href = "/family/auth";
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-2xl flex-col gap-6 p-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-3xl font-extrabold">Adult Dashboard</h1>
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
          {adultToken ? (
            <>
              <Link
                href="/family/profile"
                className="flex min-h-[44px] items-center gap-2 rounded-xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2 text-sm font-bold"
              >
                <UserCheck className="h-4 w-4" aria-hidden="true" />
                <span>{adultUser?.full_name ?? "Profile"}</span>
              </Link>
              <button
                type="button"
                onClick={handleLogout}
                className="flex min-h-[44px] items-center gap-2 rounded-xl bg-[var(--color-warn-bg)] px-3 py-2 text-sm font-bold text-[var(--color-warn)]"
              >
                <LogOut className="h-4 w-4" aria-hidden="true" />
                <span>Logout</span>
              </button>
            </>
          ) : (
            <Link
              href="/family/auth"
              className="flex min-h-[44px] items-center gap-2 rounded-xl bg-[var(--color-primary)] px-3 py-2 text-sm font-bold text-white"
            >
              <UserCheck className="h-4 w-4" aria-hidden="true" />
              <span>Sign In / Register</span>
            </Link>
          )}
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
          <Link
            href="/ack/demo-token"
            className="flex min-h-[44px] items-center gap-2 rounded-xl bg-[var(--color-primary)] px-3 py-2 text-sm font-bold text-white"
          >
            <ExternalLink className="h-4 w-4" aria-hidden="true" />
            <span>Ack Link</span>
          </Link>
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
        </div>
      </header>

      {/* Pending Device Pairing Requests */}
      {pendingPairings.length > 0 && (
        <section className="flex flex-col gap-3 rounded-2xl border-2 border-[var(--color-primary)] bg-[var(--color-surface)] p-4">
          <h2 className="text-lg font-extrabold">Pending Elder Device Requests</h2>
          {pendingPairings.map((req) => (
            <div key={req.pairing_id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--color-border)] p-3">
              <div>
                <p className="font-bold">
                  An elder device is requesting connection to {req.elder_name}.
                </p>
                <p className="text-xs text-[var(--color-text-muted)]">
                  Device: {req.device_name ?? "Elder Phone"}
                </p>
              </div>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => handleApprovePairing(req.pairing_id)}
                  className="flex items-center gap-1 rounded-xl bg-[var(--color-safe)] px-4 py-2 text-sm font-bold text-white"
                >
                  <Check className="h-4 w-4" />
                  <span>Approve</span>
                </button>
                <button
                  type="button"
                  onClick={() => handleRejectPairing(req.pairing_id)}
                  className="flex items-center gap-1 rounded-xl bg-[var(--color-warn-bg)] px-4 py-2 text-sm font-bold text-[var(--color-warn)]"
                >
                  <X className="h-4 w-4" />
                  <span>Reject</span>
                </button>
              </div>
            </div>
          ))}
        </section>
      )}

      {/* Multi-Elder Selector & QR Pairing */}
      {adultToken && (
        <section className="flex flex-col gap-4 rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-lg font-extrabold">Elder Profiles &amp; Device Pairing</h2>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setShowAddElder((v) => !v)}
                className="flex items-center gap-1 rounded-xl border border-[var(--color-border)] px-3 py-1.5 text-sm font-bold"
              >
                <Plus className="h-4 w-4" />
                <span>Add Elder</span>
              </button>
              <button
                type="button"
                onClick={handleGenerateQr}
                className="flex items-center gap-1 rounded-xl bg-[var(--color-primary)] px-3 py-1.5 text-sm font-bold text-white"
              >
                <QrCode className="h-4 w-4" />
                <span>Connect Elder Phone</span>
              </button>
            </div>
          </div>

          {elders.length === 1 && (
            <div className="flex items-center gap-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-surface-muted)] px-3 py-2 text-sm">
              <span className="text-[var(--color-text-muted)]">Elder:</span>
              <span className="font-extrabold">{elders[0].display_name}</span>
            </div>
          )}

          {elders.length > 1 && (
            <label className="flex items-center gap-2 text-sm">
              <span className="font-bold text-[var(--color-text-muted)]">Select Elder:</span>
              <select
                value={String(numericElderId)}
                onChange={(ev) => {
                  const chosen = elders.find((item) => String(item.id) === ev.target.value);
                  if (chosen) {
                    setElder(String(chosen.id), chosen.display_name, chosen.language);
                  }
                }}
                className="flex-1 rounded-xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2 text-sm font-bold"
              >
                {elders.map((e) => (
                  <option key={e.id} value={String(e.id)}>
                    {e.display_name}
                  </option>
                ))}
              </select>
            </label>
          )}

          {showAddElder && (
            <form onSubmit={handleAddElder} className="flex flex-wrap gap-2 border-t border-[var(--color-border)] pt-3">
              <input
                required
                placeholder="Elder Full Name"
                value={newElderName}
                onChange={(e) => setNewElderName(e.target.value)}
                className="flex-1 rounded-xl border border-[var(--color-border)] px-3 py-2 text-sm"
              />
              <input
                type="number"
                placeholder="Age"
                value={newElderAge}
                onChange={(e) => setNewElderAge(e.target.value)}
                className="w-24 rounded-xl border border-[var(--color-border)] px-3 py-2 text-sm"
              />
              <button type="submit" className="rounded-xl bg-[var(--color-primary)] px-4 py-2 text-sm font-bold text-white">
                Save Elder
              </button>
            </form>
          )}

          {qrPairing && (
            <div className="flex flex-col items-center gap-3 rounded-xl border border-[var(--color-border)] p-4 text-center">
              <p className="text-sm font-bold">
                Scan this QR code or enter code on {qrPairing.elder_name}&apos;s phone:
              </p>
              <img
                src={qrPairing.qr_svg_data_uri}
                alt="Elder pairing QR code"
                className="h-44 w-44 rounded-xl border bg-white p-2"
              />
              <p className="font-mono text-3xl font-extrabold tracking-widest">
                {qrPairing.pairing_code}
              </p>
            </div>
          )}

          {devices.length > 0 && (
            <div className="flex flex-col gap-2 border-t border-[var(--color-border)] pt-3">
              <h3 className="text-sm font-bold text-[var(--color-text-muted)]">Connected Devices</h3>
              {devices.map((d) => (
                <div key={d.id} className="flex items-center justify-between rounded-xl border border-[var(--color-border)] px-3 py-2 text-sm">
                  <div className="flex items-center gap-2">
                    <Smartphone className="h-4 w-4" />
                    <span className="font-semibold">{d.device_name}</span>
                    <span className="text-xs text-[var(--color-text-muted)]">
                      {d.is_active ? "Active" : "Revoked"}
                    </span>
                  </div>
                  {d.is_active && (
                    <button
                      type="button"
                      onClick={() => handleRevokeDevice(d.id)}
                      className="flex items-center gap-1 rounded-lg bg-[var(--color-warn-bg)] px-2.5 py-1 text-xs font-bold text-[var(--color-warn)]"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      <span>Revoke</span>
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}

          <div className="flex flex-col gap-2 border-t border-[var(--color-border)] pt-3">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-[var(--color-text-muted)]">
                Emergency &amp; Family Contacts
              </h3>
              <Link
                href="/family/setup"
                className="text-xs font-bold text-[var(--color-primary)] underline"
              >
                Edit in Setup
              </Link>
            </div>
            {contacts.length === 0 ? (
              <p className="text-xs text-[var(--color-text-muted)]">
                No emergency contacts saved yet. Configure them in Setup.
              </p>
            ) : (
              contacts.map((c) => (
                <div
                  key={c.id}
                  className="flex items-center justify-between rounded-xl border border-[var(--color-border)] px-3 py-2 text-sm"
                >
                  <div>
                    <span className="font-bold">{c.name}</span>
                  </div>
                  <span className="font-mono text-xs text-[var(--color-text-muted)]">
                    Priority {c.priority} · {c.phone}
                  </span>
                </div>
              ))
            )}
          </div>
        </section>
      )}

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

      {latestIncident && (
        <div className="flex flex-col gap-2">
          <Timeline incident={latestIncident} />
          <Link
            href={`/family/incidents/${latestIncident.id}`}
            className="text-sm font-bold text-[var(--color-primary)] underline"
          >
            Open incident details →
          </Link>
        </div>
      )}

      {data && (
        <section className="flex flex-col gap-3">
          <h2 className="text-xl font-bold">Medicine &amp; Check-in Status</h2>
          {data.schedules.map((sched) => (
            <StatusCard key={sched.id} schedule={sched} />
          ))}
        </section>
      )}

      {/* Adult Voice Assistant */}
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
