"use client";

import { useEffect, useRef, useState } from "react";
import { caseEvents } from "@/lib/case-events";
import { openIncidentStream } from "@/lib/api";
import type { StreamEnvelope, StreamEventName } from "@/types/contracts";

export type StreamConnectionState =
  "idle" | "connecting" | "live" | "stale" | "error";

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
 * - Flags transport interruption, bounds fallback reads and refreshes on reconnect.
 * - Calls onGapOrReset so the caller refetches authoritative server state.
 * - Never authorizes writes from stream state.
 */
export function useIncidentStream({
  incidentId,
  onEvent,
  onGapOrReset,
}: UseIncidentStreamOptions) {
  const [status, setStatus] = useState<StreamConnectionState>("idle");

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

    const source = openIncidentStream(incidentId);
    let fallback: ReturnType<typeof setInterval> | undefined;
    let interrupted = false;
    let polls = 0;
    const clearFallback = () => {
      clearInterval(fallback);
      fallback = undefined;
    };
    source.onopen = () => {
      clearFallback();
      if (interrupted) onGapRef.current();
      interrupted = false;
      polls = 0;
      setStatus("live");
    };
    source.onerror = () => {
      interrupted = true;
      setStatus("stale");
      if (!fallback && polls < 4)
        fallback = setInterval(() => {
          onGapRef.current();
          if (++polls >= 4) clearFallback();
        }, 15000);
    };
    const receive = caseEvents(
      incidentId,
      (event) => onEventRef.current(event),
      () => onGapRef.current(),
    );
    const handleMessage = (name: StreamEventName) => (evt: MessageEvent) =>
      receive(name, evt.lastEventId, evt.data);

    const listeners = STREAM_EVENTS.map((name) => {
      const fn = handleMessage(name);
      source.addEventListener(name, fn);
      return { name, fn };
    });

    return () => {
      for (const { name, fn } of listeners) {
        source.removeEventListener(name, fn);
      }
      clearFallback();
      source.close();
    };
  }, [incidentId]);

  return { status: incidentId ? status : "idle" };
}
