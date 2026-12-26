import type { ReactNode } from "react";
import type { LucideIcon } from "lucide-react";
import { Cable, Minus } from "lucide-react";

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
export function OfflineBadge() {
  return (
    <span className="offline">
      <i aria-hidden="true" />
      Disconnected
    </span>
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
export function Metrics({
  items,
}: {
  items: { label: string; note: string; icon: LucideIcon }[];
}) {
  return (
    <div className="metric-strip">
      {items.map(({ label, note, icon: Icon }) => (
        <section key={label}>
          <div>
            <Icon size={17} />
            <h2>{label}</h2>
          </div>
          <Minus size={27} aria-label="Unavailable" />
          <p>{note}</p>
        </section>
      ))}
    </div>
  );
}
export function EmptyTable({
  columns,
  title,
  description,
}: {
  columns: string[];
  title: string;
  description: string;
}) {
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            {columns.map((col) => (
              <th key={col}>{col}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          <tr>
            <td colSpan={columns.length}>
              <Blank title={title}>{description}</Blank>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  );
}
