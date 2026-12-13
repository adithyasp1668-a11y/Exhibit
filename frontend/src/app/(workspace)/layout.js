import Sidebar from "@/components/Sidebar";

export default function WorkspaceLayout({ children }) {
  return (
    <div className="min-h-dvh flex">
      <Sidebar>{children}</Sidebar>
    </div>
  );
}
