/**
 * Generated/stubbed OpenAPI types for ElderShield Voice.
 * Run `npm run gen:types` once FastAPI is running at /openapi.json.
 */

export type LanguageCode = "te" | "hi" | "ta" | "en";

export type VoiceIntent = "SOS" | "TAKEN" | "LATER" | "SAFE" | "CANCEL" | "UNKNOWN";

export type IncidentStatus =
  | "countdown"
  | "active"
  | "acknowledged"
  | "cancelled"
  | "failed";

export interface Elder {
  id: string;
  name: string;
  language: LanguageCode;
  pairing_code?: string;
  sharing_enabled: boolean;
}

export interface Contact {
  id: string;
  elder_id: string;
  name: string;
  phone: string;
  priority: number;
}

export interface Schedule {
  id: string;
  elder_id: string;
  type: "medicine" | "checkin";
  label: string;
  time_of_day: string;
  status: "pending" | "taken" | "later" | "safe";
  delivery_status?: string;
  response_method?: string | null;
  retry_count?: number | null;
  deferred_until?: string | null;
  responded_at?: string | null;
}

export interface IncidentEvent {
  id: string;
  type:
    | "sos_raised"
    | "contact_alerted"
    | "no_response"
    | "acknowledged"
    | "cancelled"
    | "failed";
  message: string;
  contact_name?: string;
  timestamp: string;
}

export interface Incident {
  id: string;
  elder_id: string;
  status: IncidentStatus;
  created_at: string;
  acknowledged_by?: string;
  events: IncidentEvent[];
}

export interface VoiceInterpretResponse {
  intent: VoiceIntent;
  confidence: number;
  reply_text: string;
  reply_audio: string | null;
  language: LanguageCode;
}

export interface AckDetails {
  token: string;
  incident_id: string;
  elder_name: string;
  contact_name: string;
  status: IncidentStatus;
  acknowledged_by?: string;
}
