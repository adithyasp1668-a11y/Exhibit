import {
  LayoutDashboard,
  RadioTower,
  ScanLine,
  Network,
  Fingerprint,
  ShieldCheck,
  ChartNoAxesCombined,
  Cable,
  Settings2,
  FlaskConical,
  History,
  Workflow,
  type LucideIcon,
} from "lucide-react";

type Destination = {
  href: string;
  label: string;
  hint: string;
  keywords: string;
  icon: LucideIcon;
};

/** These pages only exist when the website is built for V2. */
const V2: Destination[] = process.env.NEXT_PUBLIC_EXHIBIT_V2 === "1" ? [
  {
    href: "/v2-incidents",
    label: "Workflow incidents",
    hint: "Review automatic incidents and approve fixes",
    keywords: "monitoring diagnosis plan approve execute verify memory",
    icon: Workflow,
  },
  {
    href: "/activity",
    label: "Activity",
    hint: "See what Exhibit read, decided and changed",
    keywords: "audit trust center transparency history log evidence access",
    icon: History,
  },
  {
    href: "/sandbox",
    label: "Sandbox",
    hint: "Try a controlled fault on the test application",
    keywords: "playground experiment demo scenario fault test",
    icon: FlaskConical,
  },
] : [];

export const destinations: Destination[] = [
  {
    href: "/overview",
    label: "Overview",
    hint: "Report a problem or see what needs attention",
    keywords:
      "home dashboard report a problem new incident create alert failure start",
    icon: LayoutDashboard,
  },
  {
    href: "/incidents",
    label: "Incidents",
    hint: "Find a reported problem and check its status",
    keywords: "issues problems outages failures alerts open tickets",
    icon: RadioTower,
  },
  {
    href: "/investigations",
    label: "Investigations",
    hint: "See what the AI checked",
    keywords: "analysis investigate ai history diagnosis",
    icon: ScanLine,
  },
  {
    href: "/services",
    label: "Service map",
    hint: "See how parts of the app connect",
    keywords: "dependencies connections network services topology",
    icon: Network,
  },
  {
    href: "/fault-dna",
    label: "Possible causes",
    hint: "Compare the evidence for each cause",
    keywords: "fault dna find a cause root cause why evidence rca",
    icon: Fingerprint,
  },
  {
    href: "/recovery",
    label: "Fixes",
    hint: "Review a fix and check if it worked",
    keywords:
      "recovery review fixes approve approvals repair rollback practice",
    icon: ShieldCheck,
  },
  {
    href: "/reports",
    label: "Reports",
    hint: "See trends and investigation results",
    keywords: "analytics statistics accuracy evaluation",
    icon: ChartNoAxesCombined,
  },
  ...V2,
  {
    href: "/integrations",
    label: "Data sources",
    hint: "Check where evidence comes from",
    keywords: "integrations logs metrics traces telemetry monitoring api keys permissions" +
      (process.env.NEXT_PUBLIC_EXHIBIT_V2 === "1" ? " trust center" : ""),
    icon: Cable,
  },
  {
    href: "/settings",
    label: "Settings",
    hint: "Change motion preferences",
    keywords: "reduce motion animation preferences",
    icon: Settings2,
  },
];

const at = (href: string) =>
  destinations.find((item) => item.href === href)!;

export function currentSection(path: string) {
  if (path === "/business-recovery") return { href: path, label: "Business recovery" };
  if (path === "/workflows") return { href: path, label: "Workflows" };
  if (path === "/transactions" || path === "/approvals") return at("/recovery");
  if (path === "/evaluation") return at("/reports");
  if (path.startsWith("/incidents/")) return at("/incidents");
  return destinations.find((item) => item.href === path) ?? destinations[0];
}
