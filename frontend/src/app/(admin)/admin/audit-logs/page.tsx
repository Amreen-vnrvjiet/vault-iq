"use client";

import { useEffect, useState } from "react";
import { Info, ScrollText, Search } from "lucide-react";
import {
  OutcomeBadge,
  SimulatedBadge,
} from "@/components/documents/DocumentBadges";
import {
  Card,
  EmptyState,
  Input,
  PageHeader,
  Select,
  SkeletonRow,
} from "@/components/ui/primitives";
import { formatDateTime } from "@/lib/formatters";
import { adminService } from "@/lib/services";
import type { AuditLogEntry, AuditOutcome } from "@/types";

export default function AdminAuditLogsPage() {
  const [logs, setLogs] = useState<AuditLogEntry[]>([]);
  const [actorQuery, setActorQuery] = useState("");
  const [correlationId, setCorrelationId] = useState("");
  const [outcome, setOutcome] = useState<AuditOutcome | "all">("all");
  const [resourceType, setResourceType] = useState<AuditLogEntry["resource_type"] | "all">("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const res = await adminService.listAuditLogs({
          actor_id: actorQuery.trim() || undefined,
          correlation_id: correlationId.trim() || undefined,
          outcome,
          resource_type: resourceType,
          page: 1,
          page_size: 100,
        });
        if (!active) return;
        setLogs(res.items);
      } catch (err) {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to load audit logs.");
      } finally {
        if (active) setLoading(false);
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, [actorQuery, correlationId, outcome, resourceType]);

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Traceability"
        title="Audit Log Explorer"
        subtitle="Search append-oriented records for logins, uploads, policy changes, access decisions, and admin actions."
      />

      <div className="flex items-start gap-2.5 rounded-lg border border-[var(--border-strong)] bg-[var(--surface)] px-3.5 py-2.5 text-xs text-[var(--text-secondary)]">
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-[var(--accent)]" aria-hidden="true" />
        <p>
          Audit access is restricted to authorized administrators. In this academic prototype, database audit records are append-oriented and are not represented as immutable/tamper-proof evidence.
        </p>
      </div>

      <Card>
        <div className="grid gap-3 border-b border-[var(--border)] p-4 sm:grid-cols-12">
          <div className="relative sm:col-span-4">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--text-muted)]"
              aria-hidden="true"
            />
            <Input
              placeholder="Filter by actor..."
              value={actorQuery}
              onChange={(e) => setActorQuery(e.target.value)}
              className="pl-9"
            />
          </div>
          <div className="sm:col-span-3">
            <Input
              placeholder="Correlation ID..."
              value={correlationId}
              onChange={(e) => setCorrelationId(e.target.value)}
              className="font-mono text-xs"
            />
          </div>
          <div className="sm:col-span-2">
            <Select
              aria-label="Filter by outcome"
              value={outcome}
              onChange={(e) => setOutcome(e.target.value as AuditOutcome | "all")}
            >
              <option value="all">All outcomes</option>
              <option value="allowed">Allowed</option>
              <option value="success">Success</option>
              <option value="step_up">Step-up</option>
              <option value="restricted">Restricted</option>
              <option value="denied">Denied</option>
              <option value="failed">Failed</option>
            </Select>
          </div>
          <div className="sm:col-span-3">
            <Select
              aria-label="Filter by resource type"
              value={resourceType}
              onChange={(e) =>
                setResourceType(e.target.value as AuditLogEntry["resource_type"] | "all")
              }
            >
              <option value="all">All resources</option>
              <option value="document">Document</option>
              <option value="policy">Policy</option>
              <option value="access_request">Access Request</option>
              <option value="alert">Alert</option>
              <option value="user">User</option>
              <option value="department">Department</option>
              <option value="session">Session</option>
            </Select>
          </div>
        </div>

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
                <th className="px-4 py-3">Actor</th>
                <th className="px-4 py-3">Action</th>
                <th className="px-4 py-3">Resource</th>
                <th className="px-4 py-3">Outcome</th>
                <th className="px-4 py-3">Reason Code</th>
                <th className="px-5 py-3">Correlation ID</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border)]">
              {loading ? (
                <>
                  <SkeletonRow cols={7} />
                  <SkeletonRow cols={7} />
                  <SkeletonRow cols={7} />
                </>
              ) : logs.length === 0 ? (
                <tr>
                  <td colSpan={7}>
                    <EmptyState
                      icon={<ScrollText className="h-5 w-5" />}
                      title="No audit records found"
                      description="Try clearing your search filters to view recorded security events."
                    />
                  </td>
                </tr>
              ) : (
                logs.map((entry) => (
                  <tr key={entry.id} className="hover:bg-[var(--surface-hover)]">
                    <td className="px-5 py-3 text-xs text-[var(--text-muted)] tabular-nums">
                      {formatDateTime(entry.timestamp)}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-1.5">
                        <span className="text-xs text-[var(--text-primary)]">
                          {entry.actor_label}
                        </span>
                        <SimulatedBadge simulated={entry.simulated} />
                      </div>
                    </td>
                    <td className="px-4 py-3 font-mono text-[11px] text-[var(--text-secondary)]">
                      {entry.action}
                    </td>
                    <td className="px-4 py-3 font-mono text-[11px] text-[var(--text-muted)]">
                      {entry.resource_type}:{entry.resource_id}
                    </td>
                    <td className="px-4 py-3">
                      <OutcomeBadge outcome={entry.outcome} />
                    </td>
                    <td className="px-4 py-3 font-mono text-[11px] text-[var(--text-muted)]">
                      {entry.reason_code}
                    </td>
                    <td className="px-5 py-3 font-mono text-[11px] text-[var(--accent)]">
                      {entry.correlation_id}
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
