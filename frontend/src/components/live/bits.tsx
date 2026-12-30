"use client";
import Link from "next/link";
import { useSample } from "@/lib/live/sample";
import {
  Check,
  CircleAlert,
  CircleDashed,
  Hand,
  LoaderCircle,
  Minus,
  type LucideIcon,
} from "lucide-react";
import type { ReactNode } from "react";
import { Blank } from "@/components/workspace/common";
import {
  alertTitle,
  caseState,
  sentence,
  when,
  type Tone,
} from "@/lib/live/cases";
import type { Case } from "@/lib/live/types";
import { useLive, useSignIn } from "./provider";

const ICONS: Record<Tone, LucideIcon> = {
  wait: CircleDashed,
  busy: LoaderCircle,
  act: Hand,
  good: Check,
  bad: CircleAlert,
  quiet: Minus,
};
export function Tag({ tone, children }: { tone: Tone; children: ReactNode }) {
  const Icon = ICONS[tone];
  return (
    <span className="tag" data-tone={tone}>
      <Icon size={13} aria-hidden="true" />
      {children}
    </span>
  );
}
export function StateTag({ item }: { item: Case }) {
  const { label, tone } = caseState(item);
  return <Tag tone={tone}>{label}</Tag>;
}

/** Whether the page is talking to the backend, and where its data comes from. */
export function LinkBadge() {
  const { link, config } = useLive();
  const sample = useSample();
  const text = sample
    ? "Sample data"
    : link === "connecting"
      ? "Connecting"
      : link === "offline"
        ? "Not connected"
        : link === "signed-out"
          ? "Signed out"
        : config?.data_source === "simulated"
          ? "Practice data"
          : "Live system";
  return (
    <span className="offline" data-link={link}>
      <i aria-hidden="true" />
      {text}
    </span>
  );
}

export function Problem({ children }: { children?: ReactNode }) {
  return children ? (
    <p role="alert" className="problem">
      <CircleAlert size={15} aria-hidden="true" />
      <span>{children}</span>
    </p>
  ) : null;
}

/** What a list shows while it has nothing: loading, no backend, or truly empty. */
export function Waiting({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  const { link, cases, refresh } = useLive();
  if (cases) return <Blank title={title}>{children}</Blank>;
  if (link !== "offline")
    return (
      <p className="quiet-note" role="status">
        Loading…
      </p>
    );
  return (
    <div className="blank" role="alert">
      <strong>Can’t connect to Exhibit</strong>
      <p>
        We’ll retry automatically. If this continues, ask your team to check the
        incident server and its address (<code>API_INTERNAL_URL</code>).
      </p>
      <button className="control" onClick={() => void refresh()}>
        Try now
      </button>
    </div>
  );
}

export function CaseLink({
  item,
  preview,
}: {
  item: Case;
  preview?: boolean;
}) {
  return (
    <Link
      className="case-link"
      href={`/incidents/${item.id}`}
      aria-haspopup={preview ? "dialog" : undefined}
    >
      <strong>{alertTitle(item.alert_name)}</strong>
      <small>{item.summary}</small>
    </Link>
  );
}

export type Column = "case" | "state" | "severity" | "service" | "opened";
const HEADS: Record<Column, string> = {
  case: "Incident",
  state: "Status",
  severity: "Urgency",
  service: "Service",
  opened: "Opened (UTC)",
};
export function CaseTable({
  cases,
  columns,
  extra,
  onPreview,
}: {
  cases: Case[];
  columns: Column[];
  extra?: { head: string; cell: (item: Case) => ReactNode }[];
  /** Opens a quick look on a plain click. New-tab clicks still follow the link. */
  onPreview?: (item: Case) => void;
}) {
  const cell = (item: Case, column: Column) => {
    switch (column) {
      case "case":
        return <CaseLink item={item} preview={Boolean(onPreview)} />;
      case "state":
        return <StateTag item={item} />;
      case "severity":
        return (
          <span className="severity" data-level={item.severity}>
            {sentence(item.severity)}
          </span>
        );
      case "service":
        return item.service;
      case "opened":
        return (
          <time dateTime={item.firing_time}>{when(item.firing_time)}</time>
        );
    }
  };
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            {columns.map((column) => (
              <th key={column}>{HEADS[column]}</th>
            ))}
            {extra?.map(({ head }) => (
              <th key={head}>{head}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {cases.map((item) => (
            <tr
              key={item.id}
              data-preview={onPreview ? true : undefined}
              onClickCapture={(event) => {
                if (
                  !onPreview ||
                  event.metaKey ||
                  event.ctrlKey ||
                  event.shiftKey ||
                  event.altKey ||
                  // Selecting text in a row is not a click on it.
                  window.getSelection()?.toString()
                )
                  return;
                event.preventDefault();
                event.stopPropagation();
                onPreview(item);
              }}
            >
              {columns.map((column) => (
                <td key={column}>{cell(item, column)}</td>
              ))}
              {extra?.map(({ head, cell: render }) => (
                <td key={head}>{render(item)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Shown in place of the buttons that only a signed-in reviewer may press. */
export function SignInFirst({ children }: { children: ReactNode }) {
  const { signIn } = useSignIn();
  const { config, canSignIn } = useLive();
  const possible = canSignIn && config?.reviewers_configured !== false;
  return (
    <div className="sign-in-first">
      <p>
        {possible
          ? children
          : "Ask your administrator to set up a reviewer before anyone can approve changes."}
      </p>
      {possible && (
        <button className="control" onClick={signIn}>
          Sign in
        </button>
      )}
    </div>
  );
}
