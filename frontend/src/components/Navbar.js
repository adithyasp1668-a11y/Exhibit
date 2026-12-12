"use client";

import Image from "next/image";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { IS_MOCK_MODE } from "@/api";
import { EvaluationIcon, InboxIcon } from "@/components/Icons";
import ReviewerSignIn from "@/components/ReviewerSignIn";
import { useBackend } from "@/lib/backend";

const NAV_ITEMS = [
  { href: "/", label: "Inbox", Icon: InboxIcon },
  { href: "/evaluation", label: "Evaluation", Icon: EvaluationIcon },
];

const CONNECTION = {
  sample: { label: "Sample data", led: "bg-[#f59e0b]", title: "Running on built-in sample data (NEXT_PUBLIC_MOCK=1)" },
  simulated: { label: "Simulated cluster", led: "bg-[#f59e0b]", title: "Real backend and Gemini, with telemetry from the local cluster simulator" },
  cluster: { label: "Live cluster", led: "bg-[#10b981]", title: "Connected to the Exhibit backend and a Kubernetes cluster" },
  offline: { label: "Backend offline", led: "bg-[#ef4444]", title: "The Exhibit backend is not answering" },
  loading: { label: "Connecting…", led: "bg-[#6b7280]", title: "Looking for the Exhibit backend" },
};

export default function Navbar() {
  const pathname = usePathname();
  const { status, config } = useBackend();
  const connection = CONNECTION[IS_MOCK_MODE ? "sample" : status === "online" ? config.data_source : status];

  return (
    <header className="sticky top-0 z-30 bg-[#10131c] border-b border-[#232a3a] shadow-[0_3px_0_#07090d,0_8px_20px_rgba(0,0,0,0.45)]">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 h-14 flex items-center justify-between gap-4">
        <div className="flex items-center gap-3 sm:gap-6 min-w-0">
          <Link href="/" className="flex items-center gap-2.5 group">
            <Image
              src="/logo.png"
              alt="Exhibit logo"
              width={36}
              height={36}
              className="w-9 h-9 rounded-full border border-[#232a3a] shadow-[0_2px_6px_rgba(0,0,0,0.5)]"
            />
            <div className="leading-tight hidden sm:block">
              <span className="font-semibold tracking-tight text-[#e2e5ea] text-base block">
                Exhibit
              </span>
              <span className="text-[11px] text-[#9aa2b1] hidden sm:block">
                Every diagnosis comes with its evidence.
              </span>
            </div>
          </Link>

          <nav className="flex items-center gap-2">
            {NAV_ITEMS.map((item) => {
              const active =
                item.href === "/"
                  ? pathname === "/" || pathname.startsWith("/incidents")
                  : pathname.startsWith(item.href);
              return (
                <Link
                  key={item.href}
                  aria-current={active ? "page" : undefined}
                  href={item.href}
                  className={`inline-flex items-center gap-2 px-3.5 py-1.5 rounded-md text-xs font-medium transition-colors ${
                    active
                      ? "bg-[#111317] text-[#eceef2] border border-[#3a404d] shadow-[inset_0_2px_4px_rgba(0,0,0,0.75)]"
                      : "text-[#98a0ad] hover:text-[#eceef2] hover:bg-[#272b33]"
                  }`}
                >
                  <item.Icon className="w-4 h-4" />
                  {item.label}
                </Link>
              );
            })}
          </nav>
        </div>

        <div className="flex items-center gap-2 sm:gap-3 shrink-0">
          <div
            role="status"
            aria-label={connection.label}
            className="skeuo-well px-2.5 sm:px-3 py-1 rounded-md flex items-center gap-2 text-xs whitespace-nowrap"
            title={connection.title}
          >
            <span className={`skeuo-led shrink-0 ${connection.led}`} />
            <span className="font-mono text-[#cbd2dd] hidden sm:inline">{connection.label}</span>
          </div>
          <ReviewerSignIn />
        </div>
      </div>
    </header>
  );
}
