"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Save } from "lucide-react";
import { BigButton } from "@/components/ui/BigButton";
import { fetchAdultProfile, updateAdultProfile } from "@/lib/api";
import type { LanguageCode } from "@/lib/api-types";
import { useAuthStore } from "@/lib/store";

export default function FamilyProfilePage() {
  const router = useRouter();
  const accessToken = useAuthStore((s) => s.accessToken);
  const user = useAuthStore((s) => s.user);
  const setUser = useAuthStore((s) => s.setUser);

  const [fullName, setFullName] = useState(user?.full_name ?? "");
  const [phoneNumber, setPhoneNumber] = useState(user?.phone_number ?? "");
  const [preferredLanguage, setPreferredLanguage] = useState<LanguageCode>(
    user?.preferred_language ?? "te"
  );
  const [relationship, setRelationship] = useState(
    user?.relationship_to_elder ?? "Son / Daughter"
  );
  const [address, setAddress] = useState(user?.address ?? "");
  const [emergencyName, setEmergencyName] = useState(
    user?.emergency_contact_name ?? ""
  );
  const [emergencyPhone, setEmergencyPhone] = useState(
    user?.emergency_contact_phone ?? ""
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!accessToken) {
      router.replace("/family/login");
      return;
    }
    let active = true;
    fetchAdultProfile()
      .then((profile) => {
        if (!active) return;
        setUser(profile);
        setFullName(profile.full_name ?? "");
        setPhoneNumber(profile.phone_number ?? "");
        setPreferredLanguage(profile.preferred_language ?? "te");
        setRelationship(profile.relationship_to_elder ?? "Son / Daughter");
        setAddress(profile.address ?? "");
        setEmergencyName(profile.emergency_contact_name ?? "");
        setEmergencyPhone(profile.emergency_contact_phone ?? "");
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [accessToken, router, setUser]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const updated = await updateAdultProfile({
        full_name: fullName,
        phone_number: phoneNumber,
        preferred_language: preferredLanguage,
        relationship_to_elder: relationship,
        address: address || undefined,
        emergency_contact_name: emergencyName,
        emergency_contact_phone: emergencyPhone,
      });
      setUser(updated);
      router.push("/family/setup");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (!accessToken) return null;

  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col justify-center gap-6 p-6">
      <div>
        <h1 className="text-3xl font-extrabold">Complete Family Details</h1>
        <p className="mt-1 text-base text-[var(--color-text-muted)]">
          Required once before setting up your elder&apos;s pairing code.
        </p>
      </div>

      {error && (
        <p className="rounded-xl bg-[var(--color-warn-bg)] p-4 text-base font-bold text-[var(--color-warn)]">
          {error}
        </p>
      )}

      <form
        onSubmit={handleSubmit}
        className="flex flex-col gap-4 rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] p-5"
      >
        <label className="flex flex-col gap-1.5">
          <span className="text-base font-bold">Your Full Name</span>
          <input
            type="text"
            required
            minLength={2}
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            className="min-h-[52px] rounded-xl border-2 border-[var(--color-border)] px-4 text-lg"
          />
        </label>

        <label className="flex flex-col gap-1.5">
          <span className="text-base font-bold">Your Phone Number</span>
          <input
            type="tel"
            required
            minLength={7}
            value={phoneNumber}
            onChange={(e) => setPhoneNumber(e.target.value)}
            placeholder="+919876543210"
            className="min-h-[52px] rounded-xl border-2 border-[var(--color-border)] px-4 text-lg"
          />
        </label>

        <label className="flex flex-col gap-1.5">
          <span className="text-base font-bold">Relationship to Elder</span>
          <input
            type="text"
            required
            minLength={2}
            value={relationship}
            onChange={(e) => setRelationship(e.target.value)}
            placeholder="Son / Daughter / Caregiver"
            className="min-h-[52px] rounded-xl border-2 border-[var(--color-border)] px-4 text-lg"
          />
        </label>

        <label className="flex flex-col gap-1.5">
          <span className="text-base font-bold">Preferred Language</span>
          <select
            value={preferredLanguage}
            onChange={(e) => setPreferredLanguage(e.target.value as LanguageCode)}
            className="min-h-[52px] rounded-xl border-2 border-[var(--color-border)] bg-white px-4 text-lg"
          >
            <option value="te">Telugu (తెలుగు)</option>
            <option value="hi">Hindi (हिन्दी)</option>
            <option value="ta">Tamil (தமிழ்)</option>
            <option value="en">English</option>
          </select>
        </label>

        <label className="flex flex-col gap-1.5">
          <span className="text-base font-bold">Address (optional)</span>
          <input
            type="text"
            value={address}
            onChange={(e) => setAddress(e.target.value)}
            placeholder="Hyderabad, Telangana"
            className="min-h-[52px] rounded-xl border-2 border-[var(--color-border)] px-4 text-lg"
          />
        </label>

        <label className="flex flex-col gap-1.5">
          <span className="text-base font-bold">Backup Emergency Contact Name</span>
          <input
            type="text"
            required
            minLength={2}
            value={emergencyName}
            onChange={(e) => setEmergencyName(e.target.value)}
            placeholder="Anitha"
            className="min-h-[52px] rounded-xl border-2 border-[var(--color-border)] px-4 text-lg"
          />
        </label>

        <label className="flex flex-col gap-1.5">
          <span className="text-base font-bold">Backup Emergency Contact Phone</span>
          <input
            type="tel"
            required
            minLength={7}
            value={emergencyPhone}
            onChange={(e) => setEmergencyPhone(e.target.value)}
            placeholder="+919876543211"
            className="min-h-[52px] rounded-xl border-2 border-[var(--color-border)] px-4 text-lg"
          />
        </label>

        <BigButton
          type="submit"
          icon={<Save className="h-7 w-7" />}
          label={busy ? "Saving..." : "Save & Continue to Elder Setup"}
          disabled={busy}
        />
      </form>
    </main>
  );
}
