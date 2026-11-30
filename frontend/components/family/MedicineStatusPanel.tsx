"use client";

import { useCallback, useEffect, useState } from "react";
import { Check, Pause, Pencil, Play, Plus, Trash2, X } from "lucide-react";
import {
  createElderSchedule,
  deleteElderSchedule,
  getElderSchedules,
  updateElderSchedule,
  type BackendScheduleItem,
} from "@/lib/api";

function formatBadge(item: BackendScheduleItem): { label: string; tone: string } {
  if (item.completed_at) {
    return { label: "COMPLETED", tone: "bg-[var(--color-surface-muted)] text-[var(--color-text-muted)]" };
  }
  if (!item.enabled) {
    return { label: "PAUSED", tone: "bg-[var(--color-surface-muted)] text-[var(--color-text-muted)]" };
  }
  if (item.today_status === "TAKEN") {
    return { label: "TAKEN", tone: "bg-[var(--color-safe-bg)] text-[var(--color-safe)]" };
  }
  if (item.delivery_status === "cancelled_by_adult") {
    return { label: "FOLLOW-UP CANCELLED", tone: "bg-[var(--color-surface-muted)] text-[var(--color-text-muted)]" };
  }
  if (item.today_status === "MISSED_UNCONFIRMED") {
    return { label: "MISSED / UNCONFIRMED", tone: "bg-[var(--color-danger)] text-white" };
  }
  if (item.delivery_status === "not_taken") {
    return { label: "NOT TAKEN", tone: "bg-[var(--color-warn-bg)] text-[var(--color-warn)]" };
  }
  if (item.today_status === "LATER" || item.today_status === "DELAYED") {
    return { label: "FOLLOW-UP SCHEDULED", tone: "bg-[var(--color-warn-bg)] text-[var(--color-warn)]" };
  }
  return { label: "PENDING", tone: "bg-[var(--color-surface-muted)] text-[var(--color-text)]" };
}

export function MedicineStatusPanel({
  elderId,
  refreshKey,
  onChanged,
}: {
  elderId: string;
  refreshKey: number;
  onChanged?: () => void;
}) {
  const [items, setItems] = useState<BackendScheduleItem[]>([]);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editName, setEditName] = useState("");
  const [editDosage, setEditDosage] = useState("");
  const [editTime, setEditTime] = useState("08:30");
  const [editRecurrence, setEditRecurrence] = useState<"DAILY" | "DATE_RANGE">("DAILY");
  const [editStartDate, setEditStartDate] = useState("");
  const [editEndDate, setEditEndDate] = useState("");
  const [editNotes, setEditNotes] = useState("");
  const [editOverlapMsg, setEditOverlapMsg] = useState<string | null>(null);

  const [showAdd, setShowAdd] = useState(false);
  const [addName, setAddName] = useState("");
  const [addDosage, setAddDosage] = useState("");
  const [addTimes, setAddTimes] = useState<string[]>(["09:00"]);
  const [addRecurrence, setAddRecurrence] = useState<"DAILY" | "DATE_RANGE">("DAILY");
  const [addStartDate, setAddStartDate] = useState("");
  const [addEndDate, setAddEndDate] = useState("");
  const [addNotes, setAddNotes] = useState("");
  const [addOverlapMsg, setAddOverlapMsg] = useState<string | null>(null);

  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [adding, setAdding] = useState(false);

  const loadSchedules = useCallback(async () => {
    if (!elderId) return;
    const all = await getElderSchedules(elderId);
    setItems(all.filter((s) => s.kind === "MEDICINE"));
  }, [elderId]);

  useEffect(() => {
    loadSchedules().catch(() => {});
  }, [loadSchedules, refreshKey]);

  function startEdit(s: BackendScheduleItem) {
    setEditingId(s.id);
    setEditName(s.medicine_name ?? "");
    setEditDosage(s.dosage_label ?? "");
    setEditTime(s.scheduled_time.slice(0, 5));
    setEditRecurrence(s.recurrence_type === "DATE_RANGE" ? "DATE_RANGE" : "DAILY");
    setEditStartDate(s.start_date ?? "");
    setEditEndDate(s.end_date ?? "");
    setEditNotes(s.notes ?? "");
    setEditOverlapMsg(null);
    setErrorMsg(null);
  }

  async function handleSaveEdit(scheduleId: number, confirmOverlap = false) {
    if (!editName.trim()) return;
    setBusyId(scheduleId);
    setErrorMsg(null);
    setEditOverlapMsg(null);
    try {
      await updateElderSchedule(elderId, scheduleId, {
        medicine_name: editName.trim(),
        dosage_label: editDosage.trim(),
        scheduled_time: editTime,
        recurrence_type: editRecurrence,
        start_date: editRecurrence === "DATE_RANGE" ? editStartDate || null : null,
        end_date: editRecurrence === "DATE_RANGE" ? editEndDate || null : null,
        notes: editNotes.trim() || null,
        confirm_overlap: confirmOverlap,
      });
      setEditingId(null);
      await loadSchedules();
      onChanged?.();
    } catch (err) {
      const msg = (err as Error).message || "Failed to update schedule.";
      if (msg.toLowerCase().includes("confirm overlap")) {
        setEditOverlapMsg(msg);
      } else {
        setErrorMsg(msg);
      }
    } finally {
      setBusyId(null);
    }
  }

  async function handleTogglePause(s: BackendScheduleItem) {
    setBusyId(s.id);
    setErrorMsg(null);
    try {
      await updateElderSchedule(elderId, s.id, { enabled: !s.enabled });
      await loadSchedules();
      onChanged?.();
    } catch (err) {
      setErrorMsg((err as Error).message || "Failed to toggle schedule.");
    } finally {
      setBusyId(null);
    }
  }

  async function handleDelete(scheduleId: number) {
    setBusyId(scheduleId);
    setErrorMsg(null);
    try {
      await deleteElderSchedule(elderId, scheduleId);
      setItems((prev) => prev.filter((s) => s.id !== scheduleId));
      onChanged?.();
    } catch (err) {
      setErrorMsg((err as Error).message || "Failed to delete schedule.");
    } finally {
      setBusyId(null);
    }
  }

  async function handleAddSchedule(confirmOverlap = false) {
    if (!addName.trim()) return;
    const uniqueTimes = Array.from(new Set(addTimes.map((t) => t.trim()).filter(Boolean)));
    if (uniqueTimes.length === 0) return;
    setAdding(true);
    setErrorMsg(null);
    setAddOverlapMsg(null);
    try {
      for (const timeSlot of uniqueTimes) {
        await createElderSchedule(elderId, {
          type: "medicine",
          label: addName.trim(),
          dosage_label: addDosage.trim(),
          time_of_day: timeSlot,
          recurrence_type: addRecurrence,
          start_date: addRecurrence === "DATE_RANGE" ? addStartDate || null : null,
          end_date: addRecurrence === "DATE_RANGE" ? addEndDate || null : null,
          notes: addNotes.trim() || null,
          confirm_overlap: confirmOverlap,
        });
      }
      setAddName("");
      setAddDosage("");
      setAddTimes(["09:00"]);
      setAddNotes("");
      setShowAdd(false);
      await loadSchedules();
      onChanged?.();
    } catch (err) {
      const msg = (err as Error).message || "Failed to add medicine schedule.";
      if (msg.toLowerCase().includes("confirm overlap")) {
        setAddOverlapMsg(msg);
      } else {
        setErrorMsg(msg);
      }
    } finally {
      setAdding(false);
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-bold uppercase tracking-wide text-[var(--color-text-muted)]">
          {items.length} Medicine Schedule{items.length === 1 ? "" : "s"}
        </span>
        <button
          type="button"
          onClick={() => {
            setShowAdd((v) => !v);
            setAddOverlapMsg(null);
            setErrorMsg(null);
          }}
          className="inline-flex items-center gap-1 rounded-xl border-2 border-[var(--color-primary)] px-3 py-1.5 text-xs font-extrabold text-[var(--color-primary)]"
        >
          <Plus className="h-4 w-4" aria-hidden="true" />
          {showAdd ? "Close" : "Add Medicine"}
        </button>
      </div>

      {errorMsg && (
        <div className="rounded-xl border border-[var(--color-danger)] bg-[var(--color-danger-bg)] px-3 py-2 text-xs font-bold text-[var(--color-danger)]">
          {errorMsg}
        </div>
      )}

      {showAdd && (
        <div className="flex flex-col gap-2 rounded-2xl border-2 border-[var(--color-primary)] bg-[var(--color-surface)] p-4 text-sm">
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            <input
              type="text"
              value={addName}
              onChange={(e) => setAddName(e.target.value)}
              placeholder="Medicine name (e.g. Dolo 650)"
              className="rounded-xl border border-[var(--color-border)] px-3 py-2 font-semibold"
            />
            <input
              type="text"
              value={addDosage}
              onChange={(e) => setAddDosage(e.target.value)}
              placeholder="Dosage (optional)"
              className="rounded-xl border border-[var(--color-border)] px-3 py-2"
            />
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setAddRecurrence("DAILY")}
              className={`rounded-lg border px-3 py-1 text-xs font-bold ${
                addRecurrence === "DAILY"
                  ? "border-[var(--color-primary)] bg-[var(--color-primary)] text-white"
                  : "border-[var(--color-border)]"
              }`}
            >
              Daily
            </button>
            <button
              type="button"
              onClick={() => setAddRecurrence("DATE_RANGE")}
              className={`rounded-lg border px-3 py-1 text-xs font-bold ${
                addRecurrence === "DATE_RANGE"
                  ? "border-[var(--color-primary)] bg-[var(--color-primary)] text-white"
                  : "border-[var(--color-border)]"
              }`}
            >
              Date Range
            </button>
            {addRecurrence === "DATE_RANGE" && (
              <>
                <input
                  type="date"
                  value={addStartDate}
                  onChange={(e) => setAddStartDate(e.target.value)}
                  className="rounded-lg border border-[var(--color-border)] px-2 py-1 text-xs"
                />
                <input
                  type="date"
                  value={addEndDate}
                  onChange={(e) => setAddEndDate(e.target.value)}
                  className="rounded-lg border border-[var(--color-border)] px-2 py-1 text-xs"
                />
              </>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {addTimes.map((tVal, idx) => (
              <div key={idx} className="flex items-center gap-1">
                <input
                  type="time"
                  value={tVal}
                  onChange={(e) =>
                    setAddTimes((prev) => prev.map((v, i) => (i === idx ? e.target.value : v)))
                  }
                  className="rounded-lg border border-[var(--color-border)] px-2 py-1 text-xs font-semibold"
                />
                {addTimes.length > 1 && (
                  <button
                    type="button"
                    aria-label="Remove time"
                    onClick={() => setAddTimes((prev) => prev.filter((_, i) => i !== idx))}
                    className="rounded p-1 text-[var(--color-danger)]"
                  >
                    <X className="h-3.5 w-3.5" aria-hidden="true" />
                  </button>
                )}
              </div>
            ))}
            <button
              type="button"
              onClick={() => setAddTimes((prev) => [...prev, "20:00"])}
              className="rounded-lg border border-[var(--color-border)] px-2 py-1 text-xs font-bold"
            >
              + Time
            </button>
          </div>

          <input
            type="text"
            value={addNotes}
            onChange={(e) => setAddNotes(e.target.value)}
            placeholder="Notes (optional)"
            className="rounded-xl border border-[var(--color-border)] px-3 py-1.5 text-xs"
          />

          {addOverlapMsg && (
            <div className="flex flex-col gap-1 rounded-xl border border-[var(--color-warn)] bg-[var(--color-warn-bg)] p-2 text-xs font-bold text-[var(--color-warn)]">
              <span>{addOverlapMsg}</span>
              <button
                type="button"
                disabled={adding}
                onClick={() => handleAddSchedule(true)}
                className="self-start rounded-lg bg-[var(--color-warn)] px-3 py-1 text-white"
              >
                Confirm &amp; Schedule Both
              </button>
            </div>
          )}

          <div className="flex justify-end gap-2">
            <button
              type="button"
              disabled={adding || !addName.trim()}
              onClick={() => handleAddSchedule(false)}
              className="rounded-xl bg-[var(--color-primary)] px-4 py-1.5 text-xs font-extrabold text-white disabled:opacity-50"
            >
              {adding ? "Saving..." : "Save Schedule"}
            </button>
          </div>
        </div>
      )}

      {items.map((sched) => {
        const badge = formatBadge(sched);
        const isEditing = editingId === sched.id;
        return (
          <div
            key={`${sched.id}-${sched.active_log_id ?? "none"}`}
            className="rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] p-4 text-sm"
          >
            {isEditing ? (
              <div className="flex flex-col gap-2">
                <div className="flex flex-wrap gap-2">
                  <input
                    type="text"
                    value={editName}
                    onChange={(e) => setEditName(e.target.value)}
                    placeholder="Medicine name"
                    className="min-w-[160px] flex-1 rounded-xl border border-[var(--color-border)] px-3 py-2 font-semibold"
                  />
                  <input
                    type="text"
                    value={editDosage}
                    onChange={(e) => setEditDosage(e.target.value)}
                    placeholder="Dosage"
                    className="w-36 rounded-xl border border-[var(--color-border)] px-3 py-2"
                  />
                  <input
                    type="time"
                    value={editTime}
                    onChange={(e) => setEditTime(e.target.value)}
                    className="rounded-xl border border-[var(--color-border)] px-3 py-2 font-semibold"
                  />
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <select
                    value={editRecurrence}
                    onChange={(e) => setEditRecurrence(e.target.value as "DAILY" | "DATE_RANGE")}
                    className="rounded-xl border border-[var(--color-border)] px-2 py-1.5 text-xs font-bold"
                  >
                    <option value="DAILY">Daily</option>
                    <option value="DATE_RANGE">Date Range</option>
                  </select>
                  {editRecurrence === "DATE_RANGE" && (
                    <>
                      <input
                        type="date"
                        value={editStartDate}
                        onChange={(e) => setEditStartDate(e.target.value)}
                        className="rounded-lg border border-[var(--color-border)] px-2 py-1 text-xs"
                      />
                      <input
                        type="date"
                        value={editEndDate}
                        onChange={(e) => setEditEndDate(e.target.value)}
                        className="rounded-lg border border-[var(--color-border)] px-2 py-1 text-xs"
                      />
                    </>
                  )}
                  <input
                    type="text"
                    value={editNotes}
                    onChange={(e) => setEditNotes(e.target.value)}
                    placeholder="Notes"
                    className="flex-1 rounded-lg border border-[var(--color-border)] px-2 py-1 text-xs"
                  />
                </div>
                {editOverlapMsg && (
                  <div className="flex items-center justify-between gap-2 rounded-xl border border-[var(--color-warn)] bg-[var(--color-warn-bg)] p-2 text-xs font-bold text-[var(--color-warn)]">
                    <span>{editOverlapMsg}</span>
                    <button
                      type="button"
                      disabled={busyId === sched.id}
                      onClick={() => handleSaveEdit(sched.id, true)}
                      className="rounded-lg bg-[var(--color-warn)] px-3 py-1 text-white"
                    >
                      Confirm Overlap
                    </button>
                  </div>
                )}
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={busyId === sched.id}
                    onClick={() => handleSaveEdit(sched.id, false)}
                    className="inline-flex items-center gap-1 rounded-xl bg-[var(--color-safe)] px-3 py-1.5 font-bold text-white"
                  >
                    <Check className="h-4 w-4" aria-hidden="true" />
                    Save
                  </button>
                  <button
                    type="button"
                    onClick={() => setEditingId(null)}
                    className="inline-flex items-center gap-1 rounded-xl border border-[var(--color-border)] px-3 py-1.5 font-bold"
                  >
                    <X className="h-4 w-4" aria-hidden="true" />
                    Cancel
                  </button>
                </div>
              </div>
            ) : (
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <p className="text-base font-extrabold">
                    {sched.medicine_name || "Medicine"}{" "}
                    <span className="font-bold text-[var(--color-primary)]">
                      • {sched.scheduled_time}
                    </span>
                    {sched.dosage_label ? (
                      <span className="font-semibold text-[var(--color-text-muted)]">
                        {" "}
                        ({sched.dosage_label})
                      </span>
                    ) : null}
                  </p>
                  <p className="text-xs text-[var(--color-text-muted)]">
                    {sched.recurrence_type === "DATE_RANGE"
                      ? `Date Range: ${sched.start_date} → ${sched.end_date}`
                      : "Daily"}
                    {sched.notes ? ` • ${sched.notes}` : ""}
                    {typeof sched.attempt_count === "number" && sched.attempt_count > 0
                      ? ` • Attempt #${sched.attempt_count}`
                      : ""}
                    {typeof sched.missed_count === "number" && sched.missed_count > 0
                      ? ` • Missed: ${sched.missed_count}`
                      : ""}
                    {sched.delivery_status
                      ? ` • Delivery: ${sched.delivery_status}`
                      : ""}
                    {(sched.next_reminder_at || sched.deferred_until) && sched.today_status !== "TAKEN"
                      ? ` • Next follow-up: ${new Date(
                          (sched.next_reminder_at || sched.deferred_until)!
                        ).toLocaleTimeString([], {
                          hour: "2-digit",
                          minute: "2-digit",
                        })}`
                      : ""}
                    {sched.responded_at
                      ? ` • Last response: ${new Date(sched.responded_at).toLocaleTimeString([], {
                          hour: "2-digit",
                          minute: "2-digit",
                        })}`
                      : ""}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <span className={`rounded-full px-2.5 py-0.5 text-xs font-extrabold ${badge.tone}`}>
                    {badge.label}
                  </span>
                  <button
                    type="button"
                    aria-label={sched.enabled ? `Pause ${sched.medicine_name}` : `Resume ${sched.medicine_name}`}
                    disabled={busyId === sched.id}
                    onClick={() => handleTogglePause(sched)}
                    className="rounded-lg border border-[var(--color-border)] p-1.5 hover:bg-[var(--color-surface-muted)]"
                  >
                    {sched.enabled ? (
                      <Pause className="h-4 w-4" aria-hidden="true" />
                    ) : (
                      <Play className="h-4 w-4 text-[var(--color-safe)]" aria-hidden="true" />
                    )}
                  </button>
                  <button
                    type="button"
                    aria-label={`Edit ${sched.medicine_name}`}
                    disabled={busyId === sched.id}
                    onClick={() => startEdit(sched)}
                    className="rounded-lg border border-[var(--color-border)] p-1.5 hover:bg-[var(--color-surface-muted)]"
                  >
                    <Pencil className="h-4 w-4" aria-hidden="true" />
                  </button>
                  <button
                    type="button"
                    aria-label={`Delete ${sched.medicine_name}`}
                    disabled={busyId === sched.id}
                    onClick={() => handleDelete(sched.id)}
                    className="rounded-lg border border-[var(--color-border)] p-1.5 text-[var(--color-danger)] hover:bg-[var(--color-danger-bg)]"
                  >
                    <Trash2 className="h-4 w-4" aria-hidden="true" />
                  </button>
                </div>
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
