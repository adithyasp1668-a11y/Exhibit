"use client";

import { useEffect, useRef, useState } from "react";
import ExhibitBrand from "@/components/ExhibitBrand";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { IS_MOCK_MODE, injectFault, listIncidents, submitAlert } from "@/api";
import { AlertIcon, CloseIcon, EvaluationIcon, InboxIcon } from "@/components/Icons";
import WorkspaceShortcuts from "./WorkspaceShortcuts";
import ReviewerSignIn from "@/components/ReviewerSignIn";
import { useBackend } from "@/lib/backend";

const NAV_ITEMS = [
  { href: "/incidents", label: "Incident Inbox", desc: "Alerts & case files", Icon: InboxIcon },
  { href: "/evaluation", label: "Evaluation", desc: "Accuracy & cost", Icon: EvaluationIcon },
];

const CONNECTION = {
  sample: { label: "Sample data", led: "bg-warning", title: "Built-in sample data (NEXT_PUBLIC_MOCK=1)" },
  simulated: { label: "Simulated cluster", led: "bg-warning", title: "Backend online · simulator configured" },
  cluster: { label: "Cluster mode", led: "bg-positive", title: "Backend online · Kubernetes configured" },
  offline: { label: "Backend offline", led: "bg-critical", title: "Exhibit backend is not answering" },
  loading: { label: "Connecting…", led: "bg-subtle", title: "Looking for Exhibit backend" },
};

export default function Sidebar({ children }) {
  const pathname = usePathname();
  const router = useRouter();
  const backend = useBackend();
  const { status, config, reviewer } = backend;
  const [accessOpen, setAccessOpen] = useState(false);
  const showAccess = () => {
    drawer.current?.close();
    setAccessOpen(true);
  };
  const [collapsed, setCollapsed] = useState(false);
  const drawer = useRef(null);
  const closeMenu = () => drawer.current?.close();
  const incidentId = pathname.startsWith("/incidents/") ? pathname.split("/")[2] : null;
  const current = NAV_ITEMS.find(item => item.href === pathname);

  useEffect(() => {
    const desktop = window.matchMedia("(min-width: 64rem)");
    const dismiss = () => { if (desktop.matches) closeMenu(); };
    desktop.addEventListener("change", dismiss);
    return () => desktop.removeEventListener("change", dismiss);
  }, []);
  const [demoBusy, setDemoBusy] = useState(false);

  const connection = CONNECTION[IS_MOCK_MODE ? "sample" : status === "online" ? config?.data_source : status] ?? CONNECTION.loading;
  const identity = IS_MOCK_MODE ? "Demo reviewer" : reviewer || (status !== "online" || backend.unverified ? "Unverified" : config?.reviewers_configured ? "Sign in" : "Reviews disabled");

  const handleQuickDemo = async () => {
    if (!IS_MOCK_MODE && connection !== CONNECTION.simulated) return;
    setDemoBusy(true);
    closeMenu();
    try {
      if (config?.data_source === "simulated") {
        await injectFault("S01");
        const fresh = await listIncidents();
        if (fresh[0]) {
          router.push(`/incidents/${fresh[0].id}?autorun=1`);
          return;
        }
      }
      const created = await submitAlert({
        alert_name: "FrontendHighLatency",
        service: "frontend",
        metric: "http_request_duration_p95_ms",
        threshold: "> 250ms for 2m",
        observed_value: "892ms",
        severity: "critical",
        summary: "Storefront pages loading slowly (demo incident)",
        firing_time: new Date().toISOString(),
      });
      router.push(`/incidents/${created.id}?autorun=1`);
    } catch {
      router.push("/incidents");
    } finally {
      setDemoBusy(false);
    }
  };

  const navContent = (
    <div className="flex flex-col min-h-full p-4 gap-6">
      {/* Brand Header */}
      <div className="flex items-center justify-between gap-2 pb-4 border-b border-line">
        <Link href="/" onClick={closeMenu} className="flex items-center gap-3 min-w-0">
          <ExhibitBrand />
        </Link>

        <button
          type="button"
          onClick={closeMenu}
          className="ex-btn min-h-11 min-w-11 rounded-md lg:hidden!"
          aria-label="Close sidebar"
        >
          <CloseIcon className="w-4 h-4" />
        </button>
      </div>

      {/* Section 1: Workspace Navigation */}
      <div className="space-y-1.5">
        <div className="px-2 text-label font-mono uppercase tracking-wider text-subtle">
          Workspace
        </div>
        <nav className="space-y-1.5" aria-label="Primary">
          {NAV_ITEMS.map((item) => {
            const active = pathname === item.href || pathname.startsWith(item.href + "/");
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={closeMenu}
                aria-current={pathname === item.href ? "page" : active ? "location" : undefined}
                className={`flex items-center gap-3 px-3 py-2.5 rounded-xl text-xs transition-colors ${
                  active
                    ? "bg-accent/12 text-foreground border border-accent/30"
                    : "text-muted hover:text-foreground hover:bg-raised border border-transparent"
                }`}
              >
                <item.Icon className="w-4 h-4 shrink-0" />
                <div className="min-w-0">
                  <div className="text-sm font-semibold leading-tight">{item.label}</div>
                  <div className="text-label text-subtle truncate">{item.desc}</div>
                </div>
              </Link>
            );
          })}
        </nav>
      </div>

      {/* Section 2: Quick Actions */}
      <div className="space-y-2">
        <div className="px-2 text-label font-mono uppercase tracking-wider text-subtle">
          Quick Actions
        </div>
        <div className="space-y-2">
          <Link
            href="/incidents?new=1"
            onClick={closeMenu}
            className="ex-btn ex-btn-primary w-full min-h-11 px-3 py-2 rounded-lg text-sm font-semibold justify-start"
          >
            <AlertIcon className="w-4 h-4 shrink-0" />
            <span>Submit New Alert</span>
          </Link>
          <button
            type="button"
            title="Available with sample data or a configured simulator"
            disabled={demoBusy || (!IS_MOCK_MODE && connection !== CONNECTION.simulated)}
            onClick={handleQuickDemo}
            className="ex-btn w-full min-h-11 px-3 py-2 rounded-lg text-sm font-medium justify-start"
          >
            <span>▶</span>
            <span>{demoBusy ? "Launching…" : "Simulate Incident"}</span>
          </button>
        </div>
      </div>

      {/* Section 3: System & Reviewer Access (pinned bottom) */}
      <div className="mt-auto space-y-2.5 pt-4 border-t border-line">
        <div className="px-1 text-label font-mono uppercase tracking-wider text-subtle">
          System &amp; Access
        </div>
        <div
          role="status"
          aria-label={connection.label}
          title={connection.title}
          className="ex-well rounded-lg px-3 py-2 flex items-center gap-2.5 text-xs"
        >
          <span className={`ex-led shrink-0 ${connection.led}`} />
          <div className="min-w-0">
            <div className="font-mono text-caption text-foreground truncate">{connection.label}</div>
            <div className="text-label text-subtle truncate">{identity}</div>
          </div>
        </div>
        <button className="ex-btn w-full min-h-11 rounded-lg text-sm" onClick={showAccess} aria-haspopup="dialog">
          Environment &amp; access
        </button>
      </div>
    </div>
  );

  return (
    <>
      <a href="#workspace" className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:bg-surface focus:p-3">
        Skip to workspace
      </a>
      <aside id="desktop-navigation" aria-label="Workspace navigation"
        className={`hidden ${collapsed ? "" : "lg:block"} w-64 shrink-0 bg-surface border-r border-line sticky top-0 h-dvh overflow-y-auto`}>
        {navContent}
      </aside>
      <dialog ref={drawer} aria-label="Workspace menu"
        className="ex-drawer mr-auto! ml-0! w-80! max-w-[94vw]! border-r border-line"
        onClick={event => { if (event.target === event.currentTarget) closeMenu(); }}>
        {navContent}
      </dialog>
      {accessOpen && <ReviewerSignIn backend={backend} connection={connection} onDismiss={() => setAccessOpen(false)} />}
      <div className="flex-1 min-w-0">
        <header className="flex items-center gap-1.5 sm:gap-3 border-b border-line bg-surface/70 px-2 sm:px-6 min-h-15">
          <button type="button" aria-controls="desktop-navigation" aria-expanded={!collapsed}
            aria-label={collapsed ? "Show sidebar" : "Hide sidebar"}
            title={collapsed ? "Show sidebar" : "Hide sidebar"}
            className="ex-btn hidden! lg:flex! size-9 rounded-lg"
            onClick={() => setCollapsed(value => !value)}>
            <svg width="18" height="18" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
              <rect x="2" y="3" width="16" height="14" rx="3" />
              <path d="M8 3v14" />
            </svg>
          </button>
          <button type="button" aria-label="Open menu" aria-haspopup="dialog"
            className="ex-btn lg:hidden! size-11 rounded-lg" onClick={() => drawer.current.showModal()}>
            <svg width="18" height="18" viewBox="0 0 20 20" stroke="currentColor" strokeWidth="1.6" aria-hidden="true">
              <path d="M2 5h16M2 10h16M2 15h16" />
            </svg>
          </button>
          <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-2 text-sm">
            <Link href={incidentId ? "/incidents" : "/"} className="text-muted hover:text-foreground shrink-0">
              {incidentId ? "Inbox" : "Exhibit"}
            </Link>
            <span className="text-subtle" aria-hidden="true">/</span>
            <span aria-current="page" className="truncate font-medium">{incidentId || current?.label}</span>
          </nav>
          <WorkspaceShortcuts />
          <button onClick={showAccess} aria-haspopup="dialog" title="Environment and access" className="ex-btn min-h-11 shrink-0 rounded-lg px-2 text-xs">
            <span className={`ex-led ${connection.led}`} aria-hidden="true" />
            <span className="hidden sm:inline">{connection.label}</span>
            <span className="sm:hidden">{IS_MOCK_MODE ? "Sample" : connection.label}</span>
            <span className="hidden sm:inline truncate max-w-36 border-l border-line pl-2 text-ice">{identity}</span>
            <span aria-hidden="true">⌄</span>
          </button>
        </header>
        <main id="workspace" tabIndex={-1} className="ex-workspace focus:outline-none">{children}</main>
      </div>
    </>
  );
}
