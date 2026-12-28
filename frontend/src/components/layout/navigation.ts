import {
  LayoutDashboard,
  RadioTower,
  ScanLine,
  Network,
  Fingerprint,
  ShieldCheck,
  ChartNoAxesCombined,
  Cable,
  HeartPulse,
  Settings2,
  Workflow,
  Siren,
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
    href: "/business-recovery",
    label: "Business recovery",
    hint: "See if customers have recovered, not only the services",
    keywords:
      "dashboard money exposure orders transactions pending recovered percentage timeline health",
    icon: HeartPulse,
  },
  // V2 preview. The pages themselves are not found when the flag is off.
  ...(process.env.NEXT_PUBLIC_EXHIBIT_V2 === "1"
    ? ([
        {
          href: "/v2-incidents",
          label: "V2 Incidents",
          hint: "Investigate V2 failures, review diffs, approve recovery",
          keywords: "v2 incidents findings plans approvals verify reconcile policy",
          icon: Siren,
        },
        {
          href: "/workflows",
          label: "Workflows",
          hint: "Follow any multi-step transaction",
          keywords: "v2 subscription activation checkout events steps",
          icon: Workflow,
        },
      ] as const)
    : []),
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
    keywords: "analysis investigate gemini openai chatgpt history diagnosis",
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

const at = (href: (typeof destinations)[number]["href"]) =>
  destinations.find((item) => item.href === href)!;

export function currentSection(path: string) {
  if (path === "/transactions" || path === "/approvals") return at("/recovery");
  if (path === "/evaluation") return at("/reports");
  if (path.startsWith("/incidents/")) return at("/incidents");
  return destinations.find((item) => item.href === path) ?? destinations[0];
}
