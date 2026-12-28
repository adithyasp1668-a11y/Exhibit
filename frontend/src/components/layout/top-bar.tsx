import {
  Bell,
  ChevronRight,
  Menu,
  Search,
  UserRound,
  Sparkles,
} from "lucide-react";
import { SearchHint } from "./search-hint";
import type { Overlay } from "@/components/live/provider";
import { currentSection } from "./navigation";

export function TopBar({
  path,
  open,
  waiting,
  reviewer,
}: {
  path: string;
  open: (name: Overlay) => void;
  /** How many incidents and checks need a person. */
  waiting: number;
  reviewer: string | null;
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
        {path.startsWith("/incidents/") && <span>/ Details</span>}
      </div>
      <div className="bar-tools">
        <button
          className="search-trigger"
          aria-label="Search workspace"
          onClick={() => open("search")}
        >
          <Search size={16} />
          <SearchHint />
          <kbd>⌘ / Ctrl K</kbd>
        </button>
        <button
          className="icon-button"
          title="Ask Exhibit"
          aria-label="Ask Exhibit"
          onClick={() => open("assistant")}
        >
          <Sparkles />
        </button>
        <button
          className="icon-button bell"
          title="Waiting for you"
          aria-label={`Waiting for you: ${waiting}`}
          onClick={() => open("notifications")}
        >
          <Bell />
          {waiting > 0 && <span className="count">{waiting}</span>}
        </button>
        <button
          className="profile-button"
          aria-label={reviewer ? `Account: ${reviewer}` : "Sign in"}
          title={reviewer ?? "Sign in"}
          onClick={() => open("profile")}
        >
          {reviewer ? (
            <strong>{reviewer[0].toUpperCase()}</strong>
          ) : (
            <UserRound size={16} />
          )}
        </button>
      </div>
    </header>
  );
}
