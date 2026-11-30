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
  payload: {
    type: "medicine" | "checkin";
    label: string;
    time_of_day: string;
    dosage_label?: string;
    timezone?: string;
    recurrence_type?: "DAILY" | "DATE_RANGE";
    start_date?: string | null;
    end_date?: string | null;
    notes?: string | null;
    confirm_overlap?: boolean;
  }
): Promise<BackendScheduleItem | null> {
  const numericId = toNumericId(elderId);
  const kind = payload.type.toUpperCase();
  const tz = payload.timezone || "Asia/Kolkata";

  if (kind === "CHECKIN") {
    return apiFetch<BackendScheduleItem>(`/api/elders/${numericId}/schedules`, {
      method: "POST",
      body: JSON.stringify({
        kind: "CHECKIN",
        scheduled_time: payload.time_of_day,
        timezone: tz,
        enabled: true,
      }),
    });
  }

  return apiFetch<BackendScheduleItem>(`/api/elders/${numericId}/schedules`, {
    method: "POST",
    body: JSON.stringify({
      kind: "MEDICINE",
      medicine_name: payload.label.trim(),
      dosage_label: (payload.dosage_label ?? "").trim(),
      scheduled_time: payload.time_of_day,
      timezone: tz,
      enabled: true,
      recurrence_type: payload.recurrence_type ?? "DAILY",
      start_date: payload.recurrence_type === "DATE_RANGE" ? payload.start_date ?? null : null,
      end_date: payload.recurrence_type === "DATE_RANGE" ? payload.end_date ?? null : null,
      notes: payload.notes ?? null,
      confirm_overlap: Boolean(payload.confirm_overlap),
    }),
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

export async function updateElderSchedule(
  elderId: string | number,
  scheduleId: number,
  payload: {
    medicine_name?: string;
    dosage_label?: string;
    scheduled_time?: string;
    timezone?: string;
    enabled?: boolean;
    recurrence_type?: "DAILY" | "DATE_RANGE";
    start_date?: string | null;
    end_date?: string | null;
    notes?: string | null;
    confirm_overlap?: boolean;
  }
): Promise<BackendScheduleItem> {
  return apiFetch<BackendScheduleItem>(
    `/api/elders/${toNumericId(elderId)}/schedules/${scheduleId}`,
    {
      method: "PATCH",
      body: JSON.stringify(payload),
    }
  );
}

export async function deleteElderSchedule(
  elderId: string | number,
  scheduleId: number
): Promise<{ deleted: boolean; schedule_id: number }> {
  return apiFetch<{ deleted: boolean; schedule_id: number }>(
    `/api/elders/${toNumericId(elderId)}/schedules/${scheduleId}`,
    {
      method: "DELETE",
    }
  );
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


// --- Merged Voice Assistant, Diagnostics & Adult Notification API Helpers ---

export interface BackendMedicineItem {
  id: number;
  elder_id: number;
  name: string;
  dosage_label: string;
  instructions?: string | null;
  active: boolean;
  today_status?: string | null;
  active_log_id?: number | null;
  delivery_status?: string | null;
  response_method?: string | null;
  last_response_text?: string | null;
  last_response_language?: string | null;
  last_translated_response?: string | null;
  retry_count?: number | null;
  attempt_count?: number | null;
  missed_count?: number | null;
  triggered_at?: string | null;
  last_attempt_at?: string | null;
  displayed_at?: string | null;
  acknowledged_at?: string | null;
  delivery_event_id?: string | null;
  deferred_until?: string | null;
  next_reminder_at?: string | null;
  scheduled_for?: string | null;
  responded_at?: string | null;
}

export interface BackendScheduleItem {
  id: number;
  elder_id: number;
  kind: "MEDICINE" | "CHECKIN";
  medicine_id?: number | null;
  medicine_name?: string | null;
  dosage_label?: string | null;
  scheduled_time: string;
  timezone: string;
  enabled: boolean;
  recurrence_type?: "DAILY" | "DATE_RANGE";
  start_date?: string | null;
  end_date?: string | null;
  notes?: string | null;
  completed_at?: string | null;
  today_status?: string | null;
  active_log_id?: number | null;
  delivery_status?: string | null;
  response_method?: string | null;
  retry_count?: number | null;
  attempt_count?: number | null;
  missed_count?: number | null;
  last_attempt_at?: string | null;
  displayed_at?: string | null;
  acknowledged_at?: string | null;
  delivery_event_id?: string | null;
  next_reminder_at?: string | null;
  deferred_until?: string | null;
  responded_at?: string | null;
}

export interface VoiceCommandResponse {
  intent: string;
  confidence: number;
  state: string;
  reply_text: string;
  speech_rate: "normal" | "slow";
  language: LanguageCode;
  requires_confirmation: boolean;
  pending_action?: string | null;
  navigation_target?: string | null;
  action_result?: Record<string, unknown> | null;
}

export interface VoiceProviderSummary {
  api_keys_required: boolean;
  default_asr: string;
  default_tts: string;
  providers: Array<{
    id: string;
    kind: "asr" | "tts";
    name: string;
    installed_locally: boolean;
    offline_capable: boolean;
    supported_languages: string[];
  }>;
}

export interface SynthesizedAudioResult {
  blob: Blob;
  format: string;
  provider: string;
  language: string;
  latencyMs: number;
}

export interface VoiceDiagnosticPayload {
  elder_id: number;
  language: string;
  reminder_id?: string;
  schedule_id?: number;
  reminder_triggered?: boolean;
  reminder_triggered_at?: string;
  popup_displayed?: boolean;
  notification_permission?: string;
  notification_attempted?: boolean;
  tts_provider?: string;
  tts_playback_started?: boolean;
  tts_error?: string;
  recording_started?: boolean;
  recording_started_at?: string;
  recording_ended_at?: string;
  recording_duration_ms?: number;
  asr_provider?: string;
  detected_language?: string;
  transcription_duration_ms?: number;
  transcript?: string;
  intent?: string;
  confidence?: number;
  conversation_state?: string;
  action_executed?: boolean;
  backend_action_result?: string;
  dashboard_synced?: boolean;
  response_language?: string;
  failure_stage?: string;
  details?: string;
}

export interface AdultNotificationItem {
  id: number;
  elder_id: number;
  medicine_log_id?: number | null;
  schedule_id?: number | null;
  event_type: string;
  elder_name: string;
  medicine_name?: string | null;
  original_transcript?: string | null;
  elder_language: string;
  translated_message: string;
  adult_language: string;
  translation_available: boolean;
  detected_intent?: string | null;
  medicine_status?: string | null;
  next_reminder_at?: string | null;
  is_read: boolean;
  created_at: string;
}

function getBearerAuthHeaders(): Record<string, string> {
  const token =
    useAuthStore.getState().accessToken ?? useElderStore.getState().deviceToken;
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export function getElderMedicines(elderId: string | number) {
  return apiFetch<{ items: BackendMedicineItem[] }>(
    `/api/medicines?elder_id=${toNumericId(elderId)}`
  );
}

export function getElderSchedules(elderId: string | number) {
  return apiFetch<BackendScheduleItem[]>(
    `/api/elders/${toNumericId(elderId)}/schedules`
  );
}

export function getElderCheckinStatus(elderId: string | number) {
  return apiFetch<{ status: string }>(
    `/api/checkin/status?elder_id=${toNumericId(elderId)}`
  );
}

export function respondElderMedicine(
  logId: number,
  action: "TAKEN" | "LATER" | "NOT_TAKEN",
  responseMethod: "voice" | "touch" = "touch"
) {
  return apiFetch<Record<string, unknown>>(`/api/medicines/${logId}/respond`, {
    method: "POST",
    body: JSON.stringify({ action, response_method: responseMethod }),
  });
}

export function respondElderCheckin(elderId: string | number) {
  return apiFetch<Record<string, unknown>>("/api/checkin/respond", {
    method: "POST",
    body: JSON.stringify({ elder_id: toNumericId(elderId), action: "SAFE" }),
  });
}

export function reportMedicineDelivery(logId: number, deliveryStatus: string) {
  return apiFetch<Record<string, unknown>>(`/api/medicines/${logId}/delivery`, {
    method: "POST",
    body: JSON.stringify({ delivery_status: deliveryStatus }),
  });
}

export function sendVoiceCommand(payload: {
  transcript: string;
  locale: string;
  confidence?: number;
  elder_id?: number;
  active_medicine_log_id?: number;
  active_question?: string;
  client_request_id?: string;
}) {
  return apiFetch<VoiceCommandResponse>("/api/voice/command", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function confirmVoiceAction(elderId?: number) {
  return apiFetch<VoiceCommandResponse>("/api/voice/confirm", {
    method: "POST",
    body: JSON.stringify({ elder_id: elderId }),
  });
}

export function cancelVoiceAction(elderId?: number) {
  return apiFetch<VoiceCommandResponse>("/api/voice/cancel", {
    method: "POST",
    body: JSON.stringify({ elder_id: elderId }),
  });
}

export function getVoiceProviders() {
  return apiFetch<VoiceProviderSummary>("/api/voice/providers");
}

export async function synthesizeVoiceAudioDetailed(
  text: string,
  language: LanguageCode,
  elderId?: number
): Promise<SynthesizedAudioResult | null> {
  if (USE_MOCKS) return null;
  const res = await fetch(`${API_BASE}/api/voice/synthesize`, {
    method: "POST",
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...getBearerAuthHeaders(),
    },
    body: JSON.stringify({ text, language, elder_id: elderId }),
  });
  if (!res.ok) return null;
  const blob = await res.blob();
  const format = res.headers.get("content-type") || blob.type || "audio/wav";
  const provider = res.headers.get("x-voice-provider") || `mms_tts_${language}`;
  const respLang = res.headers.get("x-voice-language") || language;
  const latencyMs = Number(res.headers.get("x-voice-latency-ms") || "0");
  return { blob, format, provider, language: respLang, latencyMs };
}

export async function synthesizeVoiceAudio(
  text: string,
  language: LanguageCode,
  elderId?: number
): Promise<Blob | null> {
  const detailed = await synthesizeVoiceAudioDetailed(text, language, elderId);
  return detailed?.blob ?? null;
}

export async function transcribeVoiceAudio(
  audioBlob: Blob,
  language?: LanguageCode,
  elderId?: number
): Promise<{
  text: string;
  detected_language: string;
  language_probability: number;
  processing_time_ms: number;
  provider: string;
}> {
  const form = new FormData();
  const ext = audioBlob.type.includes("wav") ? "wav" : "webm";
  form.append("file", audioBlob, `recording.${ext}`);
  if (language) form.append("language", language);
  if (elderId != null) form.append("elder_id", String(elderId));
  const res = await fetch(`${API_BASE}/api/voice/transcribe`, {
    method: "POST",
    credentials: "include",
    headers: { ...getBearerAuthHeaders() },
    body: form,
  });
  if (!res.ok) {
    throw new Error(`Transcription failed (${res.status})`);
  }
  return res.json();
}

export function postVoiceDiagnostic(payload: VoiceDiagnosticPayload) {
  if (USE_MOCKS) return Promise.resolve(null);
  return apiFetch<VoiceDiagnosticPayload & { timestamp: string }>(
    "/api/voice/diagnostics",
    { method: "POST", body: JSON.stringify(payload) }
  ).catch(() => null);
}

export function getVoiceDiagnostics(elderId?: number, limit = 50) {
  const params = new URLSearchParams({ limit: String(limit) });
  if (elderId != null) params.set("elder_id", String(elderId));
  return apiFetch<{ items: Array<VoiceDiagnosticPayload & { timestamp: string }> }>(
    `/api/voice/diagnostics?${params.toString()}`
  );
}

export function listElderNotifications(elderId: number, limit = 50) {
  return apiFetch<{ items: AdultNotificationItem[]; unread_count: number }>(
    `/api/elders/${elderId}/notifications?limit=${limit}`
  );
}

export function markElderNotificationRead(elderId: number, notificationId: number) {
  return apiFetch<AdultNotificationItem>(
    `/api/elders/${elderId}/notifications/${notificationId}/read`,
    { method: "POST" }
  );
}

export function markAllElderNotificationsRead(elderId: number) {
  return apiFetch<{ updated: number }>(
    `/api/elders/${elderId}/notifications/read-all`,
    { method: "POST" }
  );
}

export interface ElderDeviceItem {
  id: number;
  elder_id: number;
  device_label: string;
  is_active: boolean;
  paired_at: string;
  last_seen_at?: string | null;
  revoked_at?: string | null;
}

export function fetchElderDeviceSession() {
  return apiFetch<{
    device_id: number;
    elder_id: number;
    elder_name: string;
    language: LanguageCode;
    device_label: string;
    token_expires_at: string;
  }>("/api/elder-device/me");
}

export function listElderDevices(elderId: number | string) {
  return apiFetch<ElderDeviceItem[]>(`/api/elders/${toNumericId(elderId)}/devices`);
}

export function removeElderDevice(elderId: number | string, deviceId: number) {
  return apiFetch<{ ok: boolean; device_id: number; revoked: boolean }>(
    `/api/elders/${toNumericId(elderId)}/devices/${deviceId}`,
    { method: "DELETE" }
  );
}

export function updateMedicine(
  medicineId: number,
  payload: { name?: string; dosage_label?: string; instructions?: string; active?: boolean }
) {
  return apiFetch<Record<string, unknown>>(`/api/medicines/${medicineId}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export function deleteMedicine(medicineId: number) {
  return apiFetch<{ ok: boolean; deleted_medicine_id: number }>(`/api/medicines/${medicineId}`, {
    method: "DELETE",
  });
}

export function logoutElderDevice() {
  return apiFetch<{ ok: boolean }>("/api/elder-device/logout", {
    method: "POST",
    body: JSON.stringify({}),
  });
}
