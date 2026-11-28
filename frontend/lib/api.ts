import type {
  AckDetails,
  Contact,
  Elder,
  Incident,
  LanguageCode,
  Schedule,
  VoiceInterpretResponse,
} from "./api-types";

export const USE_MOCKS = process.env.NEXT_PUBLIC_USE_MOCKS === "true";

export const API_BASE = USE_MOCKS
  ? ""
  : (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });

  if (!res.ok) {
    throw new Error(`API error ${res.status}: ${path}`);
  }

  return (await res.json()) as T;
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

export function createElder(payload: {
  name: string;
  language: LanguageCode;
  sharing_enabled?: boolean;
}) {
  return apiFetch<Elder>("/elders", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function saveElderContacts(elderId: string, contacts: Omit<Contact, "id" | "elder_id">[]) {
  return apiFetch<{ contacts: Contact[] }>(`/elders/${elderId}/contacts`, {
    method: "POST",
    body: JSON.stringify({ contacts }),
  });
}

export function createElderSchedule(
  elderId: string,
  payload: { type: "medicine" | "checkin"; label: string; time_of_day: string }
) {
  return apiFetch<Schedule>(`/elders/${elderId}/schedules`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function pairElderDevice(code: string) {
  return apiFetch<PairResponse>("/pair", {
    method: "POST",
    body: JSON.stringify({ code }),
  });
}

export function fetchElderIncidents(elderId: string) {
  return apiFetch<ElderIncidentsResponse>(`/elders/${elderId}/incidents`);
}

export function triggerSos(elderId: string, fastDemo = false) {
  return apiFetch<Incident>("/sos", {
    method: "POST",
    body: JSON.stringify({ elder_id: elderId, fast_demo: fastDemo }),
  });
}

export function resetDemoState() {
  return apiFetch<{ ok: boolean }>("/dev/reset", {
    method: "POST",
    body: JSON.stringify({}),
  });
}

export function cancelSos(incidentId: string) {
  return apiFetch<{ ok: boolean }>(`/sos/${incidentId}/cancel`, {
    method: "POST",
    body: JSON.stringify({}),
  });
}

export async function interpretVoice(
  audio: Blob,
  mimeType: string,
  language: LanguageCode
): Promise<VoiceInterpretResponse> {
  const form = new FormData();
  form.append("audio", audio, "voice-clip");
  form.append("mime_type", mimeType);
  form.append("language", language);

  const res = await fetch(`${API_BASE}/voice/interpret`, {
    method: "POST",
    body: form,
  });
  if (!res.ok) {
    throw new Error(`Voice interpret error ${res.status}`);
  }
  return (await res.json()) as VoiceInterpretResponse;
}

export function setElderLanguage(elderId: string, language: LanguageCode) {
  return apiFetch<{ language: LanguageCode }>("/voice/language", {
    method: "POST",
    body: JSON.stringify({ elder_id: elderId, language }),
  });
}

export function fetchAckDetails(token: string) {
  return apiFetch<AckDetails>(`/ack/${token}`);
}

export function respondToIncident(incidentId: string, contactName: string) {
  return apiFetch<{ ok: boolean; incident: Incident }>(
    `/incidents/${incidentId}/respond`,
    {
      method: "POST",
      body: JSON.stringify({ contact_name: contactName }),
    }
  );
}
