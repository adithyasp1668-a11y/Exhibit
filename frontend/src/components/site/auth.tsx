"use client";
import { motion } from "motion/react";
import { ArrowLeft, CircleAlert, Copy, Eye as Show, EyeOff, Mail } from "lucide-react";
import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { restoreSession, signIn } from "@/lib/live/client";
import { requestProblems, requestText, type AccessRequest, type RequestProblems } from "@/lib/access-request";
import { BUSINESSES, PLANS, type PlanId } from "./data";
import { Eye, Note, Site } from "./site";

function AuthPage({ children, image, alt, note, line }: { children: ReactNode; image: string; alt: string; note: string; line: string }) {
  return (
    <Site>
      <div className="auth">
        <main id="content" className="auth-form">
          <header>
            <Link href="/" className="logo" aria-label="Exhibit home">
              <Image src="/brand/lockup-dark.png" alt="" width={840} height={160} priority />
            </Link>
            <Link href="/" className="back">
              <ArrowLeft size={16} aria-hidden="true" /> Back to the website
            </Link>
          </header>
          <motion.div data-reveal className="auth-body" initial={{ opacity: 0, y: 18 }} animate={{ opacity: 1, y: 0 }} transition={{ type: "spring", bounce: 0, visualDuration: 0.45 }}>
            {children}
          </motion.div>
        </main>
        <aside className="auth-side">
          <Image className="hero-photo" src="/site/servers.webp" alt="" fill sizes="55vw" priority />
          <Eye className="auth-eye" />
          <p className="auth-line">{line}</p>
          <div className="auth-shot">
            <Note arrow="down">{note}</Note>
            <div className="frame">
              <Image src={image} alt={alt} width={1920} height={1200} sizes="760px" priority />
            </div>
          </div>
        </aside>
      </div>
    </Site>
  );
}

const Wrong = ({ id, children }: { id: string; children?: ReactNode }) =>
  children ? (
    <span id={id} className="wrong">
      <CircleAlert size={15} aria-hidden="true" /> {children}
    </span>
  ) : null;

export function LoginPage() {
  const router = useRouter();
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const [shown, setShown] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [already, setAlready] = useState("");
  useEffect(() => {
    let active = true;
    restoreSession().then(
      (person) => active && person && setAlready(person.name),
      () => undefined, // The backend may be away. Signing in says so.
    );
    return () => {
      active = false;
    };
  }, []);
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!name.trim() || !code.trim()) return setError("Enter your name and your code.");
    setBusy(true);
    setError("");
    try {
      await signIn(name.trim(), code.trim());
      router.push("/overview");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Something went wrong. Try again.");
      setBusy(false);
    }
  };
  return (
    <AuthPage
      image="/site/incident.webp"
      alt="A case in Exhibit with its cause and proof"
      note="your cases are waiting inside"
      line="See what broke, and why."
    >
      <h1>Welcome back</h1>
      <p>Log in with the name and code your team gave you.</p>
      {already && (
        <p className="tip">
          You’re already logged in as <strong>{already}</strong>. <Link href="/overview">Open the dashboard</Link>
        </p>
      )}
      <form onSubmit={submit} noValidate>
        <label>
          Name
          <input name="username" autoComplete="username" autoCapitalize="none" spellCheck={false} value={name} aria-invalid={Boolean(error)} aria-describedby="login-error" onChange={(event) => setName(event.target.value)} />
        </label>
        <label>
          Code
          <span className="with-button">
            <input name="password" type={shown ? "text" : "password"} autoComplete="current-password" value={code} aria-invalid={Boolean(error)} aria-describedby="login-error" onChange={(event) => setCode(event.target.value)} />
            <button type="button" aria-label={shown ? "Hide code" : "Show code"} onClick={() => setShown(!shown)}>
              {shown ? <EyeOff size={18} aria-hidden="true" /> : <Show size={18} aria-hidden="true" />}
            </button>
          </span>
        </label>
        <div role="alert">
          <Wrong id="login-error">{error}</Wrong>
        </div>
        <button className="btn" disabled={busy}>
          {busy ? "Checking…" : "Log in"}
        </button>
      </form>
      <p className="quiet">Lost your code? Ask the person who looks after Exhibit in your team.</p>
      <p>
        New here? <Link href="/signup">Sign up</Link>
      </p>
    </AuthPage>
  );
}

export function SignupPage({ plan }: { plan: PlanId }) {
  const [form, setForm] = useState<AccessRequest>({ name: "", email: "", company: "", business: BUSINESSES[0].name, plan: PLANS.find(({ id }) => id === plan)?.name ?? PLANS[0].name });
  const [problems, setProblems] = useState<RequestProblems>({});
  const [ready, setReady] = useState(false);
  const [copied, setCopied] = useState("");
  const done = useRef<HTMLHeadingElement>(null);
  const fields = useRef<HTMLFormElement>(null);
  useEffect(() => {
    if (ready) done.current?.focus();
  }, [ready]);
  const set = (key: keyof AccessRequest) => (event: { target: { value: string } }) => {
    setForm({ ...form, [key]: event.target.value });
    setProblems({ ...problems, [key]: undefined });
  };
  const submit = (event: FormEvent) => {
    event.preventDefault();
    const found = requestProblems(form);
    setProblems(found);
    const first = Object.keys(found)[0];
    if (first) (fields.current?.elements.namedItem(first) as HTMLElement | null)?.focus();
    else setReady(true);
  };
  const text = requestText(form);
  const input = (key: "name" | "email" | "company", label: string, more: object) => (
    <label>
      {label}
      <input name={key} value={form[key]} onChange={set(key)} aria-invalid={Boolean(problems[key])} aria-describedby={`${key}-problem`} {...more} />
      <Wrong id={`${key}-problem`}>{problems[key]}</Wrong>
    </label>
  );
  return (
    <AuthPage image="/site/services.webp" alt="A map of a shop’s app in Exhibit" note="your app could look like this" line="A clear picture of your whole app.">
      {ready ? (
        <>
          <h1 ref={done} tabIndex={-1}>
            One last step
          </h1>
          <p>Accounts are opened by hand during the pilot. Send this request to your contact at Exhibit. We haven’t sent or saved it.</p>
          <pre className="request">{text}</pre>
          <div className="row">
            <button
              type="button"
              className="btn"
              onClick={() =>
                navigator.clipboard.writeText(text).then(
                  () => setCopied("Copied."),
                  () => setCopied("Couldn’t copy. Select the text and copy it yourself."),
                )
              }
            >
              <Copy size={17} aria-hidden="true" /> Copy request
            </button>
            <a className="btn ghost" href={`mailto:?subject=${encodeURIComponent("Exhibit account request")}&body=${encodeURIComponent(text)}`}>
              <Mail size={17} aria-hidden="true" /> Open in email
            </a>
          </div>
          <p role="status">{copied}</p>
          <button type="button" className="link" onClick={() => setReady(false)}>
            Change my details
          </button>
        </>
      ) : (
        <>
          <h1>Get started with Exhibit</h1>
          <p>Tell us a little about you. It’s free during the pilot.</p>
          <form ref={fields} onSubmit={submit} noValidate>
            {input("name", "Your name", { autoComplete: "name" })}
            {input("email", "Work email", { type: "email", autoComplete: "email" })}
            {input("company", "Company", { autoComplete: "organization" })}
            <div className="pair">
              <label>
                Kind of business
                <select name="business" value={form.business} onChange={set("business")}>
                  {[...BUSINESSES.map((item) => item.name), "Something else"].map((item) => (
                    <option key={item}>{item}</option>
                  ))}
                </select>
              </label>
              <label>
                Plan
                <select name="plan" value={form.plan} onChange={set("plan")}>
                  {PLANS.map((item) => (
                    <option key={item.id}>{item.name}</option>
                  ))}
                </select>
              </label>
            </div>
            <button className="btn">Continue</button>
          </form>
          <p>
            Already have a code? <Link href="/login">Log in</Link>
          </p>
        </>
      )}
    </AuthPage>
  );
}
