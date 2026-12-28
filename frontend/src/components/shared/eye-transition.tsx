"use client";

import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import "./eye-transition.css";

type BlinkState = "open" | "closing" | "opening";

/** Global eye-aperture blink on route changes. Does not modify dashboard layout or state. */
export function EyeTransition() {
  const pathname = usePathname();
  const [state, setState] = useState<BlinkState>("open");
  const prevPath = useRef(pathname);
  const closeTimer = useRef<number | null>(null);
  const openTimer = useRef<number | null>(null);
  const reduced = useRef(false);

  useEffect(() => {
    reduced.current = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  }, []);

  useEffect(() => {
    const clearAll = () => {
      if (closeTimer.current) {
        window.clearTimeout(closeTimer.current);
        closeTimer.current = null;
      }
      if (openTimer.current) {
        window.clearTimeout(openTimer.current);
        openTimer.current = null;
      }
    };

    if (pathname !== prevPath.current) {
      prevPath.current = pathname;
      if (reduced.current) return;
      const t = window.setTimeout(() => {
        clearAll();
        setState((curr) => (curr === "closing" ? "opening" : "closing"));
        openTimer.current = window.setTimeout(() => {
          setState("opening");
          openTimer.current = window.setTimeout(() => setState("open"), 340);
        }, 90);
      }, 0);
      return () => {
        window.clearTimeout(t);
        clearAll();
      };
    }
  }, [pathname]);

  useEffect(() => {
    const clearAll = () => {
      if (closeTimer.current) {
        window.clearTimeout(closeTimer.current);
        closeTimer.current = null;
      }
      if (openTimer.current) {
        window.clearTimeout(openTimer.current);
        openTimer.current = null;
      }
    };

    const onClick = (event: MouseEvent) => {
      if (reduced.current) return;
      if (event.defaultPrevented || event.button !== 0) return;
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;

      const target = event.target as HTMLElement | null;
      const anchor = target?.closest?.("a[href]") as HTMLAnchorElement | null;
      if (!anchor) return;
      if (anchor.hasAttribute("download")) return;
      const targetAttr = anchor.getAttribute("target");
      if (targetAttr && targetAttr !== "_self") return;

      const rawHref = anchor.getAttribute("href");
      if (
        !rawHref ||
        rawHref.startsWith("#") ||
        rawHref.startsWith("mailto:") ||
        rawHref.startsWith("tel:")
      ) {
        return;
      }

      let url: URL;
      try {
        url = new URL(anchor.href, window.location.href);
      } catch {
        return;
      }
      if (url.origin !== window.location.origin) return;
      if (url.pathname === window.location.pathname) return;

      clearAll();
      setState("closing");
      // Safety net: always reopen even if navigation cancels or stalls.
      closeTimer.current = window.setTimeout(() => {
        setState("opening");
        openTimer.current = window.setTimeout(() => setState("open"), 340);
      }, 520);
    };

    document.addEventListener("click", onClick, true);
    return () => {
      document.removeEventListener("click", onClick, true);
      clearAll();
    };
  }, []);

  if (state === "open") return null;

  return (
    <div className="ex-eye-transition" data-state={state} aria-hidden="true">
      <div className="ex-lid ex-lid-top" />
      <div className="ex-lid ex-lid-bottom" />
      <div className="ex-eye-seam">
        <svg viewBox="0 0 240 96" className="ex-eye-glyph" fill="none">
          <path
            d="M12 52C44 12 106 2 164 14C194 20 216 34 228 46C198 84 134 94 76 82C46 76 24 64 12 52Z"
            fill="#F5EFE3"
            stroke="#FF3B00"
            strokeWidth="5"
          />
          <circle cx="138" cy="46" r="19" fill="#161311" />
          <circle cx="145" cy="40" r="4" fill="#F5EFE3" opacity="0.85" />
        </svg>
      </div>
    </div>
  );
}
