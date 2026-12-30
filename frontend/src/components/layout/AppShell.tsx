"use client";

import { useState, type ReactNode } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  FileKey2,
  FileText,
  Inbox,
  LayoutDashboard,
  LogOut,
  Menu,
  ScrollText,
  ShieldAlert,
  ShieldCheck,
  Upload,
  Users,
  X,
} from "lucide-react";
import { cn } from "@/components/ui/primitives";
import { useAuth } from "@/hooks/useAuth";
import { MockModeBanner } from "./MockModeBanner";

export interface NavItem {
  label: string;
  href: string;
  icon: ReactNode;
  exact?: boolean;
}

export const EMPLOYEE_NAV_ITEMS: NavItem[] = [
  { label: "Workspace", href: "/workspace", icon: <LayoutDashboard className="h-4 w-4" />, exact: true },
  { label: "Documents", href: "/documents", icon: <FileText className="h-4 w-4" /> },
  { label: "Upload Encrypted", href: "/documents/upload", icon: <Upload className="h-4 w-4" />, exact: true },
  { label: "Access Requests", href: "/requests", icon: <Inbox className="h-4 w-4" /> },
  { label: "My Activity", href: "/activity", icon: <Activity className="h-4 w-4" /> },
];

export const ADMIN_NAV_ITEMS: NavItem[] = [
  { label: "Command Center", href: "/admin", icon: <LayoutDashboard className="h-4 w-4" />, exact: true },
  { label: "Security Alerts", href: "/admin/alerts", icon: <ShieldAlert className="h-4 w-4" /> },
  { label: "Access Reviews", href: "/admin/requests", icon: <Inbox className="h-4 w-4" /> },
  { label: "Audit Logs", href: "/admin/audit-logs", icon: <ScrollText className="h-4 w-4" /> },
  { label: "Users & Depts", href: "/admin/users", icon: <Users className="h-4 w-4" /> },
  { label: "Documents", href: "/admin/documents", icon: <FileKey2 className="h-4 w-4" /> },
];

interface AppShellProps {
  theme: "light" | "dark";
  areaLabel: string;
  navItems: NavItem[];
  children: ReactNode;
}

export function AppShell({ theme, areaLabel, navItems, children }: AppShellProps) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, loading, logout } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);

  const isActive = (item: NavItem) => {
    if (item.exact) return pathname === item.href;
    if (item.href === "/documents" && pathname === "/documents/upload") return false;
    return pathname === item.href || pathname.startsWith(`${item.href}/`);
  };

  async function handleLogout() {
    await logout();
    router.replace("/login");
  }

  return (
    <div
      data-theme={theme}
      className="flex min-h-screen bg-[var(--bg)] text-[var(--text-primary)]"
    >
      {/* Mobile overlay */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/50 lg:hidden"
          onClick={() => setMobileOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* Sidebar */}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-[var(--border)] bg-[var(--sidebar-bg)] transition-transform duration-200 lg:static lg:translate-x-0",
          mobileOpen ? "translate-x-0" : "-translate-x-full"
        )}
      >
        <div className="flex h-16 items-center justify-between border-b border-[var(--border)] px-5">
          <Link
            href={theme === "dark" ? "/admin" : "/workspace"}
            className="flex items-center gap-2.5"
          >
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[var(--accent)] text-[var(--accent-text)] shadow-sm">
              <ShieldCheck className="h-4.5 w-4.5" />
            </div>
            <div className="leading-tight">
              <p className="text-sm font-semibold tracking-tight text-[var(--text-primary)]">
                VaultIQ
              </p>
              <p className="text-[10px] font-medium uppercase tracking-wider text-[var(--text-muted)]">
                {areaLabel}
              </p>
            </div>
          </Link>
          <button
            type="button"
            onClick={() => setMobileOpen(false)}
            className="rounded-md p-1 text-[var(--text-muted)] hover:bg-[var(--surface-hover)] lg:hidden"
            aria-label="Close navigation"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4" aria-label="Main navigation">
          {navItems.map((item) => {
            const active = isActive(item);
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setMobileOpen(false)}
                className={cn(
                  "flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
                  active
                    ? "bg-[var(--accent-soft)] text-[var(--accent)] border border-[var(--accent-border)]"
                    : "text-[var(--text-secondary)] border border-transparent hover:bg-[var(--surface-hover)] hover:text-[var(--text-primary)]"
                )}
              >
                {item.icon}
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>

        <div className="border-t border-[var(--border)] p-3">
          <div className="mb-2 rounded-lg border border-[var(--border)] bg-[var(--bg-subtle)] px-3 py-2.5">
            {loading ? (
              <div className="h-8 animate-pulse rounded bg-[var(--border)]" />
            ) : user ? (
              <div className="min-w-0">
                <p className="truncate text-xs font-semibold text-[var(--text-primary)]">
                  {user.name}
                </p>
                <p className="truncate text-[11px] text-[var(--text-muted)]">
                  {user.employee_code} · {user.department_name}
                </p>
              </div>
            ) : (
              <Link href="/login" className="text-xs font-medium text-[var(--accent)] hover:underline">
                Sign in required
              </Link>
            )}
          </div>
          <button
            type="button"
            onClick={handleLogout}
            className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-xs font-medium text-[var(--text-secondary)] transition-colors hover:bg-[var(--surface-hover)] hover:text-[var(--danger)] cursor-pointer"
          >
            <LogOut className="h-3.5 w-3.5" />
            <span>Sign out</span>
          </button>
        </div>
      </aside>

      {/* Main area */}
      <div className="flex min-w-0 flex-1 flex-col">
        <MockModeBanner />
        <header className="sticky top-0 z-20 flex h-14 items-center justify-between gap-4 border-b border-[var(--border)] bg-[var(--surface)]/95 px-4 backdrop-blur sm:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="rounded-lg border border-[var(--border)] p-1.5 text-[var(--text-secondary)] hover:bg-[var(--surface-hover)] lg:hidden"
              aria-label="Open navigation"
            >
              <Menu className="h-4 w-4" />
            </button>
            <span className="text-xs font-medium text-[var(--text-muted)]">
              {theme === "dark" ? "Security Operations Console" : "Protected Document Workspace"}
            </span>
          </div>
          <div className="flex items-center gap-2 text-[11px] text-[var(--text-muted)]">
            <span className="hidden sm:inline rounded-full border border-[var(--border)] bg-[var(--bg-subtle)] px-2.5 py-0.5 font-mono">
              AES-256-GCM
            </span>
            <span className="hidden md:inline rounded-full border border-[var(--border)] bg-[var(--bg-subtle)] px-2.5 py-0.5">
              Default Deny
            </span>
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 lg:px-8">
          {children}
        </main>
      </div>
    </div>
  );
}
