"use client";

import { useEffect, useState } from "react";
import { Activity } from "lucide-react";
import {
  OutcomeBadge,
  SimulatedBadge,
} from "@/components/documents/DocumentBadges";
import {
  Card,
  EmptyState,
  PageHeader,
  Select,
  SkeletonRow,
} from "@/components/ui/primitives";
import { formatDateTime, formatLabel } from "@/lib/formatters";
import { authService } from "@/lib/services";
import type { ActivityEvent } from "@/types";

export default function EmployeeActivityPage() {
  const [events, setEvents] = useState<ActivityEvent[]>([]);
  const [outcome, setOutcome] = useState<ActivityEvent["outcome"] | "all">("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const res = await authService.getMyActivity({ outcome, page: 1, page_size: 50 });
        if (!active) return;
        setEvents(res.items);
      } catch (err) {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to load activity history.");
      } finally {
        if (active) setLoading(false);
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, [outcome]);

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Personal History"
        title="My Access Activity"
        subtitle="Privacy-minimized record of your sign-ins, uploads, and document access outcomes. No document contents or secrets are logged."
        action={
          <div className="w-44">
            <Select
              aria-label="Filter by outcome"
              value={outcome}
              onChange={(e) => setOutcome(e.target.value as ActivityEvent["outcome"] | "all")}
            >
              <option value="all">All outcomes</option>
              <option value="allowed">Allowed</option>
              <option value="step_up">Step-up</option>
              <option value="restricted">Restricted</option>
              <option value="denied">Denied</option>
              <option value="failed">Failed</option>
            </Select>
          </div>
        }
      />

      <Card>
        {error && (
          <div className="m-4 rounded-lg border border-[var(--danger-border)] bg-[var(--danger-soft)] px-4 py-3 text-xs text-[var(--danger)]">
            {error}
          </div>
        )}
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-[var(--border)] bg-[var(--bg-subtle)] text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                <th className="px-5 py-3">Timestamp</th>
                <th className="px-4 py-3">Event</th>
                <th className="px-4 py-3">Document</th>
                <th className="px-4 py-3">Outcome</th>
                <th className="px-4 py-3">Reason Code</th>
                <th className="px-5 py-3">Device Ref</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border)]">
              {loading ? (
                <>
                  <SkeletonRow cols={6} />
                  <SkeletonRow cols={6} />
                  <SkeletonRow cols={6} />
                </>
              ) : events.length === 0 ? (
                <tr>
                  <td colSpan={6}>
                    <EmptyState
                      icon={<Activity className="h-5 w-5" />}
                      title="No activity recorded"
                      description="Document accesses, policy actions, and sign-ins will appear here."
                    />
                  </td>
                </tr>
              ) : (
                events.map((evt) => (
                  <tr key={evt.id} className="hover:bg-[var(--surface-hover)]">
                    <td className="px-5 py-3.5 text-xs text-[var(--text-muted)] tabular-nums">
                      {formatDateTime(evt.event_time)}
                    </td>
                    <td className="px-4 py-3.5">
                      <div className="flex items-center gap-1.5">
                        <span className="text-xs font-medium text-[var(--text-primary)]">
                          {formatLabel(evt.event_type)}
                        </span>
                        <SimulatedBadge simulated={evt.simulated} />
                      </div>
                    </td>
                    <td className="px-4 py-3.5 text-xs text-[var(--text-secondary)]">
                      {evt.document_title ?? "—"}
                    </td>
                    <td className="px-4 py-3.5">
                      <OutcomeBadge outcome={evt.outcome} />
                    </td>
                    <td className="px-4 py-3.5 font-mono text-[11px] text-[var(--text-muted)]">
                      {evt.reason_code}
                    </td>
                    <td className="px-5 py-3.5 font-mono text-[11px] text-[var(--text-muted)]">
                      {evt.device_ref}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
