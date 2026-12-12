"use client";

import { useState } from "react";
import Image from "next/image";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { IS_MOCK_MODE, injectFault, listIncidents, submitAlert } from "@/api";
import { AlertIcon, CloseIcon, EvaluationIcon, InboxIcon } from "@/components/Icons";
import ReviewerSignIn from "@/components/ReviewerSignIn";
import { useBackend } from "@/lib/backend";

const NAV_ITEMS = [
  { href: "/", label: "Incident Inbox", desc: "Alerts & case files", Icon: InboxIcon },
  { href: "/evaluation", label: "Evaluation", desc: "Accuracy & cost", Icon: EvaluationIcon },
];

const CONNECTION = {
  sample: { label: "Sample data", led: "bg-[#f59e0b]", title: "Built-in sample data (NEXT_PUBLIC_MOCK=1)" },
  simulated: { label: "Simulated cluster", led: "bg-[#f59e0b]", title: "Real backend + Gemini + local simulator" },
  cluster: { label: "Live cluster", led: "bg-[#10b981]", title: "Connected to Exhibit backend & Kubernetes" },
  offline: { label: "Backend offline", led: "bg-[#ef4444]", title: "Exhibit backend is not answering" },
  loading: { label: "Connecting…", led: "bg-[#6b7280]", title: "Looking for Exhibit backend" },
};

export default function Sidebar() {
  const pathname = usePathname();
  const router = useRouter();
  const { status, config } = useBackend();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [demoBusy, setDemoBusy] = useState(false);

  const connection = CONNECTION[IS_MOCK_MODE ? "sample" : status === "online" ? config.data_source : status];

  const handleQuickDemo = async () => {
    setDemoBusy(true);
    setMobileOpen(false);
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
      router.push("/");
    } finally {
      setDemoBusy(false);
    }
  };

  const navContent = (
    <div className="flex flex-col h-full p-4 gap-5">
      {/* Brand Header */}
      <div className="flex items-center justify-between gap-2 pb-4 border-b border-[#232a3a]">
        <Link href="/" onClick={() => setMobileOpen(false)} className="flex items-center gap-3 min-w-0">
          <Image
            src="/logo.png"
            alt="Exhibit logo"
            width={38}
            height={38}
            className="w-9.5 h-9.5 rounded-full border border-[#232a3a] shadow-[0_2px_6px_rgba(0,0,0,0.5)] shrink-0"
          />
          <div className="leading-tight min-w-0">
            <span className="font-bold tracking-tight text-[#eceef2] text-base block">
              Exhibit
            </span>
            <span className="text-[11px] text-[#9aa2b1] block truncate">
              Evidence-first SRE
            </span>
          </div>
        </Link>

        <button
          type="button"
          onClick={() => setMobileOpen(false)}
          className="skeuo-btn p-1.5 rounded-md lg:hidden"
          aria-label="Close sidebar"
        >
          <CloseIcon className="w-4 h-4" />
        </button>
      </div>

      {/* Section 1: Workspace Navigation */}
      <div className="space-y-1.5">
        <div className="px-2 text-[10px] font-mono uppercase tracking-wider text-[#64748b]">
          Workspace
        </div>
        <nav className="space-y-1.5" aria-label="Primary">
          {NAV_ITEMS.map((item) => {
            const active =
              item.href === "/"
                ? pathname === "/" || pathname.startsWith("/incidents")
                : pathname.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setMobileOpen(false)}
                aria-current={active ? "page" : undefined}
                className={`flex items-center gap-3 px-3 py-2.5 rounded-xl text-xs transition-colors ${
                  active
                    ? "skeuo-well text-[#eceef2] border-[#3b4459]"
                    : "text-[#9aa2b1] hover:text-[#eceef2] hover:bg-[#181d28] border border-transparent"
                }`}
              >
                <item.Icon className="w-4 h-4 shrink-0" />
                <div className="min-w-0">
                  <div className="font-semibold leading-tight">{item.label}</div>
                  <div className="text-[10px] text-[#64748b] truncate">{item.desc}</div>
                </div>
              </Link>
            );
          })}
        </nav>
      </div>

      {/* Section 2: Quick Actions */}
      <div className="space-y-2">
        <div className="px-2 text-[10px] font-mono uppercase tracking-wider text-[#64748b]">
          Quick Actions
        </div>
        <div className="space-y-2">
          <button
            type="button"
            disabled={demoBusy}
            onClick={handleQuickDemo}
            className="skeuo-btn skeuo-btn-primary w-full px-3 py-2 rounded-lg text-xs font-semibold justify-start"
          >
            <span>▶</span>
            <span>{demoBusy ? "Launching demo…" : "Run Live Demo"}</span>
          </button>
          <Link
            href="/?new=1"
            onClick={() => setMobileOpen(false)}
            className="skeuo-btn w-full px-3 py-2 rounded-lg text-xs font-medium justify-start"
          >
            <AlertIcon className="w-4 h-4 shrink-0" />
            <span>Submit New Alert</span>
          </Link>
        </div>
      </div>

      {/* Section 3: System & Reviewer Access (pinned bottom) */}
      <div className="mt-auto space-y-2.5 pt-4 border-t border-[#232a3a]">
        <div className="px-1 text-[10px] font-mono uppercase tracking-wider text-[#64748b]">
          System &amp; Access
        </div>
        <div
          role="status"
          aria-label={connection.label}
          title={connection.title}
          className="skeuo-well rounded-lg px-3 py-2 flex items-center gap-2.5 text-xs"
        >
          <span className={`skeuo-led shrink-0 ${connection.led}`} />
          <div className="min-w-0">
            <div className="font-mono text-[11px] text-[#eceef2] truncate">{connection.label}</div>
            <div className="text-[10px] text-[#64748b] truncate">Read-only by default</div>
          </div>
        </div>
        <ReviewerSignIn up fullWidth />
      </div>
    </div>
  );

  return (
    <>
      {/* Mobile-only compact drawer trigger (no desktop navbar) */}
      <div className="lg:hidden flex items-center justify-between px-4 h-13 bg-[#10131c] border-b border-[#232a3a]">
        <Link href="/" className="flex items-center gap-2.5">
          <Image src="/logo.png" alt="Exhibit logo" width={30} height={30} className="w-7.5 h-7.5 rounded-full" />
          <span className="font-bold text-sm text-[#eceef2]">Exhibit</span>
        </Link>
        <button
          type="button"
          onClick={() => setMobileOpen(true)}
          className="skeuo-btn px-3 py-1.5 rounded-md text-xs font-mono"
          aria-label="Open menu"
        >
          Menu
        </button>
      </div>

      {/* Mobile slide-over drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div
            className="fixed inset-0 bg-black/70"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative w-64 max-w-[85vw] bg-[#10131c] border-r border-[#232a3a] h-full z-10 overflow-y-auto">
            {navContent}
          </aside>
        </div>
      )}

      {/* Desktop fixed left sidebar */}
      <aside className="hidden lg:block w-64 shrink-0 bg-[#10131c] border-r border-[#232a3a] sticky top-0 h-screen overflow-y-auto shadow-[4px_0_20px_rgba(0,0,0,0.4)]">
        {navContent}
      </aside>
    </>
  );
}
