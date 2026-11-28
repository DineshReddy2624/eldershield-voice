import type { AckDetails, Contact, Elder, Incident, Schedule } from "@/lib/api-types";

export const mockElder: Elder = {
  id: "elder-1",
  name: "Lakshmi Devi",
  language: "te",
  pairing_code: "482910",
  sharing_enabled: true,
};

export const mockContacts: Contact[] = [
  { id: "c-1", elder_id: "elder-1", name: "Ravi (Son)", phone: "+919876543210", priority: 1 },
  { id: "c-2", elder_id: "elder-1", name: "Anitha (Daughter)", phone: "+919876543211", priority: 2 },
  { id: "c-3", elder_id: "elder-1", name: "Suresh (Nephew)", phone: "+919876543212", priority: 3 },
];

export const mockSchedules: Schedule[] = [
  {
    id: "sched-1",
    elder_id: "elder-1",
    type: "medicine",
    label: "Morning Blood Pressure Tablet",
    time_of_day: "08:30",
    status: "pending",
  },
  {
    id: "sched-2",
    elder_id: "elder-1",
    type: "checkin",
    label: "Afternoon Safety Check-in",
    time_of_day: "14:00",
    status: "pending",
  },
];

export const mockIncidents: Incident[] = [
  {
    id: "inc-101",
    elder_id: "elder-1",
    status: "acknowledged",
    created_at: new Date(Date.now() - 3600_000).toISOString(),
    acknowledged_by: "Ravi (Son)",
    events: [
      {
        id: "ev-1",
        type: "sos_raised",
        message: "SOS raised by Lakshmi Devi",
        timestamp: new Date(Date.now() - 3600_000).toISOString(),
      },
      {
        id: "ev-2",
        type: "contact_alerted",
        message: "Contact 1 alerted: Ravi (Son)",
        contact_name: "Ravi (Son)",
        timestamp: new Date(Date.now() - 3595_000).toISOString(),
      },
      {
        id: "ev-3",
        type: "acknowledged",
        message: "Acknowledged by Ravi (Son)",
        contact_name: "Ravi (Son)",
        timestamp: new Date(Date.now() - 3540_000).toISOString(),
      },
    ],
  },
];

export const mockAckTokens: Record<string, AckDetails> = {
  "demo-token": {
    token: "demo-token",
    incident_id: "inc-101",
    elder_name: "Lakshmi Devi",
    contact_name: "Ravi (Son)",
    status: "active",
  },
};
