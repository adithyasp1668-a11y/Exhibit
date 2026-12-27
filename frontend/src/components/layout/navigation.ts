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
} from "lucide-react";

export const destinations = [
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
    keywords: "analysis investigate gemini history diagnosis",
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
  {
    href: "/integrations",
    label: "Data sources",
    hint: "Check where evidence comes from",
    keywords: "integrations logs metrics traces telemetry monitoring",
    icon: Cable,
  },
  {
    href: "/settings",
    label: "Settings",
    hint: "Change motion preferences",
    keywords: "reduce motion animation preferences",
    icon: Settings2,
  },
] as const;

export function currentSection(path: string) {
  if (path === "/transactions" || path === "/approvals") return destinations[5];
  if (path === "/evaluation") return destinations[6];
  if (path.startsWith("/incidents/")) return destinations[1];
  return destinations.find((item) => item.href === path) ?? destinations[0];
}
