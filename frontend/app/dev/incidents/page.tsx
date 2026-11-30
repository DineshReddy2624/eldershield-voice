"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, RefreshCw, RotateCcw, Timer } from "lucide-react";
import { fetchElderIncidents, resetDemoState, triggerSos } from "@/lib/api";
import { useElderStore } from "@/lib/store";

export default function DevIncidentsPage() {
  const queryClient = useQueryClient();
  const demoMode = useElderStore((s) => s.demoMode);
  const setDemoMode = useElderStore((s) => s.setDemoMode);

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["dev-incidents", "elder-1"],
    queryFn: () => fetchElderIncidents("elder-1"),
    refetchInterval: 2000,
  });

  const sosMutation = useMutation({
    mutationFn: () => triggerSos("elder-1", demoMode),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["dev-incidents", "elder-1"] });
    },
  });

  const resetMutation = useMutation({
    mutationFn: () => resetDemoState(),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["dev-incidents", "elder-1"] });
    },
  });

  return (
    <main className="mx-auto flex min-h-screen max-w-2xl flex-col gap-6 p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-3xl font-bold">Dev: Mock Incidents Viewer</h1>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setDemoMode(!demoMode)}
            className={`flex min-h-[48px] items-center gap-2 rounded-xl border-2 px-4 py-2 font-semibold ${
              demoMode
                ? "border-[var(--color-primary)] bg-[var(--color-primary)] text-white"
                : "border-[var(--color-border)]"
            }`}
          >
            <Timer className="h-5 w-5" aria-hidden="true" />
            <span>{demoMode ? "Demo 2s: ON" : "Demo 2s: OFF"}</span>
          </button>
          <button
            type="button"
            disabled={resetMutation.isPending}
            onClick={() => resetMutation.mutate()}
            className="flex min-h-[48px] items-center gap-2 rounded-xl border-2 border-[var(--color-border)] px-4 py-2 font-semibold"
          >
            <RotateCcw className="h-5 w-5" aria-hidden="true" />
            <span>{resetMutation.isPending ? "Resetting..." : "Reset Demo"}</span>
          </button>
          <button
            type="button"
            onClick={() => refetch()}
            className="flex min-h-[48px] items-center gap-2 rounded-xl border-2 border-[var(--color-border)] px-4 py-2 font-semibold"
          >
            <RefreshCw className="h-5 w-5" aria-hidden="true" />
            <span>Refresh</span>
          </button>
        </div>
      </div>

      <button
        type="button"
        disabled={sosMutation.isPending}
        onClick={() => sosMutation.mutate()}
        className="flex min-h-[72px] items-center justify-center gap-3 rounded-2xl bg-[var(--color-sos)] px-6 py-4 text-2xl font-bold text-white"
      >
        <AlertCircle className="h-7 w-7" aria-hidden="true" />
        <span>{sosMutation.isPending ? "Sending Mock SOS..." : "Trigger Mock SOS (Escalates in 4s)"}</span>
      </button>

      {isLoading && <p className="text-xl">Loading mock data from MSW...</p>}
      {error && (
        <p className="rounded-xl bg-[var(--color-warn-bg)] p-4 text-xl font-semibold text-[var(--color-warn)]">
          Error: {(error as Error).message}
        </p>
      )}

      {data && (
        <section className="flex flex-col gap-4">
          <div className="rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] p-4">
            <h2 className="text-xl font-bold">Elder: {data.elder.name}</h2>
            <p className="text-[var(--color-text-muted)]">
              Language: {data.elder.language} | Incidents: {data.incidents.length}
            </p>
          </div>

          {data.incidents.map((incident) => (
            <article
              key={incident.id}
              className="rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] p-4"
            >
              <div className="mb-2 flex items-center justify-between">
                <span className="font-mono text-sm font-bold">{incident.id}</span>
                <span className="rounded-lg bg-[var(--color-surface-muted)] px-3 py-1 text-sm font-bold uppercase">
                  {incident.status}
                </span>
              </div>
              <ul className="flex flex-col gap-2">
                {incident.events.map((ev) => (
                  <li key={ev.id} className="border-l-4 border-[var(--color-primary)] pl-3">
                    <p className="font-semibold">{ev.message}</p>
                    <p className="text-xs text-[var(--color-text-muted)]">
                      {new Date(ev.timestamp).toLocaleTimeString()}
                    </p>
                  </li>
                ))}
              </ul>
            </article>
          ))}
        </section>
      )}
    </main>
  );
}
