"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { API_BASE, fetchElderIncidents, type ElderIncidentsResponse } from "./api";
import { useAuthStore, useElderStore } from "./store";

export type StreamStatus =
  | "connecting"
  | "live"
  | "reconnecting"
  | "polling"
  | "error";

export interface UseIncidentStreamResult {
  data: ElderIncidentsResponse | null;
  status: StreamStatus;
  isReconnecting: boolean;
  error: string | null;
  lastEventAt: number;
  refresh: () => Promise<void>;
}

/**
 * Subscribes to /api/stream/{elder_id} via fetch-based SSE (supports Bearer auth
 * for non-demo elders like elder_id=2) or EventSource, with polling fallback.
 */
export function useIncidentStream(
  elderId: string,
  enabled = true
): UseIncidentStreamResult {
  const [data, setData] = useState<ElderIncidentsResponse | null>(null);
  const [status, setStatus] = useState<StreamStatus>("connecting");
  const [error, setError] = useState<string | null>(null);
  const [lastEventAt, setLastEventAt] = useState<number>(0);
  const retryCountRef = useRef(0);

  const numericId = Number(String(elderId).replace(/\D+/g, "")) || 1;

  const refresh = useCallback(async () => {
    try {
      const snapshot = await fetchElderIncidents(String(numericId));
      setData(snapshot);
      setError(null);
    } catch (err) {
      setError((err as Error).message);
    }
  }, [numericId]);

  useEffect(() => {
    if (!enabled || !elderId) return;

    let cancelled = false;
    let abortCtrl: AbortController | null = null;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
    let pollTimer: ReturnType<typeof setInterval> | null = null;

    const stopPolling = () => {
      if (pollTimer) {
        clearInterval(pollTimer);
        pollTimer = null;
      }
    };

    const startPollingFallback = () => {
      if (pollTimer) return;
      refresh();
      pollTimer = setInterval(refresh, 3000);
    };

    const connect = async () => {
      if (cancelled) return;
      setStatus(retryCountRef.current > 0 ? "reconnecting" : "connecting");

      const token =
        useAuthStore.getState().accessToken ?? useElderStore.getState().deviceToken;
      abortCtrl = new AbortController();

      try {
        const res = await fetch(`${API_BASE}/api/stream/${numericId}`, {
          headers: token ? { Authorization: `Bearer ${token}` } : {},
          credentials: "include",
          signal: abortCtrl.signal,
        });

        if (!res.ok || !res.body) {
          // 401/403 → elder not yet linked or token expired; fall back to polling
          if (res.status === 401 || res.status === 403) {
            setStatus("polling");
            startPollingFallback();
            return;
          }
          throw new Error(`Stream HTTP ${res.status}`);
        }

        retryCountRef.current = 0;
        setStatus("live");
        setError(null);
        stopPolling();
        refresh();

        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";

        while (!cancelled) {
          const { done, value } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const frames = buffer.split("\n\n");
          buffer = frames.pop() ?? "";
          for (const frame of frames) {
            if (frame.includes("data:")) {
              setLastEventAt(Date.now());
              refresh();
            }
          }
        }

        if (!cancelled) {
          throw new Error("Stream closed");
        }
      } catch (err) {
        if (cancelled || (err as Error).name === "AbortError") return;
        setStatus("reconnecting");
        startPollingFallback();
        const delayMs = Math.min(10_000, 2000 * Math.pow(2, retryCountRef.current));
        retryCountRef.current += 1;
        reconnectTimer = setTimeout(connect, delayMs);
      }
    };

    connect();

    const handleFocus = () => refresh();
    const handleVisibility = () => {
      if (document.visibilityState === "visible") refresh();
    };
    window.addEventListener("focus", handleFocus);
    document.addEventListener("visibilitychange", handleVisibility);

    return () => {
      cancelled = true;
      abortCtrl?.abort();
      if (reconnectTimer) clearTimeout(reconnectTimer);
      stopPolling();
      window.removeEventListener("focus", handleFocus);
      document.removeEventListener("visibilitychange", handleVisibility);
    };
  }, [elderId, numericId, enabled, refresh]);

  return {
    data,
    status,
    isReconnecting: status === "reconnecting",
    error,
    lastEventAt,
    refresh,
  };
}
