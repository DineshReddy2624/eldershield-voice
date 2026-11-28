"use client";

import { use, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, HandHeart } from "lucide-react";
import { BigButton } from "@/components/ui/BigButton";
import { fetchAckDetails, respondToIncident } from "@/lib/api";

export default function AckTokenPage({
  params,
}: {
  params: Promise<{ token: string }>;
}) {
  const { token } = use(params);
  const queryClient = useQueryClient();
  const [confirmed, setConfirmed] = useState(false);

  const { data, isLoading, error } = useQuery({
    queryKey: ["ack", token],
    queryFn: () => fetchAckDetails(token),
  });

  const respondMutation = useMutation({
    mutationFn: () =>
      respondToIncident(
        data?.incident_id ?? "inc-101",
        data?.contact_name ?? "Family Member"
      ),
    onSuccess: () => {
      setConfirmed(true);
      queryClient.invalidateQueries({ queryKey: ["ack", token] });
    },
  });

  const isDone = confirmed || data?.status === "acknowledged";

  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col justify-center gap-6 p-6">
      <h1 className="text-3xl font-extrabold">ElderShield Alert</h1>

      {isLoading && <p className="text-xl">Loading alert details...</p>}
      {error && (
        <p className="rounded-xl bg-[var(--color-warn-bg)] p-4 text-xl font-bold text-[var(--color-warn)]">
          Could not load alert: {(error as Error).message}
        </p>
      )}

      {data && (
        <>
          <div className="rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] p-5">
            <p className="text-2xl font-bold">{data.elder_name} needs help</p>
            <p className="mt-1 text-lg text-[var(--color-text-muted)]">
              Contact: {data.contact_name}
            </p>
          </div>

          {isDone ? (
            <div className="flex min-h-[120px] items-center justify-center gap-4 rounded-2xl bg-[var(--color-safe)] p-6 text-2xl font-extrabold text-white">
              <CheckCircle2 className="h-10 w-10 shrink-0" aria-hidden="true" />
              <span>
                Confirmed: {data.acknowledged_by ?? data.contact_name} is on it
              </span>
            </div>
          ) : (
            <BigButton
              icon={<HandHeart className="h-10 w-10" />}
              label={
                respondMutation.isPending ? "Confirming..." : "I am on it"
              }
              variant="sos"
              className="min-h-[140px] text-3xl"
              disabled={respondMutation.isPending}
              onClick={() => respondMutation.mutate()}
            />
          )}
        </>
      )}
    </main>
  );
}
