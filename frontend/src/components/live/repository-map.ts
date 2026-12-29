"use client";

import { useEffect, useRef } from "react";
import { request } from "@/lib/live/client";
import { parseServiceManifest, type ServiceManifest } from "@/lib/live/service-map";
import { useLive, useSignIn } from "./provider";

/** Draws the map of the configured GitHub repositories once, without anybody asking for it. */
export function useRepositoryMap() {
  const { config, manifest, setManifest } = useLive();
  const { reviewer } = useSignIn();
  const asked = useRef("");
  const known = Object.keys(config?.repositories ?? {}).length > 0;
  const name = reviewer?.name ?? "";
  useEffect(() => {
    if (process.env.NEXT_PUBLIC_EXHIBIT_V2 !== "1" || !known || !name || manifest || asked.current === name) return;
    asked.current = name;
    request<{ partial: boolean; services: unknown[] }>("/api/v2/github/service-map", { method: "POST" }, 60_000)
      .then((found) => {
        if (found.services.length)
          setManifest({ ...parseServiceManifest(JSON.stringify(found)), github: true, partial: found.partial });
      })
      .catch(() => {
        // The page still offers the scan, which says what went wrong.
      });
  }, [known, name, manifest, setManifest]);
}

/** The box of the map that holds a service: the backend of its repository. */
export function boxOf(service: string, manifest?: ServiceManifest, repositories?: Record<string, string>) {
  const repository = repositories?.[service];
  if (!repository || !manifest?.github) return undefined;
  const mine = manifest.services.filter((entry) => entry.repository === repository);
  return (mine.find((entry) => entry.kind === "Backend") ?? mine[0])?.id;
}
