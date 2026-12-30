"use client";

import { FlaskConical } from "lucide-react";
import { APP_CONFIG } from "@/lib/config";

/**
 * Transparently marks Phase 1 review mock mode so no simulated risk score,
 * alert, or access outcome is ever mistaken for live ML output.
 */
export function MockModeBanner() {
  if (!APP_CONFIG.isMockMode) return null;

  return (
    <div
      role="status"
      className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--warning-border)] bg-[var(--warning-soft)] px-4 py-1.5 text-[11px] text-[var(--warning)]"
    >
      <div className="flex items-center gap-2 font-medium">
        <FlaskConical className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        <span>
          Phase 1 Review Mode — Displaying simulated mock data (not live ML output or backend cryptography).
        </span>
      </div>
      <span className="font-mono text-[10px] opacity-80">NEXT_PUBLIC_DATA_MODE=mock</span>
    </div>
  );
}
