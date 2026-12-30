"use client";

import type { ReactNode } from "react";
import { AppShell, EMPLOYEE_NAV_ITEMS } from "@/components/layout/AppShell";

export default function EmployeeLayout({ children }: { children: ReactNode }) {
  return (
    <AppShell theme="light" areaLabel="Employee Workspace" navItems={EMPLOYEE_NAV_ITEMS}>
      {children}
    </AppShell>
  );
}
