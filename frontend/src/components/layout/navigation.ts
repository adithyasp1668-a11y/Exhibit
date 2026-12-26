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
  { href: "/overview", label: "Overview", icon: LayoutDashboard },
  { href: "/incidents", label: "Incidents", icon: RadioTower },
  { href: "/investigations", label: "Investigations", icon: ScanLine },
  { href: "/services", label: "Service Map", icon: Network },
  { href: "/fault-dna", label: "Fault DNA", icon: Fingerprint },
  { href: "/recovery", label: "Recovery", icon: ShieldCheck },
  { href: "/reports", label: "Reports", icon: ChartNoAxesCombined },
  { href: "/integrations", label: "Integrations", icon: Cable },
  { href: "/settings", label: "Settings", icon: Settings2 },
] as const;

export function currentSection(path: string) {
  if (path === "/transactions" || path === "/approvals") return destinations[5];
  if (path === "/evaluation") return destinations[6];
  if (path.startsWith("/incidents/")) return destinations[2];
  return destinations.find((item) => item.href === path) ?? destinations[0];
}
