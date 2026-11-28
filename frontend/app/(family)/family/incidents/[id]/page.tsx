"use client";

import Link from "next/link";
import { use } from "react";
import { useMutation } from "@tanstack/react-query";
import { ArrowLeft, HandHeart, WifiOff } from "lucide-react";
import { Timeline } from "@/components/family/Timeline";
import { BigButton } from "@/components/ui/BigButton";
import { respondToIncident } from "@/lib/api";
import { useElderStore } from "@/lib/store";
import { useIncidentStream } from "@/lib/useIncidentStream";

export default function FamilyIncidentDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const elderId = useElderStore((s) => s.elderId);
  const { data, isReconnecting, refresh } = useIncidentStream(elderId);

  const incident = data?.incidents.find((item) => item.id === id);

  const ackMutation = useMutation({
    mutationFn: () => respondToIncident(id, "Family Member"),
    onSuccess: () => refresh(),
  });

  return (
    <main className="mx-auto flex min-h-screen max-w-2xl flex-col gap-6 p-6">
      <div className="flex items-center justify-between">
        <Link
          href="/family"
          className="flex min-h-[44px] items-center gap-2 text-base font-bold text-[var(--color-primary)]"
        >
          <ArrowLeft className="h-5 w-5" aria-hidden="true" />
          <span>Back to Dashboard</span>
        </Link>

        {isReconnecting && (
          <span className="inline-flex items-center gap-1 rounded-lg bg-[var(--color-warn-bg)] px-2.5 py-1 text-sm font-bold text-[var(--color-warn)]">
            <WifiOff className="h-4 w-4" aria-hidden="true" />
            <span>Reconnecting...</span>
          </span>
        )}
      </div>

      <h1 className="text-3xl font-extrabold">Incident {id}</h1>

      {incident ? (
        <>
          <Timeline incident={incident} />
          {incident.status === "active" && (
            <BigButton
              icon={<HandHeart className="h-8 w-8" />}
              label={ackMutation.isPending ? "Confirming..." : "I am on it"}
              variant="sos"
              disabled={ackMutation.isPending}
              onClick={() => ackMutation.mutate()}
            />
          )}
        </>
      ) : (
        <p className="text-lg text-[var(--color-text-muted)]">
          Loading incident timeline...
        </p>
      )}
    </main>
  );
}
