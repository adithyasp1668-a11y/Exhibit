"use client";

import { useEffect, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { commands, shortcut } from "@/lib/shortcuts.mjs";
import { useInboxFilters } from "./InboxProvider";
import { Button, Overlay } from "./Controls";

const preference = "exhibit.shortcuts";

function focusCase(direction) {
  const links = Array.from(document.querySelectorAll("#workspace [data-case-link]"));
  const current = links.indexOf(document.activeElement);
  const index = current < 0 ? (direction > 0 ? 0 : links.length - 1) : current + direction;
  links[index]?.focus();
}

export default function WorkspaceShortcuts() {
  const router = useRouter();
  const pathname = usePathname();
  const [{ history }, update] = useInboxFilters();
  const [open, setOpen] = useState(false);
  const [enabled, setEnabled] = useState(() => {
    try { return typeof window === "undefined" || localStorage.getItem(preference) !== "off"; }
    catch { return true; }
  });

  useEffect(() => {
    function handle(event) {
      const action = shortcut(event, {
        enabled, modal: !!document.querySelector("dialog[open]"), inbox: pathname === "/incidents",
      });
      if (!action) return;
      event.preventDefault();
      switch (action) {
        case "help": setOpen(true); break;
        case "inbox":
          update({ history: false });
          if (pathname !== "/incidents") router.push("/incidents");
          else document.getElementById("workspace")?.focus();
          break;
        case "evaluation": router.push("/evaluation"); break;
        case "new": router.push("/incidents?new=1"); break;
        case "search": {
          const search = document.getElementById("inbox-search");
          search?.focus();
          search?.select();
          break;
        }
        case "history":
          update({ history: !history });
          document.getElementById(history ? "inbox-view" : "history-view")?.focus();
          break;
        case "next": focusCase(1); break;
        case "previous": focusCase(-1); break;
      }
    }
    document.addEventListener("keydown", handle);
    return () => document.removeEventListener("keydown", handle);
  }, [enabled, history, pathname, router, update]);

  return (
    <>
      <button type="button" aria-label="Keyboard shortcuts" title="Keyboard shortcuts" aria-haspopup="dialog"
        className="ex-btn ml-auto size-10 shrink-0 rounded-lg text-muted" onClick={() => setOpen(true)}>
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true">
          <rect x="2" y="5" width="20" height="14" rx="3" />
          <path d="M5 9h2m2 0h2m2 0h2m2 0h2M5 12h2m2 0h2m2 0h2m2 0h2M8 15h8" />
        </svg>
      </button>
      {open && (
        <Overlay label="Keyboard shortcuts" onDismiss={() => setOpen(false)}>
          <div className="ex-panel rounded-2xl p-4 sm:p-6 space-y-4 text-sm">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-xl font-semibold">Keyboard shortcuts</h2>
              <Button aria-label="Close shortcuts" className="min-h-11" onClick={() => setOpen(false)}>✕</Button>
            </div>
            <label className="flex items-center gap-3 cursor-pointer">
              <input type="checkbox" className="size-4 accent-blue-500" checked={enabled} onChange={event => {
                const value = event.target.checked;
                setEnabled(value);
                try { localStorage.setItem(preference, value ? "on" : "off"); }
                catch { /* Keep the setting in memory when storage is unavailable. */ }
              }} />
              Enable single-key shortcuts
            </label>
            {["Workspace", "Inbox and history"].map((title, index) => (
              <section key={title}>
                <h3 className="text-xs uppercase font-mono tracking-wider text-ice mb-1">{title}</h3>
                {commands.filter(([, , , local]) => Boolean(local) === Boolean(index)).map(([key, label]) => (
                  <div key={key} className="flex items-center justify-between gap-3 py-1.5 border-b border-line text-copy">
                    {label}<kbd className="ex-well rounded-md min-w-7 text-center font-mono text-foreground">{key}</kbd>
                  </div>
                ))}
              </section>
            ))}
            <p className="text-xs text-muted">Press Enter to open a focused case. Press Escape to leave search or close a dialog. Shortcuts pause while typing or using a dialog.</p>
          </div>
        </Overlay>
      )}
    </>
  );
}
