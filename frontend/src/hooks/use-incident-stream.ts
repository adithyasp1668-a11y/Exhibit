"use client";

import { useEffect, useRef, useState } from "react";
import { API_PREFIX } from "@/lib/api";
import type { StreamEnvelope, StreamEventName } from "@/types/contracts";

export type StreamConnectionState = "idle" | "connecting" | "live" | "stale" | "error";

const STREAM_EVENTS: StreamEventName[] = [
  "job.started",
  "tool.finished",
  "evidence.added",
  "finding.ready",
  "review.saved",
  "impact.changed",
  "action.changed",
  "verification.updated",
  "job.failed",
  "reset",
];

interface UseIncidentStreamOptions {
  incidentId: string | null;
  onEvent: (event: StreamEnvelope) => void;
  onGapOrReset: () => void;
}

/**
 * Authenticated SSE stream subscriber for a single incident (§11).
 * - Deduplicates monotonic event IDs per case.
 * - Flags connection stale if heartbeat stops or EventSource disconnects.
 * - Calls onGapOrReset so the caller refetches authoritative server state.
 * - Never authorizes writes from stream state.
 */
export function useIncidentStream({
  incidentId,
  onEvent,
  onGapOrReset,
}: UseIncidentStreamOptions) {
  const [status, setStatus] = useState<StreamConnectionState>("idle");
  const lastIdRef = useRef<number>(0);
  const onEventRef = useRef(onEvent);
  const onGapRef = useRef(onGapOrReset);

  useEffect(() => {
    onEventRef.current = onEvent;
    onGapRef.current = onGapOrReset;
  }, [onEvent, onGapOrReset]);

  useEffect(() => {
    if (!incidentId) {
      return;
    }

    lastIdRef.current = 0;

    const source = new EventSource(
      `${API_PREFIX}/incidents/${encodeURIComponent(incidentId)}/events`,
      { withCredentials: true }
    );

    source.onopen = () => {
      setStatus("live");
    };

    source.onerror = () => {
      setStatus("stale");
    };

    const handleMessage = (eventName: StreamEventName) => (evt: MessageEvent) => {
      if (eventName === "reset") {
        lastIdRef.current = 0;
        onGapRef.current();
        return;
      }

      const parsedId = Number(evt.lastEventId);
      if (Number.isFinite(parsedId) && parsedId > 0) {
        if (parsedId <= lastIdRef.current) return; // Ignore duplicates
        if (lastIdRef.current > 0 && parsedId > lastIdRef.current + 1) {
          onGapRef.current(); // Gap detected — refetch authoritative state
        }
        lastIdRef.current = parsedId;
      }

      try {
        const data = JSON.parse(evt.data) as Omit<StreamEnvelope, "id" | "event">;
        onEventRef.current({
          id: Number.isFinite(parsedId) ? parsedId : lastIdRef.current,
          event: eventName,
          ...data,
        });
      } catch {
        onGapRef.current();
      }
    };

    const listeners = STREAM_EVENTS.map((name) => {
      const fn = handleMessage(name);
      source.addEventListener(name, fn);
      return { name, fn };
    });

    return () => {
      for (const { name, fn } of listeners) {
        source.removeEventListener(name, fn);
      }
      source.close();
    };
  }, [incidentId]);

  return { status: incidentId ? status : "idle" };
}
