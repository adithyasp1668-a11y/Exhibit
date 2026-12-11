"use client";

import Image from "next/image";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { IS_MOCK_MODE } from "@/api";
import { EvaluationIcon, InboxIcon } from "@/components/Icons";
import ReviewerSignIn from "@/components/ReviewerSignIn";

const NAV_ITEMS = [
  { href: "/", label: "Inbox", Icon: InboxIcon },
  { href: "/evaluation", label: "Evaluation", Icon: EvaluationIcon },
];

export default function Navbar() {
  const pathname = usePathname();

  return (
    <header className="sticky top-0 z-30 bg-[#22262e] border-b border-[#363c47] shadow-[0_3px_0_#121519,0_6px_12px_rgba(0,0,0,0.35)]">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 h-14 flex items-center justify-between gap-4">
        <div className="flex items-center gap-3 sm:gap-6 min-w-0">
          <Link href="/" className="flex items-center gap-2.5 group">
            <Image
              src="/logo.png"
              alt="Exhibit logo"
              width={36}
              height={36}
              className="w-9 h-9 rounded-lg border border-[#363c47] shadow-[0_2px_4px_rgba(0,0,0,0.4)]"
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

        <div className="flex items-center gap-3">
          <div
            role="status"
            aria-label={IS_MOCK_MODE ? "Sample data" : "Live backend"}
            className="skeuo-well px-2.5 sm:px-3 py-1 rounded-md flex items-center gap-2 text-xs"
            title={IS_MOCK_MODE ? "Running on built-in sample data (NEXT_PUBLIC_MOCK=1)" : "Connected to the Exhibit backend"}
          >
            <span
              className={`skeuo-led ${
                IS_MOCK_MODE ? "bg-[#f59e0b]" : "bg-[#10b981]"
              }`}
            />
            <span className="font-mono text-[#cbd2dd] hidden sm:inline">
              {IS_MOCK_MODE ? "Sample data" : "Live backend"}
            </span>
          </div>
          <ReviewerSignIn />
        </div>
      </div>
    </header>
  );
}
