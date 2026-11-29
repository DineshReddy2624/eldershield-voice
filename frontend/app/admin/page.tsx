"use client";

import { useEffect, useState } from "react";
import {
  Activity,
  Monitor,
  ShieldAlert,
  ShieldCheck,
  Users,
  Smartphone,
  LogOut,
  FileText,
} from "lucide-react";

const API_BASE = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

interface AdminDashboard {
  total_users: number;
  total_adults: number;
  total_elders: number;
  total_active_devices: number;
  active_incidents: number;
  pending_pairings: number;
  database_mode: string;
  database_connected: boolean;
  app_env: string;
  smtp_configured: boolean;
}

interface AdminUser {
  id: number;
  full_name: string;
  email: string;
  role: string;
  is_email_verified: boolean;
  is_active: boolean;
}

interface AdminElder {
  id: number;
  display_name: string;
  language: string;
  timezone: string;
}

interface AdminDevice {
  id: number;
  elder_id: number;
  elder_name: string;
  device_name: string;
  is_active: boolean;
  paired_at: string;
}

interface AdminIncident {
  id: number;
  elder_id: number;
  elder_name: string;
  status: string;
  source: string;
  acknowledged_by: string | null;
  created_at: string;
}

interface AuditLog {
  id: number;
  actor_type: string;
  actor_id: string | null;
  action: string;
  target_type: string | null;
  target_id: string | null;
  created_at: string;
}

export default function AdminPortalPage() {
  const [isDesktop, setIsDesktop] = useState<boolean | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const [dashboard, setDashboard] = useState<AdminDashboard | null>(null);
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [elders, setElders] = useState<AdminElder[]>([]);
  const [devices, setDevices] = useState<AdminDevice[]>([]);
  const [incidents, setIncidents] = useState<AdminIncident[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLog[]>([]);
  const [activeTab, setActiveTab] = useState<
    "overview" | "users" | "elders" | "devices" | "incidents" | "audit"
  >("overview");

  useEffect(() => {
    const checkViewport = () => {
      const wide = window.innerWidth >= 1024;
      const coarse = window.matchMedia?.("(pointer: coarse)")?.matches ?? false;
      setIsDesktop(wide && !coarse);
    };
    checkViewport();
    window.addEventListener("resize", checkViewport);
    return () => window.removeEventListener("resize", checkViewport);
  }, []);

  async function adminFetch<T>(path: string, authToken: string, init?: RequestInit): Promise<T> {
    const res = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${authToken}`,
        ...(init?.headers ?? {}),
      },
    });
    if (!res.ok) {
      const body = await res.json().catch(() => ({}));
      throw new Error(body.detail || `Request failed (${res.status})`);
    }
    return (await res.json()) as T;
  }

  async function loadAdminData(authToken: string) {
    const [d, u, e, dev, inc, logs] = await Promise.all([
      adminFetch<AdminDashboard>("/api/admin/dashboard", authToken),
      adminFetch<AdminUser[]>("/api/admin/users", authToken),
      adminFetch<AdminElder[]>("/api/admin/elders", authToken),
      adminFetch<AdminDevice[]>("/api/admin/devices", authToken),
      adminFetch<AdminIncident[]>("/api/admin/incidents", authToken),
      adminFetch<AuditLog[]>("/api/admin/audit-logs", authToken),
    ]);
    setDashboard(d);
    setUsers(u);
    setElders(e);
    setDevices(dev);
    setIncidents(inc);
    setAuditLogs(logs);
  }

  async function handleLogin(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/api/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "Invalid credentials.");
      }
      if (data.user?.role !== "admin") {
        throw new Error("Administrator privileges required.");
      }
      setToken(data.access_token);
      await loadAdminData(data.access_token);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed.");
    } finally {
      setLoading(false);
    }
  }

  async function handleRevokeDevice(deviceId: number) {
    if (!token) return;
    await adminFetch(`/api/admin/devices/${deviceId}`, token, { method: "DELETE" });
    await loadAdminData(token);
  }

  async function handleToggleUser(user: AdminUser) {
    if (!token) return;
    await adminFetch(`/api/admin/users/${user.id}`, token, {
      method: "PATCH",
      body: JSON.stringify({ is_active: !user.is_active }),
    });
    await loadAdminData(token);
  }

  if (isDesktop === null) {
    return null;
  }

  if (!isDesktop) {
    return (
      <main className="mx-auto flex min-h-screen max-w-md flex-col items-center justify-center gap-4 p-6 text-center">
        <Monitor className="h-14 w-14 text-[var(--color-primary)]" aria-hidden="true" />
        <h1 className="text-2xl font-extrabold">Desktop / PC Only</h1>
        <p className="text-base text-[var(--color-text-muted)]">
          The ElderShield Voice Admin Portal is available only on a desktop or laptop PC screen.
        </p>
      </main>
    );
  }

  if (!token) {
    return (
      <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center gap-6 p-8">
        <div className="flex items-center gap-3">
          <ShieldCheck className="h-8 w-8 text-[var(--color-primary)]" />
          <h1 className="text-3xl font-extrabold">Admin Portal</h1>
        </div>
        <p className="text-sm text-[var(--color-text-muted)]">
          Sign in with a provisioned Administrator account. Public admin registration is disabled.
        </p>
        <form onSubmit={handleLogin} className="flex flex-col gap-4 rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-6">
          <label className="flex flex-col gap-1">
            <span className="text-sm font-bold">Admin Email</span>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="rounded-xl border border-[var(--color-border)] px-3 py-2"
              placeholder="admin@eldershield.local"
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-sm font-bold">Password</span>
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="rounded-xl border border-[var(--color-border)] px-3 py-2"
            />
          </label>
          {error && (
            <p className="rounded-lg bg-[var(--color-warn-bg)] p-3 text-sm font-semibold text-[var(--color-warn)]">
              {error}
            </p>
          )}
          <button
            type="submit"
            disabled={loading}
            className="rounded-xl bg-[var(--color-primary)] px-4 py-3 font-bold text-white"
          >
            {loading ? "Signing in..." : "Sign In to Admin"}
          </button>
        </form>
      </main>
    );
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-6xl flex-col gap-6 p-8">
      <header className="flex items-center justify-between border-b border-[var(--color-border)] pb-4">
        <div className="flex items-center gap-3">
          <ShieldCheck className="h-7 w-7 text-[var(--color-primary)]" />
          <h1 className="text-2xl font-extrabold">ElderShield Voice — Admin Portal</h1>
        </div>
        <button
          type="button"
          onClick={() => {
            setToken(null);
            setDashboard(null);
          }}
          className="flex items-center gap-2 rounded-xl border border-[var(--color-border)] px-4 py-2 text-sm font-bold"
        >
          <LogOut className="h-4 w-4" />
          <span>Sign Out</span>
        </button>
      </header>

      <nav className="flex gap-2">
        {(
          [
            ["overview", "Overview", Activity],
            ["users", "Adults & Users", Users],
            ["elders", "Elders", ShieldCheck],
            ["devices", "Paired Devices", Smartphone],
            ["incidents", "SOS Incidents", ShieldAlert],
            ["audit", "Audit Logs", FileText],
          ] as const
        ).map(([key, label, Icon]) => (
          <button
            key={key}
            type="button"
            onClick={() => setActiveTab(key)}
            className={`flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-bold ${
              activeTab === key
                ? "bg-[var(--color-primary)] text-white"
                : "border border-[var(--color-border)] bg-[var(--color-surface)]"
            }`}
          >
            <Icon className="h-4 w-4" />
            <span>{label}</span>
          </button>
        ))}
      </nav>

      {activeTab === "overview" && dashboard && (
        <section className="grid grid-cols-3 gap-4">
          <div className="rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-5">
            <p className="text-sm text-[var(--color-text-muted)]">Adults / Users</p>
            <p className="text-3xl font-extrabold">{dashboard.total_adults} / {dashboard.total_users}</p>
          </div>
          <div className="rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-5">
            <p className="text-sm text-[var(--color-text-muted)]">Elder Profiles</p>
            <p className="text-3xl font-extrabold">{dashboard.total_elders}</p>
          </div>
          <div className="rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-5">
            <p className="text-sm text-[var(--color-text-muted)]">Active Devices</p>
            <p className="text-3xl font-extrabold">{dashboard.total_active_devices}</p>
          </div>
          <div className="rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-5">
            <p className="text-sm text-[var(--color-text-muted)]">Active SOS Incidents</p>
            <p className="text-3xl font-extrabold">{dashboard.active_incidents}</p>
          </div>
          <div className="rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-5">
            <p className="text-sm text-[var(--color-text-muted)]">Pending Pairings</p>
            <p className="text-3xl font-extrabold">{dashboard.pending_pairings}</p>
          </div>
          <div className="rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-5">
            <p className="text-sm text-[var(--color-text-muted)]">Database &amp; Environment</p>
            <p className="text-lg font-bold">
              {dashboard.database_mode} ({dashboard.database_connected ? "connected" : "error"}) · {dashboard.app_env}
            </p>
            <p className="text-xs text-[var(--color-text-muted)]">
              SMTP: {dashboard.smtp_configured ? "configured" : "demo mode"}
            </p>
          </div>
        </section>
      )}

      {activeTab === "users" && (
        <section className="overflow-x-auto rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-4">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-[var(--color-border)]">
                <th className="p-2">ID</th>
                <th className="p-2">Name</th>
                <th className="p-2">Email</th>
                <th className="p-2">Role</th>
                <th className="p-2">Verified</th>
                <th className="p-2">Status</th>
                <th className="p-2">Action</th>
              </tr>
            </thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.id} className="border-b border-[var(--color-border)]">
                  <td className="p-2">{u.id}</td>
                  <td className="p-2 font-semibold">{u.full_name}</td>
                  <td className="p-2">{u.email}</td>
                  <td className="p-2">{u.role}</td>
                  <td className="p-2">{u.is_email_verified ? "Yes" : "No"}</td>
                  <td className="p-2">{u.is_active ? "Active" : "Suspended"}</td>
                  <td className="p-2">
                    <button
                      type="button"
                      onClick={() => handleToggleUser(u)}
                      className="rounded-lg border border-[var(--color-border)] px-3 py-1 text-xs font-bold"
                    >
                      {u.is_active ? "Suspend" : "Activate"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      {activeTab === "elders" && (
        <section className="overflow-x-auto rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-4">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-[var(--color-border)]">
                <th className="p-2">ID</th>
                <th className="p-2">Name</th>
                <th className="p-2">Language</th>
                <th className="p-2">Timezone</th>
              </tr>
            </thead>
            <tbody>
              {elders.map((e) => (
                <tr key={e.id} className="border-b border-[var(--color-border)]">
                  <td className="p-2">{e.id}</td>
                  <td className="p-2 font-semibold">{e.display_name}</td>
                  <td className="p-2">{e.language}</td>
                  <td className="p-2">{e.timezone}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      {activeTab === "devices" && (
        <section className="overflow-x-auto rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-4">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-[var(--color-border)]">
                <th className="p-2">ID</th>
                <th className="p-2">Elder</th>
                <th className="p-2">Device</th>
                <th className="p-2">Status</th>
                <th className="p-2">Action</th>
              </tr>
            </thead>
            <tbody>
              {devices.map((d) => (
                <tr key={d.id} className="border-b border-[var(--color-border)]">
                  <td className="p-2">{d.id}</td>
                  <td className="p-2">{d.elder_name}</td>
                  <td className="p-2 font-semibold">{d.device_name}</td>
                  <td className="p-2">{d.is_active ? "Active" : "Revoked"}</td>
                  <td className="p-2">
                    {d.is_active && (
                      <button
                        type="button"
                        onClick={() => handleRevokeDevice(d.id)}
                        className="rounded-lg bg-[var(--color-warn-bg)] px-3 py-1 text-xs font-bold text-[var(--color-warn)]"
                      >
                        Revoke
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      {activeTab === "incidents" && (
        <section className="overflow-x-auto rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-4">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-[var(--color-border)]">
                <th className="p-2">ID</th>
                <th className="p-2">Elder</th>
                <th className="p-2">Status</th>
                <th className="p-2">Source</th>
                <th className="p-2">Acknowledged By</th>
                <th className="p-2">Created</th>
              </tr>
            </thead>
            <tbody>
              {incidents.map((inc) => (
                <tr key={inc.id} className="border-b border-[var(--color-border)]">
                  <td className="p-2">{inc.id}</td>
                  <td className="p-2 font-semibold">{inc.elder_name}</td>
                  <td className="p-2">{inc.status}</td>
                  <td className="p-2">{inc.source}</td>
                  <td className="p-2">{inc.acknowledged_by ?? "—"}</td>
                  <td className="p-2">{inc.created_at}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      {activeTab === "audit" && (
        <section className="overflow-x-auto rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-4">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-[var(--color-border)]">
                <th className="p-2">Time</th>
                <th className="p-2">Actor</th>
                <th className="p-2">Action</th>
                <th className="p-2">Target</th>
              </tr>
            </thead>
            <tbody>
              {auditLogs.map((log) => (
                <tr key={log.id} className="border-b border-[var(--color-border)]">
                  <td className="p-2">{log.created_at}</td>
                  <td className="p-2">{log.actor_type} {log.actor_id ? `#${log.actor_id}` : ""}</td>
                  <td className="p-2 font-semibold">{log.action}</td>
                  <td className="p-2">{log.target_type ?? "—"} {log.target_id ? `#${log.target_id}` : ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </main>
  );
}
