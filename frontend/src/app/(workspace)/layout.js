import { Suspense } from "react";
import Sidebar from "@/components/Sidebar";

export default function WorkspaceLayout({ children }) {
  return (
    <div className="min-h-dvh flex flex-col lg:flex-row">
      <Suspense fallback={<aside className="hidden lg:block w-64 shrink-0 bg-surface border-r border-line" />}>
        <Sidebar />
      </Suspense>
      <main className="flex-1 min-w-0 w-full ex-workspace">
        {children}
      </main>
    </div>
  );
}
