"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { ArrowLeft, Save } from "lucide-react";
import { updateAdultProfile } from "@/lib/api";
import type { LanguageCode } from "@/lib/api-types";
import { useElderStore } from "@/lib/store";
import { SUPPORTED_LANGUAGES } from "@/lib/voice/languageManager";

export default function AdultProfilePage() {
  const router = useRouter();
  const adultToken = useElderStore((s) => s.adultToken);
  const adultUser = useElderStore((s) => s.adultUser);
  const setAdultSession = useElderStore((s) => s.setAdultSession);

  const [fullName, setFullName] = useState(adultUser?.full_name ?? "");
  const [phone, setPhone] = useState(adultUser?.phone_number ?? "");
  const [language, setLanguage] = useState<LanguageCode>(
    (adultUser?.preferred_language as LanguageCode) ?? "en"
  );
  const [relationship, setRelationship] = useState(adultUser?.relationship_to_elder ?? "");
  const [address, setAddress] = useState(adultUser?.address ?? "");
  const [emgName, setEmgName] = useState(adultUser?.emergency_contact_name ?? "");
  const [emgPhone, setEmgPhone] = useState(adultUser?.emergency_contact_phone ?? "");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!adultToken) {
      router.push("/family/auth");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const updated = await updateAdultProfile({
        full_name: fullName,
        phone_number: phone,
        preferred_language: language,
        relationship_to_elder: relationship,
        address: address || undefined,
        emergency_contact_name: emgName,
        emergency_contact_phone: emgPhone,
      });
      setAdultSession(adultToken, updated);
      router.push("/family");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save profile.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-lg flex-col justify-center gap-6 p-6">
      <div className="flex items-center justify-between">
        <h1 className="text-3xl font-extrabold">Adult Profile</h1>
        <Link href="/family" className="flex items-center gap-1 text-sm font-bold text-[var(--color-primary)]">
          <ArrowLeft className="h-4 w-4" />
          <span>Dashboard</span>
        </Link>
      </div>

      <form onSubmit={handleSubmit} className="flex flex-col gap-4 rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-6">
        <label className="flex flex-col gap-1">
          <span className="text-sm font-bold">Full Name</span>
          <input required value={fullName} onChange={(e) => setFullName(e.target.value)} className="rounded-xl border border-[var(--color-border)] px-3 py-2" />
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-sm font-bold">Phone Number</span>
          <input required value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="+919876543210" className="rounded-xl border border-[var(--color-border)] px-3 py-2" />
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-sm font-bold">Preferred Language</span>
          <select value={language} onChange={(e) => setLanguage(e.target.value as LanguageCode)} className="rounded-xl border border-[var(--color-border)] px-3 py-2">
            {SUPPORTED_LANGUAGES.map((l) => (
              <option key={l.code} value={l.code}>{l.nativeName} ({l.name})</option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-sm font-bold">Relationship to Elder</span>
          <input required value={relationship} onChange={(e) => setRelationship(e.target.value)} placeholder="Son / Daughter / Caregiver" className="rounded-xl border border-[var(--color-border)] px-3 py-2" />
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-sm font-bold">Address (Optional)</span>
          <input value={address} onChange={(e) => setAddress(e.target.value)} className="rounded-xl border border-[var(--color-border)] px-3 py-2" />
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-sm font-bold">Emergency Contact Name</span>
          <input required value={emgName} onChange={(e) => setEmgName(e.target.value)} className="rounded-xl border border-[var(--color-border)] px-3 py-2" />
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-sm font-bold">Emergency Contact Phone</span>
          <input required value={emgPhone} onChange={(e) => setEmgPhone(e.target.value)} className="rounded-xl border border-[var(--color-border)] px-3 py-2" />
        </label>
        {error && <p className="rounded-lg bg-[var(--color-warn-bg)] p-3 text-sm font-bold text-[var(--color-warn)]">{error}</p>}
        <button type="submit" disabled={saving} className="flex items-center justify-center gap-2 rounded-xl bg-[var(--color-primary)] px-4 py-3 font-bold text-white">
          <Save className="h-4 w-4" />
          <span>{saving ? "Saving..." : "Save Profile"}</span>
        </button>
      </form>
    </main>
  );
}
