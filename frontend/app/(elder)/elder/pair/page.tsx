"use client";

import { Suspense, useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import jsQR from "jsqr";
import { Camera, CheckCircle2, Clock, Link2, XCircle } from "lucide-react";
import { BigButton } from "@/components/ui/BigButton";
import { claimPairingSession, submitPairingRequest } from "@/lib/api";
import { useElderStore } from "@/lib/store";

function ElderPairInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const setElderDeviceSession = useElderStore((s) => s.setElderDeviceSession);

  const [code, setCode] = useState("");
  const [scanning, setScanning] = useState(false);
  const [cameraError, setCameraError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [waitingPairing, setWaitingPairing] = useState<{
    pairingId: number;
    claimToken: string;
    elderName: string;
  } | null>(null);
  const [decisionStatus, setDecisionStatus] = useState<string | null>(null);

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  // If opened from QR URL (?token=...), submit automatically
  useEffect(() => {
    const token = searchParams.get("token");
    if (token && !waitingPairing) {
      handleSubmitPairing({ pairing_token: token });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchParams]);

  // Camera QR scanning loop using jsQR
  useEffect(() => {
    if (!scanning) return;
    let cancelled = false;
    let stream: MediaStream | null = null;
    let rafId = 0;

    async function startCamera() {
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: "environment" },
        });
        if (cancelled) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          await videoRef.current.play();
        }
        const scanFrame = () => {
          if (cancelled) return;
          const video = videoRef.current;
          const canvas = canvasRef.current;
          if (video && canvas && video.readyState === video.HAVE_ENOUGH_DATA) {
            canvas.width = video.videoWidth;
            canvas.height = video.videoHeight;
            const ctx = canvas.getContext("2d");
            if (ctx) {
              ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
              const img = ctx.getImageData(0, 0, canvas.width, canvas.height);
              const qr = jsQR(img.data, img.width, img.height);
              if (qr?.data) {
                setScanning(false);
                try {
                  const parsed = new URL(qr.data);
                  const tok = parsed.searchParams.get("token");
                  if (tok) {
                    handleSubmitPairing({ pairing_token: tok });
                    return;
                  }
                } catch {
                  // Raw token or code fallback
                  handleSubmitPairing({ pairing_code: qr.data.trim() });
                  return;
                }
              }
            }
          }
          rafId = requestAnimationFrame(scanFrame);
        };
        rafId = requestAnimationFrame(scanFrame);
      } catch {
        setScanning(false);
        setCameraError("Camera permission denied or unavailable. Please enter the 6-digit code below.");
      }
    }

    startCamera();
    return () => {
      cancelled = true;
      if (rafId) cancelAnimationFrame(rafId);
      stream?.getTracks().forEach((t) => t.stop());
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [scanning]);

  // Poll for Adult approval once submitted
  useEffect(() => {
    if (!waitingPairing) return;
    let active = true;
    const interval = setInterval(async () => {
      try {
        const res = await claimPairingSession(
          waitingPairing.pairingId,
          waitingPairing.claimToken
        );
        if (!active) return;
        if (res.status === "APPROVED" && res.session) {
          clearInterval(interval);
          setElderDeviceSession(
            res.session.access_token,
            res.session.refresh_token,
            String(res.session.elder.id),
            res.session.elder.display_name,
            res.session.elder.language
          );
          setDecisionStatus("APPROVED");
          setTimeout(() => router.push("/elder"), 900);
        } else if (res.status === "REJECTED" || res.status === "EXPIRED") {
          clearInterval(interval);
          setDecisionStatus(res.status);
        }
      } catch {
        // Keep polling while waiting
      }
    }, 2000);
    return () => {
      active = false;
      clearInterval(interval);
    };
  }, [waitingPairing, router, setElderDeviceSession]);

  async function handleSubmitPairing(payload: { pairing_token?: string; pairing_code?: string }) {
    setLoading(true);
    setError(null);
    setDecisionStatus(null);
    try {
      const res = await submitPairingRequest({
        ...payload,
        device_name: typeof navigator !== "undefined" ? navigator.userAgent.slice(0, 60) : "Elder Phone",
      });
      setWaitingPairing({
        pairingId: res.pairing_id,
        claimToken: res.claim_token,
        elderName: res.elder_name,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invalid pairing code or QR.");
    } finally {
      setLoading(false);
    }
  }

  async function handleManualSubmit(e: React.FormEvent) {
    e.preventDefault();
    const cleaned = code.trim();
    if (cleaned.length < 4) {
      setError("Please enter the 6-digit code shown on your family's screen.");
      return;
    }
    await handleSubmitPairing({ pairing_code: cleaned });
  }

  if (waitingPairing) {
    return (
      <main className="mx-auto flex min-h-screen max-w-xl flex-col items-center justify-center gap-6 p-6 text-center">
        {decisionStatus === "APPROVED" ? (
          <>
            <CheckCircle2 className="h-16 w-16 text-[var(--color-safe)]" />
            <h1 className="text-3xl font-extrabold">Connected!</h1>
            <p className="text-xl text-[var(--color-text-muted)]">
              Opening {waitingPairing.elderName}&apos;s Elder Dashboard...
            </p>
          </>
        ) : decisionStatus === "REJECTED" || decisionStatus === "EXPIRED" ? (
          <>
            <XCircle className="h-16 w-16 text-[var(--color-danger)]" />
            <h1 className="text-3xl font-extrabold">
              {decisionStatus === "REJECTED" ? "Request Not Approved" : "Code Expired"}
            </h1>
            <p className="text-xl text-[var(--color-text-muted)]">
              Please ask your family member for a new pairing code.
            </p>
            <BigButton
              icon={<Link2 className="h-8 w-8" />}
              label="Try Again"
              variant="primary"
              onClick={() => {
                setWaitingPairing(null);
                setDecisionStatus(null);
              }}
            />
          </>
        ) : (
          <>
            <Clock className="h-16 w-16 animate-pulse text-[var(--color-primary)]" />
            <h1 className="text-3xl font-extrabold">Waiting for Family Approval</h1>
            <p className="text-xl text-[var(--color-text-muted)]">
              Ask your family member to tap <strong>Approve</strong> on their Adult Dashboard to connect to{" "}
              <strong>{waitingPairing.elderName}</strong>.
            </p>
          </>
        )}
      </main>
    );
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col justify-center gap-6 p-6">
      <h1 className="text-[var(--font-elder-title)] font-extrabold">
        Connect Elder Phone
      </h1>
      <p className="text-[var(--font-elder-body)] text-[var(--color-text-muted)]">
        Scan the QR code or enter the 6-digit verification code from your family&apos;s Adult Dashboard.
      </p>

      <div className="flex flex-col gap-3">
        <BigButton
          type="button"
          icon={<Camera className="h-8 w-8" />}
          label={scanning ? "Stop Camera" : "Scan QR Code"}
          variant="neutral"
          onClick={() => {
            setCameraError(null);
            setScanning((s) => !s);
          }}
        />
        {scanning && (
          <div className="overflow-hidden rounded-2xl border-2 border-[var(--color-primary)] bg-black">
            <video ref={videoRef} className="w-full" playsInline muted />
            <canvas ref={canvasRef} className="hidden" />
          </div>
        )}
        {cameraError && (
          <p className="rounded-xl bg-[var(--color-warn-bg)] p-3 text-base font-bold text-[var(--color-warn)]">
            {cameraError}
          </p>
        )}
      </div>

      <form onSubmit={handleManualSubmit} className="flex flex-col gap-5">
        <label className="flex flex-col gap-2">
          <span className="text-2xl font-bold">6-Digit Verification Code</span>
          <input
            type="text"
            inputMode="numeric"
            autoComplete="one-time-code"
            value={code}
            onChange={(e) => setCode(e.target.value)}
            placeholder="482910"
            className="min-h-[76px] w-full rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] px-5 text-center font-mono text-4xl font-extrabold tracking-widest"
          />
        </label>

        {error && (
          <p className="rounded-xl bg-[var(--color-warn-bg)] p-4 text-xl font-bold text-[var(--color-warn)]">
            {error}
          </p>
        )}

        <BigButton
          type="submit"
          icon={<Link2 className="h-9 w-9" />}
          label={loading ? "Sending Request..." : "Request Connection"}
          variant="primary"
          disabled={loading}
        />
      </form>
    </main>
  );
}

export default function ElderPairPage() {
  return (
    <Suspense fallback={<div className="p-6 text-center text-xl">Loading...</div>}>
      <ElderPairInner />
    </Suspense>
  );
}
