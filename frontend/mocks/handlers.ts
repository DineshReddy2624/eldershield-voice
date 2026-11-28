import { http, HttpResponse } from "msw";
import type {
  Contact,
  Elder,
  Incident,
  LanguageCode,
  Schedule,
  VoiceInterpretResponse,
} from "@/lib/api-types";
import {
  mockAckTokens,
  mockContacts,
  mockElder,
  mockIncidents,
  mockSchedules,
} from "./data";

// In-memory mutable mock state for Phase 0/1 testing
let elder: Elder = { ...mockElder };
let contacts: Contact[] = [...mockContacts];
let schedules: Schedule[] = [...mockSchedules];
let incidents: Incident[] = structuredClone(mockIncidents);

function addIncidentEvent(
  incidentId: string,
  type: Incident["events"][number]["type"],
  message: string,
  contactName?: string
) {
  const target = incidents.find((item) => item.id === incidentId);
  if (!target) return;
  target.events.push({
    id: `ev-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
    type,
    message,
    contact_name: contactName,
    timestamp: new Date().toISOString(),
  });
}

export const handlers = [
  http.post("*/elders", async ({ request }) => {
    const body = (await request.json()) as Partial<Elder>;
    elder = {
      ...elder,
      name: body.name ?? elder.name,
      language: body.language ?? elder.language,
      sharing_enabled: body.sharing_enabled ?? elder.sharing_enabled,
    };
    return HttpResponse.json(elder, { status: 201 });
  }),

  http.post("*/elders/:id/contacts", async ({ request }) => {
    const body = (await request.json()) as { contacts?: Contact[] };
    if (Array.isArray(body.contacts)) {
      contacts = body.contacts;
    }
    return HttpResponse.json({ contacts });
  }),

  http.post("*/elders/:id/schedules", async ({ request }) => {
    const body = (await request.json()) as Partial<Schedule>;
    const created: Schedule = {
      id: `sched-${Date.now()}`,
      elder_id: elder.id,
      type: body.type ?? "medicine",
      label: body.label ?? "Medicine Reminder",
      time_of_day: body.time_of_day ?? "09:00",
      status: "pending",
    };
    schedules = [...schedules, created];
    return HttpResponse.json(created, { status: 201 });
  }),

  http.post("*/pair", async ({ request }) => {
    const body = (await request.json()) as { code?: string };
    return HttpResponse.json({
      paired: Boolean(body.code),
      elder,
      contacts,
    });
  }),

  http.post("*/sos", async ({ request }) => {
    const body = (await request.json().catch(() => ({}))) as { fast_demo?: boolean };
    const escalateDelayMs = body.fast_demo ? 2000 : 4000;
    const now = new Date().toISOString();
    const firstContact = contacts[0]?.name ?? "Contact 1";
    const secondContact = contacts[1]?.name ?? "Contact 2";

    const created: Incident = {
      id: `inc-${Date.now()}`,
      elder_id: elder.id,
      status: "active",
      created_at: now,
      events: [
        {
          id: `ev-${Date.now()}-1`,
          type: "sos_raised",
          message: `SOS raised by ${elder.name}`,
          timestamp: now,
        },
        {
          id: `ev-${Date.now()}-2`,
          type: "contact_alerted",
          message: `Contact 1 alerted: ${firstContact}`,
          contact_name: firstContact,
          timestamp: now,
        },
      ],
    };

    incidents = [created, ...incidents];

    // Simulated escalation from Contact 1 to Contact 2
    setTimeout(() => {
      const current = incidents.find((i) => i.id === created.id);
      if (!current || current.status !== "active") return;
      addIncidentEvent(current.id, "no_response", `No response from ${firstContact}`, firstContact);
      addIncidentEvent(
        current.id,
        "contact_alerted",
        `Contact 2 alerted: ${secondContact}`,
        secondContact
      );
    }, escalateDelayMs);

    return HttpResponse.json(created, { status: 201 });
  }),

  http.post("*/dev/reset", () => {
    elder = { ...mockElder };
    contacts = [...mockContacts];
    schedules = [...mockSchedules];
    incidents = structuredClone(mockIncidents);
    return HttpResponse.json({ ok: true });
  }),

  http.post("*/sos/:id/cancel", async ({ params }) => {
    const id = String(params.id);
    const target = incidents.find((i) => i.id === id);
    if (target) {
      target.status = "cancelled";
      addIncidentEvent(id, "cancelled", "Cancelled by elder");
    }
    return HttpResponse.json({ ok: true, id, status: "cancelled" });
  }),

  http.post("*/incidents/:id/respond", async ({ params, request }) => {
    const id = String(params.id);
    const body = (await request.json().catch(() => ({}))) as { contact_name?: string };
    const responder = body.contact_name ?? contacts[0]?.name ?? "Family Member";
    const target = incidents.find((i) => i.id === id);
    if (target) {
      target.status = "acknowledged";
      target.acknowledged_by = responder;
      addIncidentEvent(id, "acknowledged", `Acknowledged by ${responder}`, responder);
    }
    return HttpResponse.json({ ok: true, incident: target });
  }),

  http.post("*/voice/interpret", async () => {
    const reply: VoiceInterpretResponse = {
      intent: "SOS",
      confidence: 0.92,
      reply_text: "Sending help to your family now.",
      reply_audio: null,
      language: elder.language,
    };
    return HttpResponse.json(reply);
  }),

  http.post("*/voice/language", async ({ request }) => {
    const body = (await request.json()) as { language?: LanguageCode };
    if (body.language) {
      elder.language = body.language;
    }
    return HttpResponse.json({ language: elder.language });
  }),

  http.get("*/ack/:token", ({ params }) => {
    const token = String(params.token);
    const details = mockAckTokens[token] ?? {
      token,
      incident_id: incidents[0]?.id ?? "inc-101",
      elder_name: elder.name,
      contact_name: contacts[0]?.name ?? "Family Member",
      status: incidents[0]?.status ?? "active",
      acknowledged_by: incidents[0]?.acknowledged_by,
    };
    return HttpResponse.json(details);
  }),

  http.get("*/elders/:id/incidents", () => {
    return HttpResponse.json({
      elder,
      contacts,
      schedules,
      incidents,
    });
  }),

  http.get("*/stream/:elder_id", () => {
    const encoder = new TextEncoder();
    const stream = new ReadableStream({
      start(controller) {
        const payload = JSON.stringify({ incidents, schedules });
        controller.enqueue(encoder.encode(`data: ${payload}\n\n`));
        const timer = setInterval(() => {
          const nextPayload = JSON.stringify({ incidents, schedules });
          controller.enqueue(encoder.encode(`data: ${nextPayload}\n\n`));
        }, 2000);
        return () => clearInterval(timer);
      },
    });
    return new HttpResponse(stream, {
      headers: {
        "Content-Type": "text/event-stream",
        "Cache-Control": "no-cache",
      },
    });
  }),
];
