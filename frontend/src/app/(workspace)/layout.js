import { InboxProvider } from "@/components/InboxProvider";
import Sidebar from "@/components/Sidebar";

export default function WorkspaceLayout({ children }) {
  return (
    <div className="min-h-dvh flex">
      <InboxProvider><Sidebar>{children}</Sidebar></InboxProvider>
    </div>
  );
}
