"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowRight, CheckCircle2, ShieldCheck, ShieldOff } from "lucide-react";
import { BigButton } from "@/components/ui/BigButton";
import { Toast } from "@/components/ui/Toast";
import {
  createElder,
  createElderSchedule,
  listElders,
  saveElderContacts,
  updateElder,
  type BackendElder,
} from "@/lib/api";
import type { LanguageCode } from "@/lib/api-types";
import { useElderStore } from "@/lib/store";
import { ContactList, type DraftContact } from "./ContactList";

export function SetupStepper() {
  const setElder = useElderStore((s) => s.setElder);
  const adultToken = useElderStore((s) => s.adultToken);

  const [step, setStep] = useState<1 | 2 | 3 | 4 | 5>(1);
  const [existingElders, setExistingElders] = useState<BackendElder[]>([]);
  const [createNewMode, setCreateNewMode] = useState(false);
  const [elderId, setElderId] = useState("");
  const [elderName, setElderName] = useState("");
  const [language, setLanguage] = useState<LanguageCode>("te");
  const [contacts, setContacts] = useState<DraftContact[]>([
    { name: "", phone: "", priority: 1 },
  ]);
  const [medLabel, setMedLabel] = useState("");
  const [medTime, setMedTime] = useState("08:30");
  const [checkinTime, setCheckinTime] = useState("14:00");
  const [consentGiven, setConsentGiven] = useState(true);
  const [sharingEnabled, setSharingEnabled] = useState(true);
  const [pairingCode, setPairingCode] = useState("482910");
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState<{ msg: string; tone: "safe" | "warn" } | null>(
    null
  );

  useEffect(() => {
    if (!adultToken) return;
    listElders()
      .then((list) => {
        setExistingElders(list);
        if (list.length > 0) {
          setElderId(String(list[0].id));
          setElderName(list[0].display_name);
          setLanguage(list[0].language);
          setCreateNewMode(false);
        } else {
          setCreateNewMode(true);
        }
      })
      .catch(() => {});
  }, [adultToken]);

  async function handleStep1() {
    if (!createNewMode && elderId) {
      setBusy(true);
      try {
        const updated = await updateElder(elderId, {
          language,
          sharing_enabled: sharingEnabled,
        });
        setElder(String(updated.id), updated.display_name, updated.language);
        setStep(2);
      } catch {
        setToast({ msg: "Could not update elder details.", tone: "warn" });
      } finally {
        setBusy(false);
      }
      return;
    }

    if (!elderName.trim()) {
      setToast({ msg: "Please enter the elder's name.", tone: "warn" });
      return;
    }
    setBusy(true);
    try {
      const created = await createElder({
        name: elderName.trim(),
        language,
        sharing_enabled: sharingEnabled,
      });
      setElderId(String(created.id));
      if (created.pairing_code) setPairingCode(created.pairing_code);
      setElder(String(created.id), created.display_name, created.language);
      setStep(2);
    } catch {
      setToast({ msg: "Could not save elder details.", tone: "warn" });
    } finally {
      setBusy(false);
    }
  }

  async function handleStep2() {
    const valid = contacts.filter((c) => c.name.trim() && c.phone.trim());
    if (valid.length === 0) {
      setToast({ msg: "Add at least one emergency contact.", tone: "warn" });
      return;
    }
    setBusy(true);
    try {
      await saveElderContacts(elderId, valid);
      setStep(3);
    } catch {
      setToast({ msg: "Could not save contacts.", tone: "warn" });
    } finally {
      setBusy(false);
    }
  }

  async function handleStep3() {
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
    } catch {
      setToast({ msg: "Could not save schedules.", tone: "warn" });
    } finally {
      setBusy(false);
    }
  }

  async function handleStep4() {
    if (!consentGiven) {
      setToast({ msg: "Please confirm elder consent before pairing.", tone: "warn" });
      return;
    }
    setBusy(true);
    try {
      await createElder({
        name: elderName.trim(),
        language,
        sharing_enabled: sharingEnabled,
      });
      setStep(5);
    } catch {
      setToast({ msg: "Could not save sharing preference.", tone: "warn" });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <p className="text-sm font-bold uppercase tracking-wide text-[var(--color-text-muted)]">
        Step {step} of 5
      </p>

      {step === 1 && (
        <section className="flex flex-col gap-5 rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] p-5">
          <h2 className="text-2xl font-extrabold">Elder Profile &amp; Language</h2>
          {!createNewMode && existingElders.length === 1 && (
            <div className="flex items-center justify-between rounded-xl border-2 border-[var(--color-border)] bg-[var(--color-surface-muted)] px-4 py-3">
              <div>
                <p className="text-xs font-bold text-[var(--color-text-muted)]">Selected Elder</p>
                <p className="text-xl font-extrabold">{existingElders[0].display_name}</p>
              </div>
              <button
                type="button"
                onClick={() => {
                  setCreateNewMode(true);
                  setElderId("");
                  setElderName("");
                }}
                className="rounded-lg border border-[var(--color-border)] bg-white px-3 py-1.5 text-xs font-bold"
              >
                + New Elder
              </button>
            </div>
          )}

          {!createNewMode && existingElders.length > 1 && (
            <label className="flex flex-col gap-2">
              <span className="text-lg font-bold">Select Elder</span>
              <select
                value={elderId}
                onChange={(e) => {
                  if (e.target.value === "__new__") {
                    setCreateNewMode(true);
                    setElderId("");
                    setElderName("");
                    return;
                  }
                  const chosen = existingElders.find((x) => String(x.id) === e.target.value);
                  if (chosen) {
                    setElderId(String(chosen.id));
                    setElderName(chosen.display_name);
                    setLanguage(chosen.language);
                  }
                }}
                className="min-h-[56px] rounded-xl border-2 border-[var(--color-border)] bg-white px-4 text-xl font-semibold"
              >
                {existingElders.map((item) => (
                  <option key={item.id} value={String(item.id)}>
                    {item.display_name}
                  </option>
                ))}
                <option value="__new__">+ Create New Elder</option>
              </select>
            </label>
          )}

          {(createNewMode || existingElders.length === 0) && (
            <label className="flex flex-col gap-2">
              <span className="text-lg font-bold">Elder&apos;s Name</span>
              <input
                type="text"
                placeholder="e.g., Lakshmi Devi"
                value={elderName}
                onChange={(e) => setElderName(e.target.value)}
                className="min-h-[56px] rounded-xl border-2 border-[var(--color-border)] px-4 text-xl font-semibold"
              />
            </label>
          )}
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
            label={busy ? "Generating Code..." : "Show Pairing Code"}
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
            Open <strong>/elder/pair</strong> on {elderName}&apos;s phone and enter:
          </p>
          <div className="rounded-2xl bg-[var(--color-surface-muted)] px-8 py-5 font-mono text-5xl font-extrabold tracking-widest">
            {pairingCode}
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
