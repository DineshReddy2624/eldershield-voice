import type {
  AckDetails,
  Contact,
  Elder,
  Incident,
  IncidentStatus,
  LanguageCode,
  Schedule,
  VoiceIntent,
  VoiceInterpretResponse,
} from "./api-types";
import { getMessages } from "./i18n";
import { useAuthStore, useElderStore, type AuthUser } from "./store";

export const USE_MOCKS = process.env.NEXT_PUBLIC_USE_MOCKS === "true";

// Same-origin /api/* is proxied to NEXT_PUBLIC_API_URL via next.config.ts rewrites (avoids CORS)
export const API_BASE = "";

function toNumericId(id: string | number): number {
  const parsed = Number(String(id).replace(/\D+/g, ""));
  return Number.isFinite(parsed) && parsed > 0 ? parsed : 1;
}

function mapIncidentStatus(raw: string): IncidentStatus {
  switch (raw.toUpperCase()) {
    case "PENDING_CANCEL":
      return "countdown";
    case "ESCALATING":
      return "active";
    case "ACKNOWLEDGED":
      return "acknowledged";
    case "CANCELLED":
      return "cancelled";
    case "FAILED_ALL_CONTACTS":
    case "FAILED":
      return "failed";
    default:
      return (raw.toLowerCase() as IncidentStatus) || "active";
  }
}

function mapBackendIncident(raw: Record<string, unknown>): Incident {
  const rawEvents = Array.isArray(raw.events) ? raw.events : [];
  return {
    id: String(raw.id ?? ""),
    elder_id: String(raw.elder_id ?? "1"),
    status: mapIncidentStatus(String(raw.status ?? "active")),
    created_at: String(raw.created_at ?? new Date().toISOString()),
    acknowledged_by: raw.acknowledged_by ? String(raw.acknowledged_by) : undefined,
    events: rawEvents.map((ev: Record<string, unknown>, idx) => {
      const evType = String(ev.event ?? ev.type ?? "contact_alerted");
      const mappedType: Incident["events"][number]["type"] =
        evType.includes("RAISED") || evType.includes("TRIGGERED") || evType === "sos_raised"
          ? "sos_raised"
          : evType.includes("NO_RESPONSE") || evType === "no_response"
            ? "no_response"
            : evType.includes("ACK") || evType === "acknowledged"
              ? "acknowledged"
              : evType.includes("CANCEL") || evType === "cancelled"
                ? "cancelled"
                : evType.includes("FAIL") || evType === "failed"
                  ? "failed"
                  : "contact_alerted";

      return {
        id: String(ev.id ?? `ev-${idx}`),
        type: mappedType,
        message: String(
          ev.message ?? `${evType} (Level ${ev.level ?? 1} · ${ev.delivery_status ?? "sent"})`
        ),
        contact_name: ev.contact_name ? String(ev.contact_name) : undefined,
        timestamp: String(ev.event_time ?? ev.timestamp ?? new Date().toISOString()),
      };
    }),
  };
}

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const token =
    useAuthStore.getState().accessToken ?? useElderStore.getState().deviceToken;
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(init?.headers ?? {}),
    },
  });

  if (!res.ok) {
    let detail = `API error ${res.status}: ${path}`;
    try {
      const errBody = (await res.json()) as { detail?: string; message?: string };
      if (errBody.detail || errBody.message) {
        detail = errBody.detail ?? errBody.message ?? detail;
      }
    } catch {
      // keep default message
    }
    throw new Error(detail);
  }

  return (await res.json()) as T;
}

/* ---------------- Auth & Adult Profile ---------------- */

export interface RegisterPayload {
  full_name: string;
  email: string;
  password: string;
  confirm_password: string;
  preferred_language: LanguageCode;
  phone_number?: string;
}

export interface RegisterResponse {
  message: string;
  email: string;
  verification_required: boolean;
  delivery_mode: "smtp" | "demo";
  expires_in_seconds: number;
  demo_otp?: string | null;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  expires_in_seconds: number;
  user: AuthUser;
}

export interface AdultProfilePayload {
  full_name: string;
  phone_number: string;
  preferred_language: LanguageCode;
  relationship_to_elder: string;
  address?: string;
  emergency_contact_name: string;
  emergency_contact_phone: string;
}

export function registerUser(payload: RegisterPayload) {
  return apiFetch<RegisterResponse>("/api/auth/register", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function verifyOtp(email: string, otp: string) {
  return apiFetch<AuthResponse>("/api/auth/verify-otp", {
    method: "POST",
    body: JSON.stringify({ email, otp }),
  });
}

export function resendOtp(email: string) {
  return apiFetch<{ message: string; demo_otp?: string | null }>(
    "/api/auth/resend-otp",
    {
      method: "POST",
      body: JSON.stringify({ email }),
    }
  );
}

export function loginUser(email: string, password: string) {
  return apiFetch<AuthResponse>("/api/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export function logoutUser() {
  return apiFetch<{ ok: boolean }>("/api/auth/logout", {
    method: "POST",
    body: JSON.stringify({}),
  });
}

export function fetchAdultProfile() {
  return apiFetch<AuthUser>("/api/adult/profile");
}

export function updateAdultProfile(payload: AdultProfilePayload) {
  return apiFetch<AuthUser>("/api/adult/profile", {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

/* ---------------- Elder, Contacts, Schedules, Pairing ---------------- */

export interface ElderIncidentsResponse {
  elder: Elder;
  contacts?: Contact[];
  incidents: Incident[];
  schedules: Schedule[];
}

export interface PairResponse {
  paired: boolean;
  elder: Elder;
  contacts?: Contact[];
  access_token?: string | null;
}

function mapElder(raw: Record<string, unknown>): Elder {
  return {
    id: String(raw.id ?? "1"),
    name: String(raw.display_name ?? raw.name ?? "Elder"),
    language: String(raw.language ?? "te").toLowerCase() as LanguageCode,
    pairing_code: raw.pairing_code ? String(raw.pairing_code) : undefined,
    sharing_enabled: Boolean(raw.sharing_enabled ?? true),
  };
}

export async function listElders(): Promise<Elder[]> {
  const rows = await apiFetch<Record<string, unknown>[]>("/api/elders");
  return Array.isArray(rows) ? rows.map(mapElder) : [];
}

export async function createElder(payload: {
  name: string;
  language: LanguageCode;
  sharing_enabled?: boolean;
}) {
  const raw = await apiFetch<Record<string, unknown>>("/api/elders", {
    method: "POST",
    body: JSON.stringify({
      display_name: payload.name,
      language: payload.language.toLowerCase(),
      sharing_enabled: payload.sharing_enabled ?? true,
    }),
  });
  return mapElder(raw);
}

export async function updateElder(
  elderId: string,
  payload: {
    name?: string;
    language?: LanguageCode;
    sharing_enabled?: boolean;
  }
) {
  const numericId = toNumericId(elderId);
  const raw = await apiFetch<Record<string, unknown>>(`/api/elders/${numericId}`, {
    method: "PUT",
    body: JSON.stringify({
      ...(payload.name !== undefined ? { display_name: payload.name } : {}),
      ...(payload.language !== undefined
        ? { language: payload.language.toLowerCase() }
        : {}),
      ...(payload.sharing_enabled !== undefined
        ? { sharing_enabled: payload.sharing_enabled }
        : {}),
    }),
  });
  return mapElder(raw);
}

export function fetchElderContacts(elderId: string) {
  const numericId = toNumericId(elderId);
  return apiFetch<Contact[]>(`/api/elders/${numericId}/contacts`);
}

export function saveElderContacts(
  elderId: string,
  contacts: Omit<Contact, "id" | "elder_id">[],
  preferredLanguage: LanguageCode = "te"
) {
  const numericId = toNumericId(elderId);
  return apiFetch<Contact[]>(`/api/elders/${numericId}/contacts`, {
    method: "POST",
    body: JSON.stringify({
      contacts: contacts.map((c) => ({
        name: c.name,
        phone: c.phone,
        priority: c.priority,
        preferred_language: preferredLanguage.toLowerCase(),
        enabled: true,
      })),
    }),
  });
}

export async function createElderSchedule(
  elderId: string,
  payload: { type: "medicine" | "checkin"; label: string; time_of_day: string }
): Promise<Schedule | null> {
  const numericId = toNumericId(elderId);
  const kind = payload.type.toUpperCase();

  if (kind === "CHECKIN") {
    return apiFetch<Schedule>(`/api/elders/${numericId}/schedules`, {
      method: "POST",
      body: JSON.stringify({
        kind: "CHECKIN",
        scheduled_time: payload.time_of_day,
        timezone: "Asia/Kolkata",
        enabled: true,
      }),
    });
  }

  // Medicine schedules: reuse existing medicine or create one via POST /api/medicines
  const medList = await apiFetch<{ items?: Array<{ id?: number }> }>(
    `/api/medicines?elder_id=${numericId}`
  ).catch(() => ({ items: [] }));
  let medicineId = medList.items?.[0]?.id;

  if (!medicineId) {
    const createdMed = await apiFetch<{ id: number }>("/api/medicines", {
      method: "POST",
      body: JSON.stringify({
        elder_id: numericId,
        name: payload.label,
        dosage_label: "",
        active: true,
      }),
    }).catch(() => null);
    medicineId = createdMed?.id;
  }

  if (!medicineId) {
    return null;
  }

  return apiFetch<Schedule>(`/api/elders/${numericId}/schedules`, {
    method: "POST",
    body: JSON.stringify({
      kind: "MEDICINE",
      medicine_id: medicineId,
      scheduled_time: payload.time_of_day,
      timezone: "Asia/Kolkata",
      enabled: true,
    }),
  });
}

export async function pairElderDevice(code: string): Promise<PairResponse> {
  const raw = await apiFetch<Record<string, unknown>>("/api/pair", {
    method: "POST",
    body: JSON.stringify({ pairing_code: code.trim() }),
  });
  return {
    paired: true,
    access_token: raw.access_token ? String(raw.access_token) : null,
    elder: {
      id: String(raw.elder_id ?? raw.id ?? "1"),
      name: String(raw.display_name ?? raw.name ?? "Elder"),
      language: String(raw.language ?? "te").toLowerCase() as LanguageCode,
      sharing_enabled: true,
    },
  };
}

export async function fetchElderIncidents(
  elderId: string
): Promise<ElderIncidentsResponse> {
  const numericId = toNumericId(elderId);
  const [rawElder, rawIncidents, rawSchedules, rawMeds, rawCheckin] =
    await Promise.all([
      apiFetch<Record<string, unknown>>(`/api/elders/${numericId}`),
      apiFetch<Record<string, unknown>[]>(`/api/elders/${numericId}/incidents`),
      apiFetch<Record<string, unknown>[]>(`/api/elders/${numericId}/schedules`).catch(
        () => []
      ),
      apiFetch<{ items?: Array<Record<string, unknown>> }>(
        `/api/medicines?elder_id=${numericId}`
      ).catch(() => ({ items: [] })),
      apiFetch<Record<string, unknown>>(
        `/api/checkin/status?elder_id=${numericId}`
      ).catch(() => null),
    ]);

  const schedules: Schedule[] = Array.isArray(rawSchedules)
    ? rawSchedules.map((s) => {
        const kind = String(s.kind ?? s.type ?? "medicine").toLowerCase() as
          | "medicine"
          | "checkin";
        let status = String(s.status ?? "pending").toLowerCase() as Schedule["status"];
        let label = String(
          s.title ??
            s.label ??
            (kind === "checkin" ? "Daily Safety Check-in" : "Medicine Reminder")
        );

        if (kind === "checkin" && rawCheckin?.status) {
          status = String(rawCheckin.status).toLowerCase() as Schedule["status"];
        } else if (kind === "medicine" && Array.isArray(rawMeds?.items)) {
          const matched = rawMeds.items.find(
            (m) => Number(m.id) === Number(s.medicine_id)
          );
          if (matched?.name) label = String(matched.name);
          if (matched?.today_status) {
            status = String(matched.today_status).toLowerCase() as Schedule["status"];
          }
        }

        return {
          id: String(s.id ?? ""),
          elder_id: String(s.elder_id ?? numericId),
          type: kind,
          label,
          time_of_day: String(s.scheduled_time ?? s.time_of_day ?? "09:00"),
          status,
        };
      })
    : [];

  return {
    elder: {
      id: String(rawElder.id ?? numericId),
      name: String(rawElder.display_name ?? rawElder.name ?? "Elder"),
      language: String(rawElder.language ?? "te").toLowerCase() as LanguageCode,
      pairing_code: rawElder.pairing_code ? String(rawElder.pairing_code) : undefined,
      sharing_enabled: Boolean(rawElder.sharing_enabled ?? true),
    },
    incidents: Array.isArray(rawIncidents)
      ? rawIncidents.map(mapBackendIncident)
      : [],
    schedules,
  };
}

/* ---------------- SOS, Voice & Ack ---------------- */

export async function triggerSos(
  elderId: string,
  fastDemo = false
): Promise<Incident> {
  const numericId = toNumericId(elderId);
  const raw = await apiFetch<Record<string, unknown>>("/api/sos/trigger", {
    method: "POST",
    body: JSON.stringify({
      elder_id: numericId,
      source: fastDemo ? "demo" : "button",
    }),
  });
  return mapBackendIncident(raw);
}

export function resetDemoState() {
  return apiFetch<{ ok?: boolean }>("/api/demo/reset", {
    method: "POST",
    body: JSON.stringify({}),
  });
}

export function cancelSos(incidentId: string) {
  return apiFetch<Record<string, unknown>>(`/api/sos/${incidentId}/cancel`, {
    method: "POST",
    body: JSON.stringify({}),
  });
}

const URGENT_SOS_KEYWORDS = [
  "help",
  "sos",
  "emergency",
  "హెల్ప్",
  "kapadandi",
  "kaapadandi",
  "kapad",
  "kapadu",
  "కాపాడండి",
  "కాపాడు",
  "సహాయం",
  "sahayam",
  "madad",
  "मदद",
  "bachao",
  "बचाओ",
  "udavi",
  "உதவி",
  "காப்பாற்றுங்கள்",
];

function matchesUrgentSosKeyword(transcript: string): boolean {
  const lower = transcript.toLowerCase();
  return URGENT_SOS_KEYWORDS.some((kw) => lower.includes(kw));
}

export type VoicePromptContext =
  | "NONE"
  | "MEDICINE_PROMPT"
  | "CHECKIN_PROMPT"
  | "SOS_CANCEL_WINDOW";

export async function interpretVoice(
  _audio: Blob,
  _mimeType: string,
  language: LanguageCode,
  transcript = "help",
  context: VoicePromptContext = "NONE"
): Promise<VoiceInterpretResponse> {
  const localeMap: Record<LanguageCode, string> = {
    te: "te-IN",
    hi: "hi-IN",
    ta: "ta-IN",
    en: "en-IN",
  };
  const effectiveTranscript = transcript.trim() || "help";
  const t = getMessages(language);

  if (matchesUrgentSosKeyword(effectiveTranscript)) {
    return {
      intent: "SOS",
      confidence: 0.98,
      reply_text: t.helpSent,
      reply_audio: null,
      language,
    };
  }

  const raw = await apiFetch<{
    intent: string;
    confidence: number;
    spoken_reply_key?: string;
    reply_text?: string;
  }>("/api/voice/interpret", {
    method: "POST",
    body: JSON.stringify({
      transcript: effectiveTranscript,
      locale: localeMap[language] ?? "en-IN",
      context,
      confidence: 0.9,
    }),
  });

  const normalizedIntent: VoiceIntent =
    raw.intent === "HELP" ? "SOS" : (raw.intent as VoiceIntent);

  const localizedReply =
    normalizedIntent === "SOS"
      ? t.helpSent
      : normalizedIntent === "UNKNOWN"
        ? t.retry
        : t.confirmed;

  return {
    intent: normalizedIntent,
    confidence: raw.confidence,
    reply_text: language === "en" ? (raw.reply_text ?? localizedReply) : localizedReply,
    reply_audio: null,
    language,
  };
}

export function setElderLanguage(elderId: string, language: LanguageCode) {
  const numericId = toNumericId(elderId);
  return apiFetch<Record<string, unknown>>(`/api/elders/${numericId}`, {
    method: "PUT",
    body: JSON.stringify({ language: language.toLowerCase() }),
  });
}

export async function fetchAckDetails(token: string): Promise<AckDetails> {
  const raw = await apiFetch<Record<string, unknown>>(`/api/ack/${token}`);
  return {
    token,
    incident_id: String(raw.incident_id ?? ""),
    elder_name: String(raw.elder_first_name ?? raw.elder_name ?? "Elder"),
    contact_name: String(raw.contact_name ?? "Family Member"),
    status: mapIncidentStatus(String(raw.status ?? "acknowledged")),
    acknowledged_by: raw.acknowledged_by ? String(raw.acknowledged_by) : undefined,
  };
}

export async function respondCheckin(elderId: string) {
  const numericId = toNumericId(elderId);
  return apiFetch<Record<string, unknown>>("/api/checkin/respond", {
    method: "POST",
    body: JSON.stringify({ elder_id: numericId, action: "SAFE" }),
  });
}

export interface ElderMedicineItem {
  id: number;
  name: string;
  dosage_label?: string;
  today_status?: string | null;
  active_log_id?: number | null;
}

export async function fetchElderMedicines(
  elderId: string
): Promise<ElderMedicineItem[]> {
  const numericId = toNumericId(elderId);
  const res = await apiFetch<{ items?: ElderMedicineItem[] }>(
    `/api/medicines?elder_id=${numericId}`
  ).catch(() => ({ items: [] }));
  return Array.isArray(res.items) ? res.items : [];
}

export async function respondMedicine(
  elderId: string,
  action: "TAKEN" | "LATER",
  logId?: string | number | null,
  medicineId?: string | number | null
) {
  const numericId = toNumericId(elderId);
  let targetLogId = logId ? Number(logId) : 0;
  let targetMedId = medicineId ? Number(medicineId) : 0;

  if (!targetLogId && !targetMedId) {
    const items = await fetchElderMedicines(String(numericId));
    const active = items.find((m) => m.active_log_id) ?? items[0];
    targetLogId = Number(active?.active_log_id ?? 0);
    targetMedId = Number(active?.id ?? 0);
  }

  if (targetLogId) {
    return apiFetch<Record<string, unknown>>(
      `/api/medicines/${targetLogId}/respond`,
      {
        method: "POST",
        body: JSON.stringify({ action }),
      }
    );
  }

  if (targetMedId) {
    return apiFetch<Record<string, unknown>>(
      `/api/medicines/by-medicine/${targetMedId}/respond`,
      {
        method: "POST",
        body: JSON.stringify({ action }),
      }
    );
  }

  return null;
}

export function respondToIncident(incidentId: string, contactName: string) {
  return apiFetch<Record<string, unknown>>(`/api/sos/${incidentId}/acknowledge`, {
    method: "POST",
    body: JSON.stringify({ acknowledged_by: contactName }),
  });
}
