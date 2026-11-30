import type {
  AckDetails,
  Contact,
  Elder,
  Incident,
  LanguageCode,
  Schedule,
  VoiceInterpretResponse,
} from "./api-types";
import { useElderStore, type AdultUserSummary } from "./store";

export const USE_MOCKS = process.env.NEXT_PUBLIC_USE_MOCKS === "true";

export const API_BASE = USE_MOCKS
  ? ""
  : process.env.NEXT_PUBLIC_API_URL
    ? process.env.NEXT_PUBLIC_API_URL.replace(/\/$/, "")
    : typeof window !== "undefined" &&
        window.location.hostname !== "localhost" &&
        window.location.hostname !== "127.0.0.1"
      ? ""
      : "http://localhost:8000";

function authHeaders(scope: "adult" | "elder" | "none" = "adult"): Record<string, string> {
  const state = useElderStore.getState();
  const token =
    scope === "elder"
      ? state.elderDeviceToken
      : scope === "adult"
        ? state.adultToken
        : null;
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export async function apiFetch<T>(
  path: string,
  init?: RequestInit,
  scope: "adult" | "elder" | "none" = "adult"
): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...authHeaders(scope),
      ...(init?.headers ?? {}),
    },
  });

  if (!res.ok) {
    if (res.status === 401) {
      if (scope === "adult") {
        useElderStore.getState().clearAdultSession();
      } else if (scope === "elder") {
        useElderStore.getState().clearElderDeviceSession();
      }
    }
    const errBody = await res.json().catch(() => ({}));
    const msg = (errBody as { detail?: string }).detail || `API error ${res.status}: ${path}`;
    throw new Error(msg);
  }

  if (res.status === 204) {
    return undefined as T;
  }

  return (await res.json()) as T;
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
  user: AdultUserSummary;
}

export interface BackendElder {
  id: number;
  display_name: string;
  language: LanguageCode;
  timezone: string;
  age?: number | null;
  date_of_birth?: string | null;
  gender?: string | null;
  phone_number?: string | null;
  relationship_to_adult?: string | null;
  address?: string | null;
  medical_notes?: string | null;
  emergency_contact_name?: string | null;
  emergency_contact_phone?: string | null;
  sharing_enabled: boolean;
  pairing_code?: string | null;
  created_at: string;
}

export interface PairingCreateResponse {
  pairing_id: number;
  elder_id: number;
  elder_name: string;
  pairing_code: string;
  pairing_url: string;
  qr_svg_data_uri: string;
  status: string;
  expires_at: string;
}

export interface PairingSubmitResponse {
  pairing_id: number;
  status: string;
  elder_name: string;
  claim_token: string;
  expires_at: string;
}

export interface ElderDeviceInfo {
  id: number;
  elder_id: number;
  device_identifier: string;
  device_name: string;
  paired_at: string;
  last_seen_at?: string | null;
  revoked_at?: string | null;
  is_active: boolean;
}

export interface ElderDeviceSession {
  device: ElderDeviceInfo;
  elder: BackendElder;
  access_token: string;
  refresh_token: string;
  expires_in_seconds: number;
}

export interface PairingClaimResponse {
  pairing_id: number;
  status: string;
  session?: ElderDeviceSession | null;
}

export interface PairingPendingItem {
  pairing_id: number;
  elder_id: number;
  elder_name: string;
  status: string;
  device_name?: string | null;
  device_info?: string | null;
  requested_at?: string | null;
  expires_at: string;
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
}

// --- Adult Auth & Profile ---
export function registerAdult(payload: {
  full_name: string;
  email: string;
  password: string;
  confirm_password: string;
  preferred_language: LanguageCode;
  phone_number?: string;
}) {
  return apiFetch<RegisterResponse>(
    "/api/auth/register",
    { method: "POST", body: JSON.stringify(payload) },
    "none"
  );
}

export function verifyOtp(payload: { email: string; otp: string }) {
  return apiFetch<AuthResponse>(
    "/api/auth/verify-otp",
    { method: "POST", body: JSON.stringify(payload) },
    "none"
  );
}

export function resendOtp(email: string) {
  return apiFetch<{ message: string; demo_otp?: string | null }>(
    "/api/auth/resend-otp",
    { method: "POST", body: JSON.stringify({ email }) },
    "none"
  );
}

export function loginAdult(payload: { email: string; password: string }) {
  return apiFetch<AuthResponse>(
    "/api/auth/login",
    { method: "POST", body: JSON.stringify(payload) },
    "none"
  );
}

export function logoutAdult() {
  return apiFetch<{ ok: boolean }>("/api/auth/logout", { method: "POST" }, "adult");
}

export function updateAdultProfile(payload: {
  full_name: string;
  phone_number: string;
  preferred_language: LanguageCode;
  relationship_to_elder: string;
  address?: string;
  emergency_contact_name?: string;
  emergency_contact_phone?: string;
}) {
  return apiFetch<AdultUserSummary>(
    "/api/adult/profile",
    { method: "PUT", body: JSON.stringify(payload) },
    "adult"
  );
}

// --- Elders & Contacts & Schedules ---
export function listElders() {
  return apiFetch<BackendElder[]>("/api/elders", undefined, "adult");
}

export function createElder(payload: {
  name?: string;
  display_name?: string;
  language: LanguageCode;
  timezone?: string;
  age?: number;
  phone_number?: string;
  relationship_to_adult?: string;
  medical_notes?: string;
  sharing_enabled?: boolean;
}) {
  return apiFetch<BackendElder>(
    "/api/elders",
    {
      method: "POST",
      body: JSON.stringify({
        display_name: payload.display_name ?? payload.name ?? "Elder",
        language: payload.language,
        timezone: payload.timezone ?? "Asia/Kolkata",
        age: payload.age,
        phone_number: payload.phone_number,
        relationship_to_adult: payload.relationship_to_adult,
        medical_notes: payload.medical_notes,
        sharing_enabled: payload.sharing_enabled ?? true,
      }),
    },
    "adult"
  );
}

export function updateElder(
  elderId: string | number,
  payload: Partial<BackendElder>
) {
  return apiFetch<BackendElder>(
    `/api/elders/${elderId}`,
    { method: "PUT", body: JSON.stringify(payload) },
    "adult"
  );
}

export function listElderContacts(elderId: string | number) {
  const numericId = String(elderId).replace(/\D/g, "") || "1";
  return apiFetch<Contact[]>(`/api/elders/${numericId}/contacts`, undefined, "adult");
}

export function saveElderContacts(
  elderId: string | number,
  contacts: Omit<Contact, "id" | "elder_id">[]
) {
  return apiFetch<Contact[]>(
    `/api/elders/${elderId}/contacts`,
    {
      method: "POST",
      body: JSON.stringify({
        contacts: contacts.map((c) => ({
          name: c.name,
          phone: c.phone,
          priority: c.priority,
          preferred_language: "en",
          enabled: true,
        })),
      }),
    },
    "adult"
  );
}

export function createElderSchedule(
  elderId: string | number,
  payload: { type: "medicine" | "checkin"; label: string; time_of_day: string }
) {
  return apiFetch<Schedule>(
    `/api/elders/${elderId}/schedules`,
    {
      method: "POST",
      body: JSON.stringify({
        kind: payload.type === "medicine" ? "MEDICINE" : "CHECKIN",
        medicine_name: payload.type === "medicine" ? payload.label : undefined,
        scheduled_time: payload.time_of_day,
        timezone: "Asia/Kolkata",
        enabled: true,
      }),
    },
    "adult"
  );
}

// --- QR / Manual Pairing & Devices ---
export function createPairingSession(elderId: number) {
  return apiFetch<PairingCreateResponse>(
    "/api/pairing/create",
    { method: "POST", body: JSON.stringify({ elder_id: elderId }) },
    "adult"
  );
}

export function submitPairingRequest(payload: {
  pairing_token?: string;
  pairing_code?: string;
  device_name?: string;
}) {
  return apiFetch<PairingSubmitResponse>(
    "/api/pairing/submit",
    { method: "POST", body: JSON.stringify(payload) },
    "none"
  );
}

export function claimPairingSession(pairingId: number, claimToken: string) {
  return apiFetch<PairingClaimResponse>(
    `/api/pairing/${pairingId}/claim`,
    { method: "POST", body: JSON.stringify({ claim_token: claimToken }) },
    "none"
  );
}

export function listPendingPairings() {
  return apiFetch<PairingPendingItem[]>("/api/pairing/pending", undefined, "adult");
}

export function approvePairing(pairingId: number) {
  return apiFetch<{ pairing_id: number; status: string }>(
    `/api/pairing/${pairingId}/approve`,
    { method: "POST" },
    "adult"
  );
}

export function rejectPairing(pairingId: number) {
  return apiFetch<{ pairing_id: number; status: string }>(
    `/api/pairing/${pairingId}/reject`,
    { method: "POST" },
    "adult"
  );
}

export function listElderDevices(elderId: number | string) {
  return apiFetch<ElderDeviceInfo[]>(`/api/elders/${elderId}/devices`, undefined, "adult");
}

export function revokeElderDevice(elderId: number | string, deviceId: number) {
  return apiFetch<{ ok: boolean }>(
    `/api/elders/${elderId}/devices/${deviceId}`,
    { method: "DELETE" },
    "adult"
  );
}

export function getElderDeviceMe() {
  return apiFetch<ElderDeviceSession>("/api/elder-device/me", undefined, "elder");
}

export function pairElderDevice(code: string) {
  return apiFetch<PairResponse>(
    "/api/pair",
    { method: "POST", body: JSON.stringify({ pairing_code: code }) },
    "none"
  );
}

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
  retry_count?: number | null;
  triggered_at?: string | null;
  deferred_until?: string | null;
  scheduled_for?: string | null;
  responded_at?: string | null;
}

export interface BackendScheduleItem {
  id: number;
  elder_id: number;
  kind: "MEDICINE" | "CHECKIN";
  medicine_id?: number | null;
  medicine_name?: string | null;
  scheduled_time: string;
  timezone: string;
  enabled: boolean;
  today_status?: string | null;
  active_log_id?: number | null;
  delivery_status?: string | null;
  response_method?: string | null;
  retry_count?: number | null;
  deferred_until?: string | null;
  responded_at?: string | null;
}

// --- Incidents, Medicines, Check-in, Demo ---
export async function fetchElderIncidents(elderId: string): Promise<ElderIncidentsResponse> {
  const numericId = elderId.replace(/\D/g, "") || "1";
  const scope = useElderStore.getState().elderDeviceToken ? "elder" : "adult";
  const [elder, incidents, rawSchedules, medResp] = await Promise.all([
    apiFetch<BackendElder>(`/api/elders/${numericId}`, undefined, scope),
    apiFetch<Incident[]>(`/api/elders/${numericId}/incidents`, undefined, scope),
    apiFetch<BackendScheduleItem[]>(`/api/elders/${numericId}/schedules`, undefined, scope).catch(() => []),
    apiFetch<{ items: BackendMedicineItem[] }>(`/api/medicines?elder_id=${numericId}`, undefined, scope).catch(() => ({ items: [] })),
  ]);

  const medById = new Map(medResp.items.map((m) => [m.id, m]));
  const schedules: Schedule[] = rawSchedules.map((s) => {
    const med = s.medicine_id ? medById.get(s.medicine_id) : undefined;
    const rawStatus = (
      s.today_status ??
      (s.kind === "MEDICINE" ? med?.today_status : undefined) ??
      "PENDING"
    ).toLowerCase();
    const mappedStatus: Schedule["status"] =
      rawStatus === "taken"
        ? "taken"
        : rawStatus === "later" || rawStatus === "delayed"
          ? "later"
          : rawStatus === "safe"
            ? "safe"
            : "pending";
    return {
      id: String(s.id),
      elder_id: String(s.elder_id),
      type: s.kind === "MEDICINE" ? "medicine" : "checkin",
      label: s.kind === "MEDICINE" ? (s.medicine_name ?? med?.name ?? "Medicine") : "Daily Safety Check-in",
      time_of_day: s.scheduled_time,
      status: mappedStatus,
      delivery_status: s.delivery_status ?? med?.delivery_status ?? undefined,
      response_method: s.response_method ?? med?.response_method ?? undefined,
      retry_count: s.retry_count ?? med?.retry_count ?? undefined,
      deferred_until: s.deferred_until ?? med?.deferred_until ?? undefined,
      responded_at: s.responded_at ?? med?.responded_at ?? undefined,
    };
  });

  return {
    elder: {
      id: String(elder.id),
      name: elder.display_name,
      language: elder.language,
      sharing_enabled: elder.sharing_enabled,
    },
    incidents,
    schedules,
  };
}

export function getElderMedicines(elderId: string | number) {
  const numericId = String(elderId).replace(/\D/g, "") || "1";
  const scope = useElderStore.getState().elderDeviceToken ? "elder" : "adult";
  return apiFetch<{ elder_id: number; items: BackendMedicineItem[] }>(
    `/api/medicines?elder_id=${numericId}`,
    undefined,
    scope
  );
}

export function getElderSchedules(elderId: string | number) {
  const numericId = String(elderId).replace(/\D/g, "") || "1";
  const scope = useElderStore.getState().elderDeviceToken ? "elder" : "adult";
  return apiFetch<BackendScheduleItem[]>(`/api/elders/${numericId}/schedules`, undefined, scope);
}

export function respondElderMedicine(
  logId: number,
  action: "TAKEN" | "LATER",
  responseMethod: "voice" | "touch" = "touch"
) {
  const scope = useElderStore.getState().elderDeviceToken ? "elder" : "adult";
  return apiFetch<{ medicine_log_id: number; status: string }>(
    `/api/medicines/${logId}/respond`,
    {
      method: "POST",
      body: JSON.stringify({ action, response_method: responseMethod }),
    },
    scope
  );
}

export function reportMedicineDelivery(
  logId: number,
  deliveryStatus:
    | "delivered_to_active_session"
    | "notification_permission_denied"
    | "speech_started"
    | "speech_completed"
    | "failed"
) {
  const scope = useElderStore.getState().elderDeviceToken ? "elder" : "adult";
  return apiFetch<{ medicine_log_id: number; delivery_status: string }>(
    `/api/medicines/${logId}/delivery`,
    {
      method: "POST",
      body: JSON.stringify({ delivery_status: deliveryStatus }),
    },
    scope
  );
}

export function getElderCheckinStatus(elderId: string | number) {
  const numericId = String(elderId).replace(/\D/g, "") || "1";
  const scope = useElderStore.getState().elderDeviceToken ? "elder" : "adult";
  return apiFetch<{ elder_id: number; status: string }>(
    `/api/checkin/status?elder_id=${numericId}`,
    undefined,
    scope
  );
}

export function respondElderCheckin(elderId: string | number) {
  const numericId = Number(String(elderId).replace(/\D/g, "") || "1");
  const scope = useElderStore.getState().elderDeviceToken ? "elder" : "adult";
  return apiFetch<{ checkin_id: number; status: string }>(
    "/api/checkin/respond",
    { method: "POST", body: JSON.stringify({ elder_id: numericId }) },
    scope
  );
}

export function triggerSos(elderId: string, fastDemo = false) {
  const numericId = Number(elderId.replace(/\D/g, "") || "1");
  const scope = useElderStore.getState().elderDeviceToken ? "elder" : "adult";
  return apiFetch<Incident>(
    "/api/sos/trigger",
    {
      method: "POST",
      body: JSON.stringify({ elder_id: numericId, source: fastDemo ? "demo" : "button" }),
    },
    scope
  );
}

export function cancelSos(incidentId: string) {
  const scope = useElderStore.getState().elderDeviceToken ? "elder" : "adult";
  return apiFetch<{ ok: boolean }>(
    `/api/sos/${incidentId}/cancel`,
    { method: "POST", body: JSON.stringify({}) },
    scope
  );
}

export function resetDemoState() {
  return apiFetch<{ ok: boolean }>(
    "/api/demo/reset",
    { method: "POST", body: JSON.stringify({}) },
    "adult"
  );
}

export function fetchAckDetails(token: string) {
  return apiFetch<AckDetails>(`/api/ack/${token}`, undefined, "none");
}

export function respondToIncident(incidentId: string, contactName: string) {
  return apiFetch<{ ok: boolean; incident: Incident }>(
    `/api/sos/${incidentId}/acknowledge`,
    {
      method: "POST",
      body: JSON.stringify({ acknowledged_by: contactName }),
    },
    "adult"
  );
}

// --- Voice Assistant APIs ---
export function interpretVoice(
  transcript: string,
  locale: string,
  confidence = 1.0
): Promise<VoiceInterpretResponse> {
  return apiFetch<VoiceInterpretResponse>(
    "/api/voice/interpret",
    {
      method: "POST",
      body: JSON.stringify({ transcript, locale, context: "NONE", confidence }),
    },
    "elder"
  );
}

export function sendVoiceCommand(payload: {
  transcript: string;
  locale: string;
  confidence?: number;
  elder_id?: number;
}) {
  const state = useElderStore.getState();
  const scope = state.elderDeviceToken ? "elder" : state.adultToken ? "adult" : "none";
  return apiFetch<VoiceCommandResponse>(
    "/api/voice/command",
    { method: "POST", body: JSON.stringify(payload) },
    scope
  );
}

export function confirmVoiceAction(elderId?: number) {
  const state = useElderStore.getState();
  const scope = state.elderDeviceToken ? "elder" : state.adultToken ? "adult" : "none";
  return apiFetch<VoiceCommandResponse>(
    "/api/voice/confirm",
    { method: "POST", body: JSON.stringify({ elder_id: elderId }) },
    scope
  );
}

export function cancelVoiceAction(elderId?: number) {
  const state = useElderStore.getState();
  const scope = state.elderDeviceToken ? "elder" : state.adultToken ? "adult" : "none";
  return apiFetch<VoiceCommandResponse>(
    "/api/voice/cancel",
    { method: "POST", body: JSON.stringify({ elder_id: elderId }) },
    scope
  );
}

export function setElderLanguage(elderId: string, language: LanguageCode) {
  const numericId = elderId.replace(/\D/g, "") || "1";
  const scope = useElderStore.getState().elderDeviceToken ? "elder" : "adult";
  return apiFetch<BackendElder>(
    `/api/elders/${numericId}`,
    { method: "PATCH", body: JSON.stringify({ language }) },
    scope
  );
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

export function getVoiceProviders() {
  return apiFetch<VoiceProviderSummary>("/api/voice/providers", undefined, "none");
}

export async function synthesizeVoiceAudio(
  text: string,
  language: LanguageCode,
  elderId?: number
): Promise<Blob | null> {
  if (USE_MOCKS) return null;
  const state = useElderStore.getState();
  const scope = state.elderDeviceToken ? "elder" : state.adultToken ? "adult" : "none";
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...authHeaders(scope),
  };
  const res = await fetch(`${API_BASE}/api/voice/synthesize`, {
    method: "POST",
    headers,
    body: JSON.stringify({ text, language, elder_id: elderId }),
  });
  if (!res.ok) return null;
  return res.blob();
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
  const state = useElderStore.getState();
  const scope = state.elderDeviceToken ? "elder" : state.adultToken ? "adult" : "none";
  const form = new FormData();
  const ext = audioBlob.type.includes("wav") ? "wav" : "webm";
  form.append("file", audioBlob, `recording.${ext}`);
  if (language) form.append("language", language);
  if (elderId != null) form.append("elder_id", String(elderId));
  const res = await fetch(`${API_BASE}/api/voice/transcribe`, {
    method: "POST",
    headers: { ...authHeaders(scope) },
    body: form,
  });
  if (!res.ok) {
    throw new Error(`Transcribe failed (${res.status})`);
  }
  return res.json();
}
