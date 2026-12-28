"use client";
import { AnimatePresence, motion, useScroll } from "motion/react";
import { ArrowRight, ChevronDown, Menu, X } from "lucide-react";
import Image from "next/image";
import Link from "next/link";
import { useEffect, useRef, useState, type FocusEvent } from "react";
import { BUSINESSES } from "./data";

const LINKS = [
  { href: "/#how", label: "How it works" },
  { href: "/#safety", label: "Safety" },
  { href: "/#plans", label: "Plans" },
  { href: "/#questions", label: "Questions" },
];

export function Header() {
  const { scrollYProgress } = useScroll();
  const [over, setOver] = useState<string | null>(null);
  const [panel, setPanel] = useState(false);
  const sheet = useRef<HTMLDialogElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const bar = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!panel) return;
    const key = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setPanel(false);
      trigger.current?.focus();
    };
    const press = (event: PointerEvent) => {
      if (!bar.current?.contains(event.target as Node)) setPanel(false);
    };
    window.addEventListener("keydown", key);
    window.addEventListener("pointerdown", press);
    return () => {
      window.removeEventListener("keydown", key);
      window.removeEventListener("pointerdown", press);
    };
  }, [panel]);

  const leave = (event: FocusEvent) => {
    if (!event.currentTarget.contains(event.relatedTarget)) setPanel(false);
  };
  const glow = (id: string) =>
    over === id && <motion.span layoutId="nav-glow" className="nav-glow" transition={{ type: "spring", bounce: 0.15, visualDuration: 0.3 }} />;

  return (
    <header className="top">
      <a className="skip" href="#content">
        Skip to content
      </a>
      <div className="bar" ref={bar} onBlur={leave}>
        <Link href="/" className="logo" aria-label="Exhibit home">
          <Image src="/brand/lockup-dark.png" alt="" width={840} height={160} priority />
        </Link>
        <nav aria-label="Main" onPointerLeave={() => setOver(null)}>
          <button
            ref={trigger}
            type="button"
            aria-expanded={panel}
            aria-controls="nav-panel"
            onPointerEnter={() => setOver("who")}
            onClick={() => setPanel(!panel)}
          >
            {glow("who")}
            <span>Who it’s for</span>
            <ChevronDown size={15} data-open={panel} aria-hidden="true" />
          </button>
          {LINKS.map(({ href, label }) => (
            <Link key={href} href={href} onPointerEnter={() => setOver(href)} onClick={() => setPanel(false)}>
              {glow(href)}
              <span>{label}</span>
            </Link>
          ))}
        </nav>
        <div className="bar-end">
          <Link href="/login" className="bar-login">
            Log in
          </Link>
          <Link href="/signup" className="btn small">
            Sign up
          </Link>
          <button type="button" className="burger" aria-label="Open menu" onClick={() => sheet.current?.showModal()}>
            <Menu size={20} aria-hidden="true" />
          </button>
        </div>
        <motion.span className="trace" style={{ scaleX: scrollYProgress }} aria-hidden="true" />
        <AnimatePresence>
          {panel && (
            <motion.div
              id="nav-panel"
              className="nav-panel"
              initial={{ opacity: 0, y: -10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              transition={{ duration: 0.2, ease: "easeOut" }}
            >
              <ul>
                {BUSINESSES.map((item) => (
                  <li key={item.id}>
                    <Link href={`/#${item.id}`} onClick={() => setPanel(false)}>
                      <strong>{item.name}</strong>
                      <span>{item.problem}</span>
                    </Link>
                  </li>
                ))}
              </ul>
              <Link href="/#how" className="nav-shot" onClick={() => setPanel(false)}>
                <Image src="/site/services.webp" alt="" width={1920} height={1200} sizes="340px" />
                <span>
                  See how it works <ArrowRight size={16} aria-hidden="true" />
                </span>
              </Link>
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      <dialog ref={sheet} className="sheet" aria-label="Menu">
        <div className="sheet-head">
          <Image src="/brand/lockup-dark.png" alt="Exhibit" width={840} height={160} />
          <button type="button" className="burger" aria-label="Close menu" onClick={() => sheet.current?.close()}>
            <X size={20} aria-hidden="true" />
          </button>
        </div>
        <nav aria-label="Menu" onClick={(event) => (event.target as Element).closest("a") && sheet.current?.close()}>
          {[...LINKS, ...BUSINESSES.map((item) => ({ href: `/#${item.id}`, label: item.name }))].map(({ href, label }, index) => (
            <Link key={href} href={href} className={index < LINKS.length ? "big" : ""}>
              {label}
            </Link>
          ))}
          <div className="sheet-end">
            <Link href="/signup" className="btn">
              Sign up
            </Link>
            <Link href="/login" className="btn ghost">
              Log in
            </Link>
          </div>
        </nav>
      </dialog>
    </header>
  );
}
