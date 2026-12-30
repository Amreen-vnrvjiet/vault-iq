"use client";

import type { ReactNode } from "react";
import { ADMIN_NAV_ITEMS, AppShell } from "@/components/layout/AppShell";

export default function AdminLayout({ children }: { children: ReactNode }) {
  return (
    <AppShell theme="dark" areaLabel="Admin Security Console" navItems={ADMIN_NAV_ITEMS}>
      {children}
    </AppShell>
  );
}
