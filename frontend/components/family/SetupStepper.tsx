"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowRight, CheckCircle2, ShieldCheck, ShieldOff } from "lucide-react";
import { BigButton } from "@/components/ui/BigButton";
import { Spinner } from "@/components/ui/Spinner";
import { Toast } from "@/components/ui/Toast";
import {
  createElder,
  createElderSchedule,
  fetchAdultProfile,
  fetchElderContacts,
  listElders,
  saveElderContacts,
  updateElder,
} from "@/lib/api";
import type { LanguageCode } from "@/lib/api-types";
import { useAuthStore, useElderStore } from "@/lib/store";
import { ContactList, type DraftContact } from "./ContactList";

export function SetupStepper() {
  const setElder = useElderStore((s) => s.setElder);
  const authUser = useAuthStore((s) => s.user);
  const setUser = useAuthStore((s) => s.setUser);

  const [loadingInitial, setLoadingInitial] = useState(true);
  const [step, setStep] = useState<1 | 2 | 3 | 4 | 5>(1);
  const [elderId, setElderId] = useState<string | null>(null);
  const [elderName, setElderName] = useState("");
  const [language, setLanguage] = useState<LanguageCode>(
    authUser?.preferred_language ?? "te"
  );
  const [contacts, setContacts] = useState<DraftContact[]>([
    { name: "", phone: "", priority: 1 },
  ]);
  const [medLabel, setMedLabel] = useState("Morning Blood Pressure Tablet");
  const [medTime, setMedTime] = useState("08:30");
  const [checkinTime, setCheckinTime] = useState("14:00");
  const [consentGiven, setConsentGiven] = useState(true);
  const [sharingEnabled, setSharingEnabled] = useState(true);
  const [pairingCode, setPairingCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState<{ msg: string; tone: "safe" | "warn" } | null>(
    null
  );

  useEffect(() => {
    let active = true;

    async function hydrate() {
      try {
        const [profile, elders] = await Promise.all([
          fetchAdultProfile().catch(() => authUser),
          listElders().catch(() => []),
        ]);
        if (!active) return;

        if (profile) {
          setUser(profile);
          setLanguage(profile.preferred_language ?? "te");
        }

        const primaryElder = elders[0];
        if (primaryElder) {
          setElderId(primaryElder.id);
          setElderName(primaryElder.name);
          setLanguage(primaryElder.language);
          setSharingEnabled(primaryElder.sharing_enabled);
          if (primaryElder.pairing_code) {
            setPairingCode(primaryElder.pairing_code);
          }

          const savedContacts = await fetchElderContacts(primaryElder.id).catch(
            () => []
          );
          if (!active) return;

          if (savedContacts.length > 0) {
            setContacts(
              savedContacts.map((c, idx) => ({
                name: c.name,
                phone: c.phone,
                priority: c.priority ?? idx + 1,
              }))
            );
            return;
          }
        }

        // Pre-fill contacts from the Adult's saved profile & backup emergency contact
        const prefilled: DraftContact[] = [];
        if (profile?.full_name && profile?.phone_number) {
          prefilled.push({
            name: profile.full_name,
            phone: profile.phone_number,
            priority: 1,
          });
        }
        if (profile?.emergency_contact_name && profile?.emergency_contact_phone) {
          prefilled.push({
            name: profile.emergency_contact_name,
            phone: profile.emergency_contact_phone,
            priority: prefilled.length + 1,
          });
        }
        if (prefilled.length > 0) {
          setContacts(prefilled);
        }
      } finally {
        if (active) setLoadingInitial(false);
      }
    }

    hydrate();
    return () => {
      active = false;
    };
  }, []);

  async function handleStep1() {
    if (!elderName.trim()) {
      setToast({ msg: "Please enter the elder's name.", tone: "warn" });
      return;
    }
    setBusy(true);
    try {
      const saved = elderId
        ? await updateElder(elderId, {
            name: elderName.trim(),
            language,
            sharing_enabled: sharingEnabled,
          })
        : await createElder({
            name: elderName.trim(),
            language,
            sharing_enabled: sharingEnabled,
          });

      setElderId(saved.id);
      if (saved.pairing_code) setPairingCode(saved.pairing_code);
      setElder(saved.id, saved.name, saved.language, false);
      setStep(2);
    } catch (err) {
      setToast({ msg: (err as Error).message, tone: "warn" });
    } finally {
      setBusy(false);
    }
  }

  async function handleStep2() {
    if (!elderId) return;
    const valid = contacts
      .filter((c) => c.name.trim() && c.phone.trim())
      .map((c, idx) => ({
        name: c.name.trim(),
        phone: c.phone.trim(),
        priority: idx + 1,
      }));
    if (valid.length === 0) {
      setToast({ msg: "Add at least one emergency contact.", tone: "warn" });
      return;
    }
    setBusy(true);
    try {
      await saveElderContacts(elderId, valid, language);
      setStep(3);
    } catch (err) {
      setToast({ msg: (err as Error).message, tone: "warn" });
    } finally {
      setBusy(false);
    }
  }

  async function handleStep3() {
    if (!elderId) return;
    setBusy(true);
    try {
      if (medLabel.trim()) {
        await createElderSchedule(elderId, {
          type: "medicine",
          label: medLabel.trim(),
          time_of_day: medTime,
        });
      }
      await createElderSchedule(elderId, {
        type: "checkin",
        label: "Daily Safety Check-in",
        time_of_day: checkinTime,
      });
      setStep(4);
    } catch (err) {
      setToast({ msg: (err as Error).message, tone: "warn" });
    } finally {
      setBusy(false);
    }
  }

  async function handleStep4() {
    if (!elderId) return;
    if (!consentGiven) {
      setToast({ msg: "Please confirm elder consent before pairing.", tone: "warn" });
      return;
    }
    setBusy(true);
    try {
      const updated = await updateElder(elderId, {
        sharing_enabled: sharingEnabled,
      });
      if (updated.pairing_code) setPairingCode(updated.pairing_code);
      setStep(5);
    } catch (err) {
      setToast({ msg: (err as Error).message, tone: "warn" });
    } finally {
      setBusy(false);
    }
  }

  if (loadingInitial) {
    return (
      <div className="rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] p-6">
        <Spinner label="Loading your saved family & elder details..." />
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-6">
      <p className="text-sm font-bold uppercase tracking-wide text-[var(--color-text-muted)]">
        Step {step} of 5
      </p>

      {step === 1 && (
        <section className="flex flex-col gap-5 rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] p-5">
          <h2 className="text-2xl font-extrabold">Elder Profile &amp; Language</h2>
          <label className="flex flex-col gap-2">
            <span className="text-lg font-bold">Elder&apos;s Name</span>
            <input
              type="text"
              value={elderName}
              onChange={(e) => setElderName(e.target.value)}
              placeholder="Enter elder's name"
              className="min-h-[56px] rounded-xl border-2 border-[var(--color-border)] px-4 text-xl font-semibold"
            />
          </label>
          <label className="flex flex-col gap-2">
            <span className="text-lg font-bold">Preferred Language</span>
            <select
              value={language}
              onChange={(e) => setLanguage(e.target.value as LanguageCode)}
              className="min-h-[56px] rounded-xl border-2 border-[var(--color-border)] bg-white px-4 text-xl font-semibold"
            >
              <option value="te">Telugu (తెలుగు)</option>
              <option value="hi">Hindi (हिन्दी)</option>
              <option value="ta">Tamil (தமிழ்)</option>
              <option value="en">English</option>
            </select>
          </label>
          <BigButton
            icon={<ArrowRight className="h-7 w-7" />}
            label={busy ? "Saving..." : "Next: Contacts"}
            disabled={busy}
            onClick={handleStep1}
          />
        </section>
      )}

      {step === 2 && (
        <section className="flex flex-col gap-5">
          <h2 className="text-2xl font-extrabold">
            Emergency Contacts (Up to 3, Escalation Order)
          </h2>
          <ContactList contacts={contacts} onChange={setContacts} />
          <BigButton
            icon={<ArrowRight className="h-7 w-7" />}
            label={busy ? "Saving..." : "Next: Schedules"}
            disabled={busy}
            onClick={handleStep2}
          />
        </section>
      )}

      {step === 3 && (
        <section className="flex flex-col gap-5 rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] p-5">
          <h2 className="text-2xl font-extrabold">Medicine &amp; Check-in</h2>
          <label className="flex flex-col gap-2">
            <span className="text-lg font-bold">Medicine Name</span>
            <input
              type="text"
              value={medLabel}
              onChange={(e) => setMedLabel(e.target.value)}
              className="min-h-[56px] rounded-xl border-2 border-[var(--color-border)] px-4 text-lg font-semibold"
            />
          </label>
          <label className="flex flex-col gap-2">
            <span className="text-lg font-bold">Medicine Time</span>
            <input
              type="time"
              value={medTime}
              onChange={(e) => setMedTime(e.target.value)}
              className="min-h-[56px] rounded-xl border-2 border-[var(--color-border)] px-4 text-lg font-semibold"
            />
          </label>
          <label className="flex flex-col gap-2">
            <span className="text-lg font-bold">Daily Safety Check-in Time</span>
            <input
              type="time"
              value={checkinTime}
              onChange={(e) => setCheckinTime(e.target.value)}
              className="min-h-[56px] rounded-xl border-2 border-[var(--color-border)] px-4 text-lg font-semibold"
            />
          </label>
          <BigButton
            icon={<ArrowRight className="h-7 w-7" />}
            label={busy ? "Saving..." : "Next: Consent & Privacy"}
            disabled={busy}
            onClick={handleStep3}
          />
        </section>
      )}

      {step === 4 && (
        <section className="flex flex-col gap-5 rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] p-5">
          <h2 className="text-2xl font-extrabold">Consent &amp; Sharing Control</h2>
          <p className="text-lg text-[var(--color-text-muted)]">
            ElderShield Voice only shares SOS alerts, medicine confirmations, and
            safety check-ins with the 3 chosen contacts. It never contacts
            emergency services automatically.
          </p>

          <label className="flex min-h-[56px] items-center gap-3 rounded-xl border-2 border-[var(--color-border)] p-4 text-lg font-bold">
            <input
              type="checkbox"
              checked={consentGiven}
              onChange={(e) => setConsentGiven(e.target.checked)}
              className="h-6 w-6"
            />
            <span>{elderName} agrees to share safety status with family</span>
          </label>

          <button
            type="button"
            role="switch"
            aria-checked={!sharingEnabled}
            onClick={() => setSharingEnabled((v) => !v)}
            className={`flex min-h-[64px] items-center justify-between rounded-xl border-2 px-5 py-3 text-lg font-bold ${
              sharingEnabled
                ? "border-[var(--color-safe)] bg-[var(--color-surface)] text-[var(--color-text)]"
                : "border-[var(--color-warn)] bg-[var(--color-warn-bg)] text-[var(--color-warn)]"
            }`}
          >
            <span className="flex items-center gap-2">
              {sharingEnabled ? (
                <ShieldCheck className="h-6 w-6 text-[var(--color-safe)]" aria-hidden="true" />
              ) : (
                <ShieldOff className="h-6 w-6" aria-hidden="true" />
              )}
              <span>
                {sharingEnabled ? "Sharing is Active" : "Sharing Stopped"}
              </span>
            </span>
            <span className="rounded-lg border border-current px-3 py-1 text-sm uppercase">
              {sharingEnabled ? "Stop sharing" : "Resume sharing"}
            </span>
          </button>

          <BigButton
            icon={<ArrowRight className="h-7 w-7" />}
            label={busy ? "Saving..." : "Show Pairing Code"}
            disabled={busy}
            onClick={handleStep4}
          />
        </section>
      )}

      {step === 5 && (
        <section className="flex flex-col items-center gap-5 rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] p-6 text-center">
          <CheckCircle2 className="h-12 w-12 text-[var(--color-safe)]" aria-hidden="true" />
          <h2 className="text-2xl font-extrabold">Ready to Pair Elder Phone</h2>
          <p className="text-lg text-[var(--color-text-muted)]">
            Open <strong>/elder</strong> on {elderName}&apos;s phone and enter this
            unique code:
          </p>
          <div className="rounded-2xl bg-[var(--color-surface-muted)] px-8 py-5 font-mono text-4xl font-extrabold tracking-widest">
            {pairingCode || "DEMO-PAIR-1001"}
          </div>
          <Link
            href="/family"
            className="flex min-h-[64px] w-full items-center justify-center rounded-2xl bg-[var(--color-primary)] px-6 py-4 text-xl font-bold text-white"
          >
            Go to Family Dashboard
          </Link>
        </section>
      )}

      {toast && (
        <Toast
          message={toast.msg}
          tone={toast.tone}
          onDismiss={() => setToast(null)}
        />
      )}
    </div>
  );
}
