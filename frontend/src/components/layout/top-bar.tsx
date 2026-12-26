import {
  Bell,
  ChevronRight,
  Menu,
  Search,
  SlidersHorizontal,
  UserRound,
  Sparkles,
} from "lucide-react";
import { currentSection } from "./navigation";
export type Overlay =
  "search" | "navigation" | "notifications" | "profile" | "assistant";

export function TopBar({
  path,
  open,
}: {
  path: string;
  open: (name: Overlay) => void;
}) {
  return (
    <header className="workspace-bar">
      <button
        className="icon-button mobile-menu"
        aria-label="Open navigation"
        onClick={() => open("navigation")}
      >
        <Menu />
      </button>
      <div className="crumb">
        <span>Workspace</span>
        <ChevronRight size={13} />
        <strong>{currentSection(path).label}</strong>
        {path.startsWith("/incidents/") && <span>/ Case</span>}
      </div>
      <div className="bar-tools">
        <button
          className="search-trigger"
          aria-label="Search workspace"
          onClick={() => open("search")}
        >
          <Search size={16} />
          <span>Search</span>
          <kbd>⌘ / Ctrl K</kbd>
        </button>
        <button
          className="env-control"
          disabled
          title="Environment selection requires a connected workspace"
        >
          <SlidersHorizontal size={14} /> Environment offline
        </button>
        <button
          className="icon-button"
          title="Investigation assistant"
          aria-label="Investigation assistant"
          onClick={() => open("assistant")}
        >
          <Sparkles />
        </button>
        <button
          className="icon-button"
          title="Notifications"
          aria-label="Notifications"
          onClick={() => open("notifications")}
        >
          <Bell />
        </button>
        <button
          className="profile-button"
          aria-label="Account"
          onClick={() => open("profile")}
        >
          <UserRound size={16} />
        </button>
      </div>
    </header>
  );
}
