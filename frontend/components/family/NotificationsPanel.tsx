"use client";

import { useEffect, useState } from "react";
import { Bell, CheckCheck } from "lucide-react";
import {
  listElderNotifications,
  markAllElderNotificationsRead,
  markElderNotificationRead,
  type AdultNotificationItem,
} from "@/lib/api";

export function NotificationsPanel({
  elderNumericId,
  refreshKey,
}: {
  elderNumericId: number;
  refreshKey: number;
}) {
  const [items, setItems] = useState<AdultNotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);

  const loadNotifications = () => {
    if (!elderNumericId) return;
    listElderNotifications(elderNumericId, 30)
      .then((res) => {
        setItems(res.items);
        setUnreadCount(res.unread_count);
      })
      .catch(() => {});
  };

  useEffect(() => {
    loadNotifications();
    const timer = setInterval(loadNotifications, 5000);
    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [elderNumericId, refreshKey]);

  return (
    <section className="flex flex-col gap-3 rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] p-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Bell className="h-5 w-5 text-[var(--color-primary)]" />
          <h2 className="text-xl font-bold">Elder Notifications</h2>
          {unreadCount > 0 && (
            <span className="rounded-full bg-[var(--color-danger)] px-2.5 py-0.5 text-xs font-extrabold text-white">
              {unreadCount} unread
            </span>
          )}
        </div>
        {unreadCount > 0 && (
          <button
            type="button"
            onClick={() =>
              markAllElderNotificationsRead(elderNumericId)
                .then(() => loadNotifications())
                .catch(() => {})
            }
            className="flex items-center gap-1 rounded-xl border border-[var(--color-border)] px-3 py-1.5 text-xs font-bold"
          >
            <CheckCheck className="h-4 w-4" />
            <span>Mark all read</span>
          </button>
        )}
      </div>

      {items.length === 0 ? (
        <p className="text-sm text-[var(--color-text-muted)]">
          No elder response notifications yet.
        </p>
      ) : (
        <div className="flex max-h-96 flex-col gap-2 overflow-y-auto">
          {items.map((n) => (
            <div
              key={n.id}
              onClick={() => {
                if (!n.is_read) {
                  markElderNotificationRead(elderNumericId, n.id)
                    .then(() => loadNotifications())
                    .catch(() => {});
                }
              }}
              className={`cursor-pointer rounded-xl border p-3 text-sm ${
                n.is_read
                  ? "border-[var(--color-border)] bg-[var(--color-surface)]"
                  : "border-[var(--color-primary)] bg-[var(--color-surface-muted)]"
              }`}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="rounded-md bg-[var(--color-surface-muted)] px-2 py-0.5 text-xs font-extrabold">
                  {n.event_type}
                </span>
                <span className="text-xs text-[var(--color-text-muted)]">
                  {new Date(n.created_at).toLocaleTimeString([], {
                    hour: "2-digit",
                    minute: "2-digit",
                  })}
                </span>
              </div>

              <p className="mt-1.5 font-bold text-[var(--color-text)]">
                {n.translated_message}
              </p>

              {!n.translation_available && (
                <p className="text-xs font-semibold text-[var(--color-warn)]">
                  Translation unavailable — showing safe status summary
                </p>
              )}

              {n.original_transcript && (
                <p className="mt-1 text-xs text-[var(--color-text-muted)]">
                  Original ({n.elder_language.toUpperCase()}): &ldquo;{n.original_transcript}&rdquo;
                </p>
              )}

              <div className="mt-1 flex flex-wrap gap-3 text-xs text-[var(--color-text-muted)]">
                {n.medicine_name && <span>Medicine: {n.medicine_name}</span>}
                {n.detected_intent && <span>Intent: {n.detected_intent}</span>}
                {n.medicine_status && <span>Status: {n.medicine_status}</span>}
                {n.next_reminder_at && (
                  <span>
                    Next reminder:{" "}
                    {new Date(n.next_reminder_at).toLocaleTimeString([], {
                      hour: "2-digit",
                      minute: "2-digit",
                    })}
                  </span>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
