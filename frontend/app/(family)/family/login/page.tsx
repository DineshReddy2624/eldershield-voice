"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ArrowLeft, KeyRound, LogIn, UserPlus } from "lucide-react";
import { BigButton } from "@/components/ui/BigButton";
import { loginUser, registerUser, resendOtp, verifyOtp } from "@/lib/api";
import type { LanguageCode } from "@/lib/api-types";
import { useAuthStore } from "@/lib/store";

type Mode = "login" | "register" | "otp";

export default function FamilyLoginPage() {
  const router = useRouter();
  const setAuth = useAuthStore((s) => s.setAuth);

  const [mode, setMode] = useState<Mode>("login");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [preferredLanguage, setPreferredLanguage] = useState<LanguageCode>("te");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [otp, setOtp] = useState("");
  const [demoOtpHint, setDemoOtpHint] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function routeAfterAuth(profileCompleted: boolean) {
    router.push(profileCompleted ? "/family" : "/family/profile");
  }

  async function handleLogin(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const res = await loginUser(email, password);
      setAuth(res.access_token, res.user);
      routeAfterAuth(res.user.profile_completed);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function handleRegister(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (password !== confirmPassword) {
      setError("Password and confirm password must match.");
      return;
    }
    setBusy(true);
    try {
      const res = await registerUser({
        full_name: fullName,
        email,
        password,
        confirm_password: confirmPassword,
        preferred_language: preferredLanguage,
        phone_number: phone || undefined,
      });
      setDemoOtpHint(res.demo_otp ?? null);
      if (res.demo_otp) setOtp(res.demo_otp);
      setMode("otp");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function handleVerifyOtp(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const res = await verifyOtp(email, otp.trim());
      setAuth(res.access_token, res.user);
      routeAfterAuth(res.user.profile_completed);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function handleResend() {
    setError(null);
    try {
      const res = await resendOtp(email);
      setDemoOtpHint(res.demo_otp ?? null);
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col justify-center gap-6 p-6">
      <div className="flex items-center justify-between">
        <h1 className="text-3xl font-extrabold">Family Account</h1>
        <Link
          href="/"
          className="flex min-h-[44px] items-center gap-2 text-base font-bold text-[var(--color-primary)]"
        >
          <ArrowLeft className="h-5 w-5" aria-hidden="true" />
          <span>Home</span>
        </Link>
      </div>

      {mode !== "otp" && (
        <div className="grid grid-cols-2 gap-3">
          <button
            type="button"
            onClick={() => {
              setMode("login");
              setError(null);
            }}
            className={`min-h-[52px] rounded-xl border-2 text-lg font-bold ${
              mode === "login"
                ? "border-[var(--color-primary)] bg-[var(--color-primary)] text-white"
                : "border-[var(--color-border)] bg-[var(--color-surface)]"
            }`}
          >
            Login
          </button>
          <button
            type="button"
            onClick={() => {
              setMode("register");
              setError(null);
            }}
            className={`min-h-[52px] rounded-xl border-2 text-lg font-bold ${
              mode === "register"
                ? "border-[var(--color-primary)] bg-[var(--color-primary)] text-white"
                : "border-[var(--color-border)] bg-[var(--color-surface)]"
            }`}
          >
            Register
          </button>
        </div>
      )}

      {error && (
        <p className="rounded-xl bg-[var(--color-warn-bg)] p-4 text-base font-bold text-[var(--color-warn)]">
          {error}
        </p>
      )}

      {mode === "login" && (
        <form
          onSubmit={handleLogin}
          className="flex flex-col gap-4 rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] p-5"
        >
          <label className="flex flex-col gap-1.5">
            <span className="text-base font-bold">Email</span>
            <input
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="ananya@example.com"
              className="min-h-[52px] rounded-xl border-2 border-[var(--color-border)] px-4 text-lg"
            />
          </label>

          <label className="flex flex-col gap-1.5">
            <span className="text-base font-bold">Password</span>
            <input
              type="password"
              required
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="min-h-[52px] rounded-xl border-2 border-[var(--color-border)] px-4 text-lg"
            />
          </label>

          <BigButton
            type="submit"
            icon={<LogIn className="h-7 w-7" />}
            label={busy ? "Signing in..." : "Login to Dashboard"}
            disabled={busy}
          />
        </form>
      )}

      {mode === "register" && (
        <form
          onSubmit={handleRegister}
          className="flex flex-col gap-4 rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] p-5"
        >
          <label className="flex flex-col gap-1.5">
            <span className="text-base font-bold">Full Name</span>
            <input
              type="text"
              required
              minLength={2}
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="Ananya Reddy"
              className="min-h-[52px] rounded-xl border-2 border-[var(--color-border)] px-4 text-lg"
            />
          </label>

          <label className="flex flex-col gap-1.5">
            <span className="text-base font-bold">Email</span>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="ananya@example.com"
              className="min-h-[52px] rounded-xl border-2 border-[var(--color-border)] px-4 text-lg"
            />
          </label>

          <label className="flex flex-col gap-1.5">
            <span className="text-base font-bold">Phone Number (optional)</span>
            <input
              type="tel"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              placeholder="+919876543210"
              className="min-h-[52px] rounded-xl border-2 border-[var(--color-border)] px-4 text-lg"
            />
          </label>

          <label className="flex flex-col gap-1.5">
            <span className="text-base font-bold">Preferred Language</span>
            <select
              value={preferredLanguage}
              onChange={(e) => setPreferredLanguage(e.target.value as LanguageCode)}
              className="min-h-[52px] rounded-xl border-2 border-[var(--color-border)] bg-white px-4 text-lg"
            >
              <option value="te">Telugu (తెలుగు)</option>
              <option value="hi">Hindi (हिन्दी)</option>
              <option value="ta">Tamil (தமிழ்)</option>
              <option value="en">English</option>
            </select>
          </label>

          <label className="flex flex-col gap-1.5">
            <span className="text-base font-bold">Password (min 8 chars)</span>
            <input
              type="password"
              required
              minLength={8}
              autoComplete="new-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="min-h-[52px] rounded-xl border-2 border-[var(--color-border)] px-4 text-lg"
            />
          </label>

          <label className="flex flex-col gap-1.5">
            <span className="text-base font-bold">Confirm Password</span>
            <input
              type="password"
              required
              minLength={8}
              autoComplete="new-password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              className="min-h-[52px] rounded-xl border-2 border-[var(--color-border)] px-4 text-lg"
            />
          </label>

          <BigButton
            type="submit"
            icon={<UserPlus className="h-7 w-7" />}
            label={busy ? "Registering..." : "Create Account"}
            disabled={busy}
          />
        </form>
      )}

      {mode === "otp" && (
        <form
          onSubmit={handleVerifyOtp}
          className="flex flex-col gap-4 rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] p-5"
        >
          <h2 className="text-2xl font-extrabold">Verify Email OTP</h2>
          <p className="text-base text-[var(--color-text-muted)]">
            Enter the 6-digit code sent to <strong>{email}</strong>.
          </p>

          {demoOtpHint && (
            <p className="rounded-xl bg-[var(--color-surface-muted)] p-3 font-mono text-base font-bold">
              Demo OTP: {demoOtpHint}
            </p>
          )}

          <input
            type="text"
            inputMode="numeric"
            required
            pattern="\d{6}"
            value={otp}
            onChange={(e) => setOtp(e.target.value)}
            placeholder="123456"
            className="min-h-[60px] rounded-xl border-2 border-[var(--color-border)] px-4 text-center font-mono text-3xl font-bold tracking-widest"
          />

          <BigButton
            type="submit"
            icon={<KeyRound className="h-7 w-7" />}
            label={busy ? "Verifying..." : "Verify & Continue"}
            disabled={busy}
          />

          <button
            type="button"
            onClick={handleResend}
            className="min-h-[44px] text-base font-bold text-[var(--color-primary)] underline"
          >
            Resend OTP
          </button>
        </form>
      )}
    </main>
  );
}
