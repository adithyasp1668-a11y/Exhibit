import type { StreamEnvelope, StreamEventName } from "../types/contracts";

// A new reducer is created for each selected case. Cursor advancement follows validation.
export function caseEvents(
  incidentId: string,
  deliver: (event: StreamEnvelope) => void,
  refresh: () => void,
) {
  let cursor = 0;
  return (event: StreamEventName, id: string, json: string) => {
    if (event === "reset") {
      cursor = 0;
      refresh();
      return;
    }
    const number = Number(id);
    if (!Number.isSafeInteger(number) || number < 1) {
      refresh();
      return;
    }
    if (number <= cursor) return;
    let data;
    try {
      data = JSON.parse(json);
    } catch {
      refresh();
      return;
    }
    if (
      !data ||
      data.incident_id !== incidentId ||
      !Number.isSafeInteger(data.case_version) ||
      data.case_version < 0 ||
      typeof data.occurred_at !== "string" ||
      !Number.isFinite(Date.parse(data.occurred_at)) ||
      !data.payload ||
      typeof data.payload !== "object" ||
      Array.isArray(data.payload)
    ) {
      refresh();
      return;
    }
    if (cursor && number !== cursor + 1) {
      cursor = number;
      refresh();
      return;
    }
    cursor = number;
    deliver({
      id: number,
      event,
      incident_id: incidentId,
      case_version: data.case_version,
      occurred_at: data.occurred_at,
      payload: data.payload,
    });
  };
}
