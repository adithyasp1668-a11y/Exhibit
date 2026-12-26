"use client";

import Image from "next/image";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  BarChart3,
  CreditCard,
  LayoutDashboard,
  Network,
  PanelLeftClose,
  PanelLeftOpen,
  PlugZap,
  ShieldCheck,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";

const NAV_ITEMS = [
  { href: "/overview", label: "Overview", icon: LayoutDashboard },
  { href: "/incidents", label: "Incidents", icon: Activity },
  { href: "/services", label: "Services", icon: Network },
  { href: "/transactions", label: "Transactions", icon: CreditCard },
  { href: "/approvals", label: "Approvals & Lab", icon: ShieldCheck },
  { href: "/evaluation", label: "Evaluation", icon: BarChart3 },
  { href: "/integrations", label: "Integrations", icon: PlugZap },
] as const;

export function SidebarNav({
  collapsed,
  onToggle,
}: {
  collapsed: boolean;
  onToggle: () => void;
}) {
  const pathname = usePathname();

  return (
    <aside
      aria-label="Primary navigation"
      className={cn(
        "flex h-screen shrink-0 flex-col border-r border-sidebar-border bg-sidebar text-sidebar-foreground transition-[width] duration-200",
        collapsed ? "w-16" : "w-60"
      )}
    >
      <div className="flex h-14 items-center justify-between border-b border-sidebar-border px-3">
        <Link
          href="/overview"
          className="flex items-center gap-2 overflow-hidden"
          aria-label="Exibit home"
        >
          {collapsed ? (
            <div className="flex size-8 shrink-0 items-center justify-center overflow-hidden rounded-md bg-white p-0.5">
              <Image
                src="/logo-mark.jpg"
                alt="Exibit"
                width={28}
                height={28}
                className="h-full w-full object-contain"
                priority
              />
            </div>
          ) : (
            <div className="flex h-9 items-center overflow-hidden rounded-md bg-white px-2 py-1">
              <Image
                src="/logo.jpg"
                alt="Exibit"
                width={118}
                height={28}
                className="h-6 w-auto object-contain"
                priority
              />
            </div>
          )}
        </Link>
        <Button
          variant="ghost"
          size="icon"
          onClick={onToggle}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          className="size-8 shrink-0"
        >
          {collapsed ? (
            <PanelLeftOpen className="size-4" aria-hidden="true" />
          ) : (
            <PanelLeftClose className="size-4" aria-hidden="true" />
          )}
        </Button>
      </div>

      <nav className="flex flex-1 flex-col gap-1 p-2">
        {NAV_ITEMS.map((item) => {
          const isActive =
            pathname === item.href || pathname.startsWith(`${item.href}/`);
          const Icon = item.icon;
          return (
            <Link
              key={item.href}
              href={item.href}
              aria-current={isActive ? "page" : undefined}
              title={collapsed ? item.label : undefined}
              className={cn(
                "flex items-center gap-2.5 rounded-md px-2.5 py-2 text-sm font-medium transition-colors",
                isActive
                  ? "bg-sidebar-accent text-sidebar-accent-foreground"
                  : "text-muted-foreground hover:bg-sidebar-accent/60 hover:text-sidebar-foreground",
                collapsed && "justify-center px-0"
              )}
            >
              <Icon className="size-4 shrink-0" aria-hidden="true" />
              {!collapsed ? <span className="truncate">{item.label}</span> : null}
            </Link>
          );
        })}
      </nav>

      <div className="border-t border-sidebar-border p-3 text-[11px] text-muted-foreground">
        {!collapsed ? (
          <div className="flex flex-col gap-0.5">
            <span className="font-mono">env: exibit-lab</span>
            <span>contract: /api/v1</span>
          </div>
        ) : (
          <span className="block text-center font-mono">v1</span>
        )}
      </div>
    </aside>
  );
}
