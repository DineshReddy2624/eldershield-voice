"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { API_BASE, fetchElderIncidents, type ElderIncidentsResponse } from "./api";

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
  refresh: () => Promise<void>;
}

/**
 * Subscribes to /api/stream/{elder_id} via EventSource (SSE) with automatic
 * reconnect on drop and polling fallback so family/elder UI never shows stale data silently.
 */
export function useIncidentStream(
  elderId: string,
  enabled = true
): UseIncidentStreamResult {
  const [data, setData] = useState<ElderIncidentsResponse | null>(null);
  const [status, setStatus] = useState<StreamStatus>("connecting");
  const [error, setError] = useState<string | null>(null);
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
    let es: EventSource | null = null;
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

    const connect = () => {
      if (cancelled) return;
      setStatus(retryCountRef.current > 0 ? "reconnecting" : "connecting");

      if (typeof EventSource === "undefined") {
        setStatus("polling");
        startPollingFallback();
        return;
      }

      es = new EventSource(`${API_BASE}/api/stream/${numericId}`);

      es.onopen = () => {
        if (cancelled) return;
        retryCountRef.current = 0;
        setStatus("live");
        setError(null);
        stopPolling();
        refresh();
      };

      const handleLiveUpdate = () => {
        if (cancelled) return;
        setStatus("live");
        setError(null);
        refresh();
      };

      // Listen to FastAPI named SSE events + default message event
      es.addEventListener("sos_update", handleLiveUpdate);
      es.addEventListener("incident_event", handleLiveUpdate);
      es.addEventListener("medicine_update", handleLiveUpdate);
      es.addEventListener("checkin_update", handleLiveUpdate);
      es.onmessage = handleLiveUpdate;

      es.onerror = () => {
        if (cancelled) return;
        es?.close();
        es = null;
        setStatus("reconnecting");
        startPollingFallback();

        const delayMs = Math.min(10_000, 2000 * Math.pow(2, retryCountRef.current));
        retryCountRef.current += 1;
        reconnectTimer = setTimeout(connect, delayMs);
      };
    };

    connect();

    return () => {
      cancelled = true;
      es?.close();
      if (reconnectTimer) clearTimeout(reconnectTimer);
      stopPolling();
    };
  }, [elderId, numericId, enabled, refresh]);

  return {
    data,
    status,
    isReconnecting: status === "reconnecting",
    error,
    refresh,
  };
}
