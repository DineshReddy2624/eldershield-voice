"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { ArrowLeft, KeyRound, MailCheck, UserPlus } from "lucide-react";
import { loginAdult, registerAdult, resendOtp, verifyOtp } from "@/lib/api";
import { useElderStore } from "@/lib/store";

export default function AdultAuthPage() {
  const router = useRouter();
  const language = useElderStore((s) => s.language);
  const setAdultSession = useElderStore((s) => s.setAdultSession);

  const [mode, setMode] = useState<"login" | "register" | "otp">("login");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [otp, setOtp] = useState("");
  const [demoOtpNotice, setDemoOtpNotice] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleLogin(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const res = await loginAdult({ email, password });
      setAdultSession(res.access_token, res.user);
      router.push(res.user.profile_completed ? "/family" : "/family/profile");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed.");
    } finally {
      setLoading(false);
    }
  }

  async function handleRegister(e: React.FormEvent) {
    e.preventDefault();
    if (password.length < 8) {
      setError("Password must be at least 8 characters.");
      return;
    }
    if (password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const res = await registerAdult({
        full_name: fullName,
        email,
        password,
        confirm_password: confirmPassword,
        preferred_language: language,
      });
      setDemoOtpNotice(
        res.delivery_mode === "demo" && res.demo_otp
          ? `Demo Mode (SMTP not configured): Development OTP is ${res.demo_otp}`
          : null
      );
      setInfo(res.message);
      setMode("otp");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Registration failed.");
    } finally {
      setLoading(false);
    }
  }

  async function handleVerifyOtp(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const res = await verifyOtp({ email, otp });
      setAdultSession(res.access_token, res.user);
      router.push("/family/profile");
    } catch (err) {
      setError(err instanceof Error ? err.message : "OTP verification failed.");
    } finally {
      setLoading(false);
    }
  }

  async function handleResend() {
    setError(null);
    try {
      const res = await resendOtp(email);
      setInfo(res.message);
      if (res.demo_otp) {
        setDemoOtpNotice(`Demo Mode (SMTP not configured): Development OTP is ${res.demo_otp}`);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not resend OTP.");
    }
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center gap-6 p-6">
      <div className="flex items-center justify-between">
        <h1 className="text-3xl font-extrabold">Adult Portal</h1>
        <Link href="/" className="flex items-center gap-1 text-sm font-bold text-[var(--color-primary)]">
          <ArrowLeft className="h-4 w-4" />
          <span>Home</span>
        </Link>
      </div>

      {mode !== "otp" && (
        <div className="grid grid-cols-2 gap-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-surface)] p-1">
          <button
            type="button"
            onClick={() => {
              setMode("login");
              setError(null);
            }}
            className={`rounded-lg py-2.5 text-sm font-bold ${
              mode === "login" ? "bg-[var(--color-primary)] text-white" : ""
            }`}
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => {
              setMode("register");
              setError(null);
            }}
            className={`rounded-lg py-2.5 text-sm font-bold ${
              mode === "register" ? "bg-[var(--color-primary)] text-white" : ""
            }`}
          >
            Register
          </button>
        </div>
      )}

      {mode === "login" && (
        <form onSubmit={handleLogin} className="flex flex-col gap-4 rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-6">
          <label className="flex flex-col gap-1">
            <span className="text-sm font-bold">Email</span>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="rounded-xl border border-[var(--color-border)] px-3 py-2.5"
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-sm font-bold">Password</span>
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="rounded-xl border border-[var(--color-border)] px-3 py-2.5"
            />
          </label>
          {error && <p className="rounded-lg bg-[var(--color-warn-bg)] p-3 text-sm font-bold text-[var(--color-warn)]">{error}</p>}
          <button
            type="submit"
            disabled={loading}
            className="flex items-center justify-center gap-2 rounded-xl bg-[var(--color-primary)] px-4 py-3 font-bold text-white"
          >
            <KeyRound className="h-4 w-4" />
            <span>{loading ? "Signing in..." : "Sign In"}</span>
          </button>
        </form>
      )}

      {mode === "register" && (
        <form onSubmit={handleRegister} className="flex flex-col gap-4 rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-6">
          <label className="flex flex-col gap-1">
            <span className="text-sm font-bold">Full Name</span>
            <input
              type="text"
              required
              minLength={2}
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="rounded-xl border border-[var(--color-border)] px-3 py-2.5"
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-sm font-bold">Email</span>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="rounded-xl border border-[var(--color-border)] px-3 py-2.5"
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-sm font-bold">Password (min 8 chars)</span>
            <input
              type="password"
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="rounded-xl border border-[var(--color-border)] px-3 py-2.5"
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-sm font-bold">Confirm Password</span>
            <input
              type="password"
              required
              minLength={8}
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              className="rounded-xl border border-[var(--color-border)] px-3 py-2.5"
            />
          </label>
          {error && <p className="rounded-lg bg-[var(--color-warn-bg)] p-3 text-sm font-bold text-[var(--color-warn)]">{error}</p>}
          <button
            type="submit"
            disabled={loading}
            className="flex items-center justify-center gap-2 rounded-xl bg-[var(--color-primary)] px-4 py-3 font-bold text-white"
          >
            <UserPlus className="h-4 w-4" />
            <span>{loading ? "Sending OTP..." : "Register & Send Email OTP"}</span>
          </button>
        </form>
      )}

      {mode === "otp" && (
        <form onSubmit={handleVerifyOtp} className="flex flex-col gap-4 rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-6">
          <div className="flex items-center gap-2 text-lg font-bold">
            <MailCheck className="h-5 w-5 text-[var(--color-primary)]" />
            <span>Verify Email OTP</span>
          </div>
          {info && <p className="text-sm text-[var(--color-text-muted)]">{info}</p>}
          {demoOtpNotice && (
            <p className="rounded-lg bg-[var(--color-safe-bg)] p-3 text-sm font-bold text-[var(--color-safe)]">
              {demoOtpNotice}
            </p>
          )}
          <label className="flex flex-col gap-1">
            <span className="text-sm font-bold">6-Digit Code</span>
            <input
              type="text"
              inputMode="numeric"
              required
              maxLength={6}
              value={otp}
              onChange={(e) => setOtp(e.target.value)}
              placeholder="123456"
              className="rounded-xl border border-[var(--color-border)] px-3 py-3 text-center font-mono text-2xl font-bold tracking-widest"
            />
          </label>
          {error && <p className="rounded-lg bg-[var(--color-warn-bg)] p-3 text-sm font-bold text-[var(--color-warn)]">{error}</p>}
          <button
            type="submit"
            disabled={loading}
            className="rounded-xl bg-[var(--color-primary)] px-4 py-3 font-bold text-white"
          >
            {loading ? "Verifying..." : "Verify & Continue"}
          </button>
          <button
            type="button"
            onClick={handleResend}
            className="text-sm font-bold text-[var(--color-primary)] underline"
          >
            Resend OTP
          </button>
        </form>
      )}
    </main>
  );
}
