"use client";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { api, ApiError, followCase, restoreSession } from "@/lib/live/client";
import { mergeSteps, stepsForPeople } from "@/lib/live/cases";
import type { ServiceManifest } from "@/lib/live/service-map";
import { getReviewer, useReviewer } from "@/lib/live/reviewer";
import type { Case, Config, OpenStep, Step } from "@/lib/live/types";

interface Live {
  /** "connecting" until the first answer, then what the last one said. */
  link: "connecting" | "online" | "offline" | "signed-out";
  /** False when the backend has nobody set up who could sign in. */
  canSignIn: boolean;
  config: Config | null;
  manifest?: ServiceManifest;
  setManifest: (manifest?: ServiceManifest) => void;
  compareTraces: boolean;
  setCompareTraces: (enabled: boolean) => void;
  /** Newest first. Null until they have loaded once. */
  cases: Case[] | null;
  /** Steps that ended without a clear result and need a person. */
  openSteps: OpenStep[];
  refresh: () => Promise<void>;
  /** Puts one changed case into the list without waiting for the next refresh. */
  put: (item: Case) => void;
  reload: (id: string) => Promise<Case>;
}
const LiveContext = createContext<Live | null>(null);

const SLOW = 10_000;
const FAST = 2_500;

export function LiveProvider({ children }: { children: ReactNode }) {
  const [link, setLink] = useState<Live["link"]>("connecting");
  const [canSignIn, setCanSignIn] = useState(true);
  const [config, setConfig] = useState<Config | null>(null);
  const [cases, setCases] = useState<Case[] | null>(null);
  const [openSteps, setOpenSteps] = useState<OpenStep[]>([]);
  // A list requested before a change must not overwrite that change.
  const changes = useRef(0);
  const loaded = useRef(false);
  const signedOut = useRef(true);
  const reviewer = useReviewer();
  const name = reviewer?.name;
  const [localMap, setLocalMap] = useState<{
    owner: typeof reviewer;
    manifest: ServiceManifest;
    compare: boolean;
  }>();
  const active = localMap?.owner === reviewer ? localMap : undefined;
  const manifest = active?.manifest;
  const compareTraces = active?.compare ?? false;
  const setManifest = useCallback((next?: ServiceManifest) => {
    setLocalMap(reviewer && next ? { owner: reviewer, manifest: next, compare: false } : undefined);
  }, [reviewer]);
  const setCompareTraces = useCallback((compare: boolean) => {
    setLocalMap((previous) => previous && { ...previous, compare });
  }, []);

  const put = useCallback((item: Case) => {
    changes.current++;
    setCases((list) => {
      if (!list) return [item];
      return list.some((other) => other.id === item.id)
        ? list.map((other) => (other.id === item.id ? item : other))
        : [item, ...list];
    });
  }, []);
  const reload = useCallback(
    async (id: string) => {
      const before = changes.current;
      const item = await api.case(id);
      if (before === changes.current) put(item);
      return item;
    },
    [put],
  );
  const refresh = useCallback(async () => {
    const before = changes.current;
    const who = getReviewer()?.name;
    try {
      const [settings, list, open] = await Promise.all([
        api.config(),
        api.cases(),
        api.openSteps(),
      ]);
      // An answer for someone who has signed out since must not reappear.
      if (getReviewer()?.name !== who) return;
      loaded.current = true;
      signedOut.current = false;
      setLink("online");
      setConfig(settings);
      setOpenSteps(stepsForPeople(open, list));
      if (before === changes.current) setCases(list);
    } catch (error) {
      if (!(error instanceof ApiError)) throw error;
      // The backend answers 503 when nobody is set up to sign in.
      if (error.status !== 401 && (error.status !== 503 || getReviewer()))
        return setLink("offline");
      signedOut.current = true;
      setCanSignIn(error.status === 401);
      setLink("signed-out");
      setConfig(null);
      setCases(null);
      setOpenSteps([]);
    }
  }, []);

  const busy = cases?.some(
      (item) =>
        item.status === "investigating" ||
        item.automation?.status === "working",
    ) ?? false;
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    let stopped = false;
    async function tick() {
      // Someone may have signed in since, here before a reload or in another tab.
      if (signedOut.current) await restoreSession().catch(() => undefined);
      if (stopped) return;
      // A page in the background waits, once it has something to show.
      if (!document.hidden || !loaded.current) await refresh();
      if (!stopped && !signedOut.current)
        timer = setTimeout(tick, busy ? FAST : SLOW);
    }
    void tick();
    const wake = () => {
      if (document.hidden) return;
      clearTimeout(timer);
      void tick();
    };
    document.addEventListener("visibilitychange", wake);
    return () => {
      stopped = true;
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", wake);
    };
  }, [busy, name, refresh]);

  const value = useMemo(
    () => ({ link, canSignIn, config, cases, openSteps, refresh, put, reload, manifest, setManifest, compareTraces, setCompareTraces }),
    [link, canSignIn, config, cases, openSteps, refresh, put, reload, manifest, setManifest, compareTraces, setCompareTraces],
  );
  return <LiveContext.Provider value={value}>{children}</LiveContext.Provider>;
}

export function useLive() {
  const live = useContext(LiveContext);
  if (!live) throw new Error("useLive needs a LiveProvider above it");
  return live;
}

/**
 * One case. `missing` is set when the backend has no case with this ID.
 * While it is being investigated, `steps` grows as each step happens.
 */
export function useCase(id: string) {
  const { cases, reload } = useLive();
  const reviewer = useReviewer()?.name;
  const [failure, setFailure] = useState<{ id: string; status: number; message: string }>();
  const [liveSteps, setLiveSteps] = useState<Step[]>([]);
  const item = cases?.find((other) => other.id === id);
  const running = item?.status === "investigating";

  useEffect(() => {
    let active = true;
    reload(id).then(
      () => active && setFailure(undefined),
      (error: ApiError) => active && setFailure({ id, status: error.status, message: error.message }),
    );
    return () => {
      active = false;
    };
  }, [id, reload, reviewer]);

  useEffect(() => {
    if (!running) return;
    // If this connection drops, the regular refresh still brings the steps in.
    return followCase(id, {
      open: () => setLiveSteps([]),
      event: (event) => {
        if (event.type === "complete" || event.type === "error")
          reload(id).catch(() => undefined);
        else setLiveSteps((steps) => mergeSteps(steps, [event]));
      },
    });
  }, [id, running, reload]);

  const saved = item?.tool_log;
  const steps = useMemo(
    () => (running ? mergeSteps(saved ?? [], liveSteps) : (saved ?? [])),
    [running, saved, liveSteps],
  );
  const problem = failure?.id === id ? failure : undefined;
  return { item, steps, missing: problem?.status === 404, problem };
}

/** Runs one request at a time and keeps its error for the screen. */
export function useAction() {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState("");
  // A second click can arrive before the button is drawn as disabled.
  const running = useRef(false);
  const run = useCallback(
    async (name: string, work: () => Promise<unknown>): Promise<boolean> => {
      if (running.current) return false;
      running.current = true;
      setBusy(name);
      setError("");
      try {
        await work();
        return true;
      } catch (reason) {
        setError(
          reason instanceof Error ? reason.message : "Something went wrong.",
        );
        return false;
      } finally {
        running.current = false;
        setBusy(null);
      }
    },
    [],
  );
  return { busy, error, run, setError };
}

/** Loads something once, and again whenever `key` changes. */
export function useLoad<T>(key: string | null, load: () => Promise<T>) {
  const [state, setState] = useState<{
    key: string;
    data?: T;
    /** What was read before a refresh failed. Say so when you show it. */
    last?: T;
    error?: string;
  }>();
  const [again, setAgain] = useState(0);
  const latest = useRef(load);
  useEffect(() => {
    latest.current = load;
  });
  useEffect(() => {
    if (key === null) return;
    let active = true;
    latest.current().then(
      (data) => active && setState({ key, data }),
      (error: Error) =>
        active &&
        setState((last) => ({
          key,
          last: last?.key === key ? (last.data ?? last.last) : undefined,
          error: error.message,
        })),
    );
    return () => {
      active = false;
    };
  }, [key, again]);
  const current = state?.key === key ? state : undefined;
  return {
    data: current?.data,
    last: current?.last,
    error: current?.error,
    loading: key !== null && !current,
    reload: useCallback(() => setAgain((count) => count + 1), []),
  };
}

export type Overlay =
  "search" | "navigation" | "notifications" | "profile" | "assistant" | "alert";
const OverlayContext = createContext<(name: Overlay) => void>(() => undefined);
export const OverlayProvider = OverlayContext.Provider;
export const useOverlay = () => useContext(OverlayContext);

/** The signed-in reviewer, and a way to open the sign-in box. */
export function useSignIn() {
  const reviewer = useReviewer();
  const open = useOverlay();
  return { reviewer, signIn: () => open("profile") };
}
