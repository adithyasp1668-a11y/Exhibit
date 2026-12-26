"use client";

import { Suspense, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { ArrowUpRight, Search, X } from "lucide-react";
import { SidebarNav } from "./sidebar-nav";
import { TopBar, type Overlay } from "./top-bar";
import { destinations } from "./navigation";

function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const router = useRouter();
  const [collapsed, setCollapsed] = useState(false);
  const [overlay, setOverlay] = useState<Overlay>("search");
  const [query, setQuery] = useState("");
  const dialog = useRef<HTMLDialogElement>(null);
  function open(name: Overlay) {
    setQuery("");
    setOverlay(name);
    dialog.current?.showModal();
  }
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
  }, []);
  const matches = destinations.filter((item) =>
    item.label.toLowerCase().includes(query.trim().toLowerCase()),
  );
  const close = () => dialog.current?.close();
  return (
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
        <TopBar path={path} open={open} />
        <main id="main-content" className="work-main">
          {children}
        </main>
      </div>
      <dialog
        className="work-dialog"
        data-overlay={overlay}
        ref={dialog}
        aria-labelledby="dialog-heading"
        onClick={(event) => {
          if (event.target === dialog.current) close();
        }}
      >
        <div className="dialog-body">
          <div className="dialog-head">
            <h2 id="dialog-heading">
              {
                {
                  search: "Search workspace",
                  navigation: "Navigation",
                  notifications: "Notifications",
                  profile: "Account",
                  assistant: "Investigation assistant",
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
                  placeholder="Find a workspace page…"
                  aria-label="Find a workspace page"
                  onChange={(e) => setQuery(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && matches.length) {
                      close();
                      router.push(matches[0].href);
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
                {!matches.length && <p>No matching pages.</p>}
              </div>
            </>
          )}
          {overlay === "notifications" && (
            <p>
              Connect a workspace to receive incident and recovery
              notifications.
            </p>
          )}
          {overlay === "profile" && (
            <p>
              Account identity and roles will appear when the session service is
              connected.
            </p>
          )}
          {overlay === "assistant" && (
            <p>
              Case assistance requires a connected investigation with retained
              evidence.
            </p>
          )}
        </div>
      </dialog>
    </div>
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
      <Shell>{children}</Shell>
    </Suspense>
  );
}
