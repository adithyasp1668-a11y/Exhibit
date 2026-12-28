import Image from "next/image";
import Link from "next/link";
import { PanelLeftClose, PanelLeftOpen } from "lucide-react";
import { LinkBadge } from "@/components/live/bits";
import { currentSection, destinations } from "./navigation";

export function SidebarNav({
  path,
  collapsed,
  toggle,
  onNavigate,
}: {
  path: string;
  collapsed: boolean;
  toggle?: () => void;
  onNavigate?: () => void;
}) {
  return (
    <div className="rail-content">
      <div className="rail-brand">
        <Link
          href="/overview"
          onClick={onNavigate}
          aria-label="Exhibit overview"
        >
          <Image
            src={collapsed ? "/brand/eye.png" : "/brand/lockup-dark.png"}
            alt="Exhibit"
            width={collapsed ? 36 : 116}
            height={collapsed ? 36 : 22}
            priority
          />
        </Link>
      </div>
      <nav aria-label="Workspace navigation">
        {destinations.map(({ href, icon: Icon, label, hint }) => (
          <div key={href} className={href === "/integrations" ? "rail-divider" : undefined}>
            <Link
              href={href}
              onClick={onNavigate}
              aria-label={label}
              title={hint}
              aria-current={
                currentSection(path).href === href ? "page" : undefined
              }
            >
              <Icon size={18} />
              {!collapsed && label}
            </Link>
          </div>
        ))}
      </nav>
      <div className="rail-footer">
        {!collapsed && <LinkBadge />}
        {toggle && (
          <button
            onClick={toggle}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? (
              <PanelLeftOpen size={17} />
            ) : (
              <PanelLeftClose size={17} />
            )}
          </button>
        )}
      </div>
    </div>
  );
}
