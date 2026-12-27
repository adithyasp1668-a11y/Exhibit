import type { ReactNode } from "react";
import type { LucideIcon } from "lucide-react";
import { Cable } from "lucide-react";

export function Heading({
  title,
  description,
  children,
}: {
  title: string;
  description: string;
  children?: ReactNode;
}) {
  return (
    <div className="page-heading">
      <div>
        <h1>{title}</h1>
        <p>{description}</p>
      </div>
      {children}
    </div>
  );
}
export function Blank({
  icon: Icon = Cable,
  title,
  children,
}: {
  icon?: LucideIcon;
  title: string;
  children: ReactNode;
}) {
  return (
    <div className="blank">
      <div className="blank-icon">
        <Icon size={23} />
      </div>
      <strong>{title}</strong>
      <p>{children}</p>
    </div>
  );
}
export function Panel({
  title,
  action,
  children,
}: {
  title: string;
  action?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="work-panel">
      <div className="panel-head">
        <h2>{title}</h2>
        {action}
      </div>
      {children}
    </section>
  );
}
/** Headline numbers. A missing value shows a dash: not known is not zero. */
export function Metrics({
  items,
}: {
  items: {
    label: string;
    note: string;
    icon: LucideIcon;
    value?: string | number | null;
  }[];
}) {
  return (
    <div className="metric-strip">
      {items.map(({ label, note, icon: Icon, value }) => (
        <section key={label}>
          <div>
            <Icon size={17} />
            <h2>{label}</h2>
          </div>
          <output>
            {value ?? <span aria-label="Not known yet">—</span>}
          </output>
          <p>{note}</p>
        </section>
      ))}
    </div>
  );
}
