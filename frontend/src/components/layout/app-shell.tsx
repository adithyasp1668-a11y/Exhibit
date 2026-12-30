"use client";

import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { ArrowUpRight, Search, X } from "lucide-react";
import { SearchHint } from "./search-hint";
import { SidebarNav } from "./sidebar-nav";
import { TopBar } from "./top-bar";
import { destinations } from "./navigation";
import {
  LiveProvider,
  OverlayProvider,
  useLive,
  type Overlay,
} from "@/components/live/provider";
import { Account, Assistant, Inbox } from "@/components/live/overlays";
import { NewAlert } from "@/components/live/new-alert";
import { Heading, Panel } from "@/components/workspace/common";
import { Problem, StateTag } from "@/components/live/bits";
import { alertTitle, filterCases, needsPerson } from "@/lib/live/cases";
import { useReviewer } from "@/lib/live/reviewer";

function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const router = useRouter();
  const [collapsed, setCollapsed] = useState(false);
  const [overlay, setOverlay] = useState<Overlay>("search");
  const [query, setQuery] = useState("");
  const [shown, setShown] = useState(false);
  const focusSearch = useCallback((node: HTMLInputElement | null) => {
    node?.focus();
  }, []);
  const dialog = useRef<HTMLDialogElement>(null);
  const { cases, openSteps, link } = useLive();
  const reviewer = useReviewer();
  const name = reviewer?.name ?? null;
  const [who, setWho] = useState(name);
  const [replaced, setReplaced] = useState<string | null>(null);
  if (name !== who) {
    // Another tab signed in as someone else, which changes who every tab acts as.
    setReplaced(who && name ? who : null);
    setWho(name);
  }
  const open = useCallback((name: Overlay) => {
    setQuery("");
    setOverlay(name);
    if (!dialog.current?.open) dialog.current?.showModal();
    if (name === "search")
      dialog.current
        ?.querySelector<HTMLInputElement>(".search-box input")
        ?.focus();
    setShown(true);
  }, []);
  useEffect(() => {
    try {
      document.documentElement.dataset.motion =
        localStorage.getItem("exibit-motion") ?? "system";
    } catch {
      /* Storage is optional for workspace preferences. */
    }
    function shortcut(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        open("search");
      }
    }
    window.addEventListener("keydown", shortcut);
    return () => window.removeEventListener("keydown", shortcut);
  }, [open]);
  const term = query.trim().toLowerCase();
  const matches = destinations
    .filter(({ label, keywords, hint }) =>
      term
        .split(/\s+/)
        .every((word) =>
          [label, keywords, hint].join(" ").toLowerCase().includes(word),
        ),
    )
    .sort(
      (a, b) =>
        Number(b.label.toLowerCase().startsWith(term)) -
        Number(a.label.toLowerCase().startsWith(term)),
    );
  const found = query.trim()
    ? filterCases(cases ?? [], {
        query,
        state: "all",
        severity: "all",
        sort: "newest",
      }).slice(0, 6)
    : [];
  const waiting = (cases ?? []).filter(needsPerson).length;
  const exactIncident = found.find(item =>
    [item.id, item.service, item.alert_name, alertTitle(item.alert_name)]
      .some(value => value.toLowerCase() === term),
  );
  const close = () => dialog.current?.close();
  return (
    <OverlayProvider value={open}>
      <div className="workspace">
        <a className="skip-link" href="#main-content">
          Skip to content
        </a>
        <aside className={collapsed ? "rail compact" : "rail"}>
          <SidebarNav
            path={path}
            collapsed={collapsed}
            toggle={() => setCollapsed(!collapsed)}
          />
        </aside>
        <div className="work-column">
          <TopBar
            path={path}
            open={open}
            waiting={Math.max(waiting, openSteps.length)}
            reviewer={reviewer?.name ?? null}
          />
          <main id="main-content" className="work-main">
            {replaced && (
              <Problem>
                This browser was signed in as {replaced} and is now signed in as{" "}
                {name}. Changes are now saved under {name}.{" "}
                <button className="text-link" onClick={() => setReplaced(null)}>
                  OK
                </button>
              </Problem>
            )}
            {link === "offline" && cases && (
              <Problem>
                Connection lost. You’re seeing the last saved information.
              </Problem>
            )}
            {/* Settings also hold this device's own preferences. */}
            {link === "signed-out" && path !== "/settings" ? (
              <>
                <Heading
                  title="Sign in to Exhibit"
                  description="Incidents, evidence and orders are only shown to your team."
                />
                <Panel title="Your account">
                  <div className="case-body sign-in-panel">
                    <Account />
                  </div>
                </Panel>
              </>
            ) : (
              children
            )}
          </main>
        </div>
        <dialog
          className="work-dialog"
          data-overlay={overlay}
          ref={dialog}
          aria-labelledby="dialog-heading"
          onClose={() => setShown(false)}
          onClick={(event) => {
            if (event.target === dialog.current) close();
          }}
        >
          <div className="dialog-body">
            <div className="dialog-head">
              <h2 id="dialog-heading">
                {
                  {
                    search: "Search",
                    navigation: "Menu",
                    notifications: "Waiting for you",
                    profile: "Account",
                    assistant: "Ask Exhibit",
                    alert: "Report a problem",
                  }[overlay]
                }
              </h2>
              <button
                onClick={close}
                className="icon-button"
                aria-label="Close"
              >
                <X />
              </button>
            </div>
            {overlay === "navigation" && (
              <SidebarNav path={path} collapsed={false} onNavigate={close} />
            )}
            {overlay === "search" && (
              <>
                <label className="search-box">
                  <Search size={16} />
                  <input
                    ref={focusSearch}
                    value={query}
                    placeholder="Search pages, services or incidents"
                    aria-label="Search pages, services or incidents"
                    onChange={(e) => setQuery(e.target.value)}
                    onKeyDown={(e) => {
                      const target =
                        (exactIncident && `/incidents/${exactIncident.id}`) ?? matches[0]?.href ??
                        (found[0] && `/incidents/${found[0].id}`);
                      if (e.nativeEvent.isComposing) return;
                      if (e.key === "ArrowDown") {
                        e.preventDefault();
                        dialog.current
                          ?.querySelector<HTMLAnchorElement>(".command-list a")
                          ?.focus();
                      }
                      if (e.key === "Enter" && target && term) {
                        e.preventDefault();
                        close();
                        router.push(target);
                      }
                    }}
                  />
                  {!query && <SearchHint />}
                </label>
                <div
                  className="command-list"
                  onKeyDown={(event) => {
                    if (!["ArrowDown", "ArrowUp"].includes(event.key)) return;
                    event.preventDefault();
                    const links = Array.from(
                      event.currentTarget.querySelectorAll("a"),
                    );
                    const next =
                      links.indexOf(event.target as HTMLAnchorElement) +
                      (event.key === "ArrowDown" ? 1 : -1);
                    (
                      links[next] ?? dialog.current?.querySelector("input")
                    )?.focus();
                  }}
                >
                  {matches.map(({ label, href, icon: Icon, hint }) => (
                    <Link key={href} href={href} onClick={close}>
                      <Icon size={16} />
                      <span>
                        {label}
                        <small>{hint}</small>
                      </span>
                      <ArrowUpRight size={14} />
                    </Link>
                  ))}
                  {found.map((item) => (
                    <Link
                      key={item.id}
                      href={`/incidents/${item.id}`}
                      onClick={close}
                    >
                      <span>
                        {alertTitle(item.alert_name)}
                        <small>
                          {item.service} · {item.id}
                        </small>
                      </span>
                      <StateTag item={item} />
                    </Link>
                  ))}
                  {!matches.length && !found.length && (
                    <p>
                      No matches. Try “fixes”, a service name or an incident
                      number.
                    </p>
                  )}
                </div>
              </>
            )}
            {shown && overlay === "notifications" && <Inbox onDone={close} />}
            {shown && overlay === "profile" && <Account onDone={close} />}
            {shown && overlay === "assistant" && (
              <Assistant path={path} onDone={close} />
            )}
            {shown && overlay === "alert" && <NewAlert onDone={close} />}
          </div>
        </dialog>
      </div>
    </OverlayProvider>
  );
}
export function AppShell({ children }: { children: React.ReactNode }) {
  return (
    <Suspense
      fallback={
        <main className="work-main" role="status">
          Loading workspace…
        </main>
      }
    >
      <LiveProvider>
        <Shell>{children}</Shell>
      </LiveProvider>
    </Suspense>
  );
}
