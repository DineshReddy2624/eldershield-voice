"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowRight, CheckCircle2, Plus, ShieldCheck, ShieldOff, Trash2 } from "lucide-react";
import { BigButton } from "@/components/ui/BigButton";
import { Spinner } from "@/components/ui/Spinner";
import { Toast } from "@/components/ui/Toast";
import {
  createElder,
  createElderSchedule,
  deleteElderSchedule,
  fetchAdultProfile,
  fetchElderContacts,
  getElderSchedules,
  listElderDevices,
  listElders,
  saveElderContacts,
  updateElder,
  type BackendScheduleItem,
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
  const [medLabel, setMedLabel] = useState("");
  const [medDosage, setMedDosage] = useState("");
  const [medTimes, setMedTimes] = useState<string[]>(["08:30"]);
  const [medRecurrence, setMedRecurrence] = useState<"DAILY" | "DATE_RANGE">("DAILY");
  const [medStartDate, setMedStartDate] = useState("");
  const [medEndDate, setMedEndDate] = useState("");
  const [medNotes, setMedNotes] = useState("");
  const [savedMedSchedules, setSavedMedSchedules] = useState<BackendScheduleItem[]>([]);
  const [overlapPrompt, setOverlapPrompt] = useState<string | null>(null);
  const [checkinTime, setCheckinTime] = useState("14:00");
  const [consentGiven, setConsentGiven] = useState(true);
  const [sharingEnabled, setSharingEnabled] = useState(true);
  const [pairingCode, setPairingCode] = useState("");
  const [alreadyPaired, setAlreadyPaired] = useState(false);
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

          const [savedContacts, savedScheds, savedDevices] = await Promise.all([
            fetchElderContacts(primaryElder.id).catch(() => []),
            getElderSchedules(primaryElder.id).catch(() => []),
            listElderDevices(primaryElder.id).catch(() => []),
          ]);
          if (!active) return;

          setAlreadyPaired(savedDevices.some((d) => d.is_active));

          setSavedMedSchedules(savedScheds.filter((s) => s.kind === "MEDICINE"));
          const chkSched = savedScheds.find((s) => s.kind === "CHECKIN" && s.enabled);
          if (chkSched?.scheduled_time) {
            setCheckinTime(chkSched.scheduled_time.slice(0, 5));
          }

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
      setElder(saved.id, saved.name, saved.language, alreadyPaired);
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

  async function addDraftMedicine(confirmOverlap = false): Promise<boolean> {
    if (!elderId) return false;
    if (!medLabel.trim()) return true;
    const uniqueTimes = Array.from(new Set(medTimes.map((t) => t.trim()).filter(Boolean)));
    if (uniqueTimes.length === 0) {
      setToast({ msg: "Add at least one medicine time.", tone: "warn" });
      return false;
    }
    if (medRecurrence === "DATE_RANGE" && (!medStartDate || !medEndDate || medEndDate < medStartDate)) {
      setToast({ msg: "Select a valid start and end date for the date range.", tone: "warn" });
      return false;
    }

    setOverlapPrompt(null);
    const createdItems: BackendScheduleItem[] = [];
    for (const timeSlot of uniqueTimes) {
      try {
        const created = await createElderSchedule(elderId, {
          type: "medicine",
          label: medLabel.trim(),
          dosage_label: medDosage.trim(),
          time_of_day: timeSlot,
          recurrence_type: medRecurrence,
          start_date: medRecurrence === "DATE_RANGE" ? medStartDate : null,
          end_date: medRecurrence === "DATE_RANGE" ? medEndDate : null,
          notes: medNotes.trim() || null,
          confirm_overlap: confirmOverlap,
        });
        if (created) createdItems.push(created);
      } catch (err) {
        const msg = (err as Error).message || "Could not add medicine schedule.";
        if (msg.toLowerCase().includes("confirm overlap") || msg.toLowerCase().includes("already scheduled at")) {
          if (msg.toLowerCase().includes("confirm overlap")) {
            setOverlapPrompt(msg);
          } else {
            setToast({ msg, tone: "warn" });
          }
        } else {
          setToast({ msg, tone: "warn" });
        }
        return false;
      }
    }

    try {
      const refreshed = await getElderSchedules(elderId);
      setSavedMedSchedules(refreshed.filter((s) => s.kind === "MEDICINE"));
    } catch {
      if (createdItems.length > 0) {
        setSavedMedSchedules((prev) => [...prev, ...createdItems]);
      }
    }
    setMedLabel("");
    setMedDosage("");
    setMedNotes("");
    setToast({ msg: "Medicine schedule added.", tone: "safe" });
    return true;
  }

  async function handleStep3() {
    if (!elderId) return;
    setBusy(true);
    try {
      if (medLabel.trim()) {
        const ok = await addDraftMedicine(false);
        if (!ok) return;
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
              placeholder="e.g. Dolo 650, Sugar Tablets, Metformin 500mg"
              className="min-h-[56px] rounded-xl border-2 border-[var(--color-border)] px-4 text-lg font-semibold"
            />
          </label>
          <label className="flex flex-col gap-2">
            <span className="text-lg font-bold">Dosage / Instructions (optional)</span>
            <input
              type="text"
              value={medDosage}
              onChange={(e) => setMedDosage(e.target.value)}
              placeholder="e.g. 1 tablet after food"
              className="min-h-[48px] rounded-xl border-2 border-[var(--color-border)] px-4 text-base font-semibold"
            />
          </label>

          <div className="flex flex-col gap-2">
            <span className="text-lg font-bold">Schedule Type</span>
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => setMedRecurrence("DAILY")}
                className={`min-h-[48px] rounded-xl border-2 px-4 font-bold ${
                  medRecurrence === "DAILY"
                    ? "border-[var(--color-primary)] bg-[var(--color-primary)] text-white"
                    : "border-[var(--color-border)]"
                }`}
              >
                Daily (Ongoing)
              </button>
              <button
                type="button"
                onClick={() => setMedRecurrence("DATE_RANGE")}
                className={`min-h-[48px] rounded-xl border-2 px-4 font-bold ${
                  medRecurrence === "DATE_RANGE"
                    ? "border-[var(--color-primary)] bg-[var(--color-primary)] text-white"
                    : "border-[var(--color-border)]"
                }`}
              >
                Limited Period (Dates)
              </button>
            </div>
          </div>

          {medRecurrence === "DATE_RANGE" && (
            <div className="grid grid-cols-2 gap-3">
              <label className="flex flex-col gap-1">
                <span className="text-sm font-bold">Start Date</span>
                <input
                  type="date"
                  value={medStartDate}
                  onChange={(e) => setMedStartDate(e.target.value)}
                  className="min-h-[48px] rounded-xl border-2 border-[var(--color-border)] px-3 font-semibold"
                />
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-sm font-bold">End Date</span>
                <input
                  type="date"
                  value={medEndDate}
                  onChange={(e) => setMedEndDate(e.target.value)}
                  className="min-h-[48px] rounded-xl border-2 border-[var(--color-border)] px-3 font-semibold"
                />
              </label>
            </div>
          )}

          <div className="flex flex-col gap-2">
            <div className="flex items-center justify-between">
              <span className="text-lg font-bold">Medicine Times</span>
              <button
                type="button"
                onClick={() => setMedTimes((prev) => [...prev, "20:00"])}
                className="inline-flex items-center gap-1 rounded-lg border-2 border-[var(--color-border)] px-3 py-1 text-sm font-bold"
              >
                <Plus className="h-4 w-4" aria-hidden="true" />
                Add Time
              </button>
            </div>
            <div className="flex flex-wrap gap-2">
              {medTimes.map((tVal, idx) => (
                <div key={idx} className="flex items-center gap-1">
                  <input
                    type="time"
                    value={tVal}
                    onChange={(e) =>
                      setMedTimes((prev) => prev.map((v, i) => (i === idx ? e.target.value : v)))
                    }
                    className="min-h-[48px] rounded-xl border-2 border-[var(--color-border)] px-3 text-base font-semibold"
                  />
                  {medTimes.length > 1 && (
                    <button
                      type="button"
                      aria-label="Remove time"
                      onClick={() => setMedTimes((prev) => prev.filter((_, i) => i !== idx))}
                      className="rounded-lg border border-[var(--color-border)] p-2 text-[var(--color-danger)]"
                    >
                      <Trash2 className="h-4 w-4" aria-hidden="true" />
                    </button>
                  )}
                </div>
              ))}
            </div>
          </div>

          <label className="flex flex-col gap-2">
            <span className="text-sm font-bold">Notes (optional)</span>
            <input
              type="text"
              value={medNotes}
              onChange={(e) => setMedNotes(e.target.value)}
              placeholder="Optional doctor instructions"
              className="min-h-[44px] rounded-xl border-2 border-[var(--color-border)] px-4 text-sm font-semibold"
            />
          </label>

          {overlapPrompt && (
            <div className="flex flex-col gap-2 rounded-xl border-2 border-[var(--color-warn)] bg-[var(--color-warn-bg)] p-3 text-sm font-bold text-[var(--color-warn)]">
              <span>{overlapPrompt}</span>
              <button
                type="button"
                disabled={busy}
                onClick={async () => {
                  setBusy(true);
                  try {
                    await addDraftMedicine(true);
                  } finally {
                    setBusy(false);
                  }
                }}
                className="self-start rounded-lg bg-[var(--color-warn)] px-3 py-1.5 text-white"
              >
                Confirm &amp; Schedule Both
              </button>
            </div>
          )}

          <button
            type="button"
            disabled={busy || !medLabel.trim()}
            onClick={async () => {
              setBusy(true);
              try {
                await addDraftMedicine(false);
              } finally {
                setBusy(false);
              }
            }}
            className="inline-flex min-h-[48px] items-center justify-center gap-2 rounded-xl border-2 border-[var(--color-primary)] px-4 font-bold text-[var(--color-primary)] disabled:opacity-50"
          >
            <Plus className="h-5 w-5" aria-hidden="true" />
            Add Medicine Schedule
          </button>

          {savedMedSchedules.length > 0 && (
            <div className="flex flex-col gap-2 rounded-xl border-2 border-[var(--color-border)] p-3">
              <span className="text-sm font-extrabold uppercase tracking-wide text-[var(--color-text-muted)]">
                Configured Medicine Schedules ({savedMedSchedules.length})
              </span>
              {savedMedSchedules.map((s) => (
                <div
                  key={s.id}
                  className="flex items-center justify-between gap-2 rounded-lg bg-[var(--color-surface-muted)] px-3 py-2 text-sm font-semibold"
                >
                  <div>
                    <span className="font-bold">{s.medicine_name || "Medicine"}</span>{" "}
                    <span>• {s.scheduled_time}</span>{" "}
                    <span className="text-xs text-[var(--color-text-muted)]">
                      ({s.recurrence_type === "DATE_RANGE" ? `${s.start_date} → ${s.end_date}` : "Daily"})
                    </span>
                  </div>
                  <button
                    type="button"
                    aria-label={`Delete ${s.medicine_name ?? "medicine"} ${s.scheduled_time}`}
                    onClick={async () => {
                      if (!elderId) return;
                      await deleteElderSchedule(elderId, s.id);
                      setSavedMedSchedules((prev) => prev.filter((item) => item.id !== s.id));
                    }}
                    className="rounded p-1 text-[var(--color-danger)] hover:bg-white"
                  >
                    <Trash2 className="h-4 w-4" aria-hidden="true" />
                  </button>
                </div>
              ))}
            </div>
          )}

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
            label={busy ? "Saving..." : alreadyPaired ? "Save & Finish" : "Show Pairing Code"}
            disabled={busy}
            onClick={handleStep4}
          />
        </section>
      )}

      {step === 5 && (
        <section className="flex flex-col items-center gap-5 rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] p-6 text-center">
          <CheckCircle2 className="h-12 w-12 text-[var(--color-safe)]" aria-hidden="true" />
          {alreadyPaired ? (
            <>
              <h2 className="text-2xl font-extrabold">Elder Phone Already Paired</h2>
              <p className="text-lg text-[var(--color-text-muted)]">
                {elderName}&apos;s phone is permanently linked. To pair a different phone,
                remove the current device from the Family Dashboard first.
              </p>
            </>
          ) : (
            <>
              <h2 className="text-2xl font-extrabold">Ready to Pair Elder Phone</h2>
              <p className="text-lg text-[var(--color-text-muted)]">
                Open <strong>/elder</strong> on {elderName}&apos;s phone and enter this
                unique code:
              </p>
              <div className="rounded-2xl bg-[var(--color-surface-muted)] px-8 py-5 font-mono text-4xl font-extrabold tracking-widest">
                {pairingCode || "DEMO-PAIR-1001"}
              </div>
            </>
          )}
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
