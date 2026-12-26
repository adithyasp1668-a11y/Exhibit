"use client";

import { Suspense, useState } from "react";
import { SidebarNav } from "@/components/layout/sidebar-nav";
import { TopBar } from "@/components/layout/top-bar";

export function AppShell({ children }: { children: React.ReactNode }) {
  const [collapsed, setCollapsed] = useState(false);

  return (
    <div className="flex min-h-screen w-full bg-background text-foreground">
      <Suspense fallback={<div className="h-screen w-60 shrink-0 border-r border-sidebar-border bg-sidebar" />}>
        <SidebarNav
          collapsed={collapsed}
          onToggle={() => setCollapsed((prev) => !prev)}
        />
      </Suspense>
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar />
        <main className="flex-1 overflow-y-auto p-5">{children}</main>
      </div>
    </div>
  );
}
