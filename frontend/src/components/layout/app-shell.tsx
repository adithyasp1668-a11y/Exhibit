"use client";

import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { ArrowUpRight, Search, X } from "lucide-react";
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
  const dialog = useRef<HTMLDialogElement>(null);
  const { cases, openSteps, link } = useLive();
  const reviewer = useReviewer();
  const open = useCallback((name: Overlay) => {
    setQuery("");
    setOverlay(name);
    if (!dialog.current?.open) dialog.current?.showModal();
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
  const matches = destinations.filter((item) =>
    item.label.toLowerCase().includes(query.trim().toLowerCase()),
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
            {link === "offline" && cases && (
              <Problem>
                The backend stopped answering. You are looking at the last data it
                sent.
              </Problem>
            )}
            {children}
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
                    assistant: "Ask Exibit",
                    alert: "Report a problem",
                  }[overlay]
                }
              </h2>
              <button onClick={close} className="icon-button" aria-label="Close">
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
                    ref={(node) => {
                      node?.focus();
                    }}
                    value={query}
                    placeholder="Find an incident or a page"
                    aria-label="Find an incident or a page"
                    onChange={(e) => setQuery(e.target.value)}
                    onKeyDown={(e) => {
                      const target =
                        matches[0]?.href ??
                        (found[0] && `/incidents/${found[0].id}`);
                      if (e.key === "Enter" && target) {
                        close();
                        router.push(target);
                      }
                    }}
                  />
                </label>
                <div className="command-list">
                  {matches.map(({ label, href, icon: Icon }) => (
                    <Link key={href} href={href} onClick={close}>
                      <Icon size={16} />
                      {label}
                      <ArrowUpRight size={14} />
                    </Link>
                  ))}
                  {found.map((item) => (
                    <Link
                      key={item.id}
                      href={`/incidents/${item.id}`}
                      onClick={close}
                    >
                      {alertTitle(item.alert_name)}
                      <StateTag item={item} />
                    </Link>
                  ))}
                  {!matches.length && !found.length && <p>Nothing matches.</p>}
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
