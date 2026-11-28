"use client";

import { ArrowDown, ArrowUp, Plus, Trash2 } from "lucide-react";

export interface DraftContact {
  name: string;
  phone: string;
  priority: number;
}

export interface ContactListProps {
  contacts: DraftContact[];
  onChange: (next: DraftContact[]) => void;
}

export function ContactList({ contacts, onChange }: ContactListProps) {
  function updateField(index: number, field: "name" | "phone", value: string) {
    const next = contacts.map((c, i) => (i === index ? { ...c, [field]: value } : c));
    onChange(next);
  }

  function moveContact(index: number, delta: -1 | 1) {
    const target = index + delta;
    if (target < 0 || target >= contacts.length) return;
    const copy = [...contacts];
    const [moved] = copy.splice(index, 1);
    copy.splice(target, 0, moved);
    onChange(copy.map((c, i) => ({ ...c, priority: i + 1 })));
  }

  function addContact() {
    if (contacts.length >= 3) return;
    onChange([
      ...contacts,
      { name: "", phone: "", priority: contacts.length + 1 },
    ]);
  }

  function removeContact(index: number) {
    if (contacts.length <= 1) return;
    const next = contacts
      .filter((_, i) => i !== index)
      .map((c, i) => ({ ...c, priority: i + 1 }));
    onChange(next);
  }

  return (
    <div className="flex flex-col gap-4">
      {contacts.map((contact, idx) => (
        <div
          key={idx}
          className="flex flex-col gap-3 rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] p-4"
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-lg font-extrabold">
              Priority {idx + 1} Contact
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => moveContact(idx, -1)}
                disabled={idx === 0}
                className="flex min-h-[44px] items-center gap-1 rounded-xl border border-[var(--color-border)] px-3 text-sm font-bold disabled:opacity-40"
              >
                <ArrowUp className="h-4 w-4" aria-hidden="true" />
                <span>Up</span>
              </button>
              <button
                type="button"
                onClick={() => moveContact(idx, 1)}
                disabled={idx === contacts.length - 1}
                className="flex min-h-[44px] items-center gap-1 rounded-xl border border-[var(--color-border)] px-3 text-sm font-bold disabled:opacity-40"
              >
                <ArrowDown className="h-4 w-4" aria-hidden="true" />
                <span>Down</span>
              </button>
              {contacts.length > 1 && (
                <button
                  type="button"
                  onClick={() => removeContact(idx)}
                  className="flex min-h-[44px] items-center gap-1 rounded-xl border border-[var(--color-sos)] px-3 text-sm font-bold text-[var(--color-sos)]"
                >
                  <Trash2 className="h-4 w-4" aria-hidden="true" />
                  <span>Remove</span>
                </button>
              )}
            </div>
          </div>

          <input
            type="text"
            value={contact.name}
            onChange={(e) => updateField(idx, "name", e.target.value)}
            placeholder="Name (e.g. Ravi - Son)"
            className="min-h-[52px] rounded-xl border-2 border-[var(--color-border)] px-4 text-lg font-semibold"
          />
          <input
            type="tel"
            value={contact.phone}
            onChange={(e) => updateField(idx, "phone", e.target.value)}
            placeholder="+919876543210"
            className="min-h-[52px] rounded-xl border-2 border-[var(--color-border)] px-4 text-lg font-semibold"
          />
        </div>
      ))}

      {contacts.length < 3 && (
        <button
          type="button"
          onClick={addContact}
          className="flex min-h-[56px] items-center justify-center gap-2 rounded-2xl border-2 border-dashed border-[var(--color-border)] bg-[var(--color-surface)] px-4 text-lg font-bold"
        >
          <Plus className="h-5 w-5" aria-hidden="true" />
          <span>Add Contact ({contacts.length}/3)</span>
        </button>
      )}
    </div>
  );
}
