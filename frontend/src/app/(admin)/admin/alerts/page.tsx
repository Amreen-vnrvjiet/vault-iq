"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Search, ShieldAlert } from "lucide-react";
import {
  AlertStatusBadge,
  RiskLevelBadge,
  SimulatedBadge,
} from "@/components/documents/DocumentBadges";
import {
  AdvisoryOnlyNotice,
  ReasonCodeList,
} from "@/components/security/RiskVisualizations";
import {
  Button,
  Card,
  EmptyState,
  Input,
  PageHeader,
  Select,
  SkeletonRow,
} from "@/components/ui/primitives";
import { formatDateTime, formatRiskScore } from "@/lib/formatters";
import { adminService } from "@/lib/services";
import type { AlertStatus, RiskLevel, SecurityAlert } from "@/types";

export default function AdminAlertsPage() {
  const [alerts, setAlerts] = useState<SecurityAlert[]>([]);
  const [severity, setSeverity] = useState<RiskLevel | "all">("all");
  const [status, setStatus] = useState<AlertStatus | "all">("all");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const res = await adminService.listAlerts({
          severity,
          status,
          search: search.trim() || undefined,
          page: 1,
          page_size: 50,
        });
        if (!active) return;
        setAlerts(res.items);
      } catch (err) {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to load alerts.");
      } finally {
        if (active) setLoading(false);
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, [severity, status, search]);

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Anomaly Triage"
        title="Security Alerts"
        subtitle="Inspect risk scores, model versions, and reason codes. Numerical thresholds remain configurable placeholders until validated."
      />

      <AdvisoryOnlyNotice />

      <Card>
        <div className="grid gap-3 border-b border-[var(--border)] p-4 sm:grid-cols-12">
          <div className="relative sm:col-span-6">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--text-muted)]"
              aria-hidden="true"
            />
            <Input
              placeholder="Search employee code, document, or reason code..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="pl-9"
            />
          </div>
          <div className="sm:col-span-3">
            <Select
              aria-label="Filter by severity"
              value={severity}
              onChange={(e) => setSeverity(e.target.value as RiskLevel | "all")}
            >
              <option value="all">All severities</option>
              <option value="high">High</option>
              <option value="medium">Medium</option>
              <option value="low">Low</option>
            </Select>
          </div>
          <div className="sm:col-span-3">
            <Select
              aria-label="Filter by status"
              value={status}
              onChange={(e) => setStatus(e.target.value as AlertStatus | "all")}
            >
              <option value="all">All statuses</option>
              <option value="open">Open</option>
              <option value="investigating">Investigating</option>
              <option value="resolved">Resolved</option>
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
                <th className="px-5 py-3">Subject & Document</th>
                <th className="px-4 py-3">Severity</th>
                <th className="px-4 py-3">Risk Index</th>
                <th className="px-4 py-3">Reason Codes</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Created</th>
                <th className="px-5 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border)]">
              {loading ? (
                <>
                  <SkeletonRow cols={7} />
                  <SkeletonRow cols={7} />
                  <SkeletonRow cols={7} />
                </>
              ) : alerts.length === 0 ? (
                <tr>
                  <td colSpan={7}>
                    <EmptyState
                      icon={<ShieldAlert className="h-5 w-5" />}
                      title="No alerts match these filters"
                      description="Adjust severity, status, or search terms to inspect other alerts."
                    />
                  </td>
                </tr>
              ) : (
                alerts.map((alert) => (
                  <tr key={alert.id} className="hover:bg-[var(--surface-hover)]">
                    <td className="px-5 py-3.5">
                      <div className="flex items-center gap-1.5">
                        <span className="font-mono text-xs font-semibold text-[var(--text-primary)]">
                          {alert.user_display_code}
                        </span>
                        <span className="text-[11px] text-[var(--text-muted)]">
                          ({alert.department_name})
                        </span>
                        <SimulatedBadge simulated={alert.simulated} />
                      </div>
                      <p className="mt-0.5 text-[11px] text-[var(--text-secondary)]">
                        {alert.document_title ?? "—"}
                      </p>
                      <p className="font-mono text-[10px] text-[var(--text-muted)]">
                        model: {alert.model_version}
                      </p>
                    </td>
                    <td className="px-4 py-3.5">
                      <RiskLevelBadge level={alert.severity} />
                    </td>
                    <td className="px-4 py-3.5 tabular-nums font-mono text-xs font-medium text-[var(--text-primary)]">
                      {formatRiskScore(alert.risk_score)}/100
                    </td>
                    <td className="px-4 py-3.5 max-w-xs">
                      <ReasonCodeList codes={alert.reason_codes} />
                    </td>
                    <td className="px-4 py-3.5">
                      <AlertStatusBadge status={alert.status} />
                    </td>
                    <td className="px-4 py-3.5 text-xs text-[var(--text-muted)] tabular-nums">
                      {formatDateTime(alert.created_at)}
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      <Link href={`/admin/alerts/${alert.id}`}>
                        <Button size="sm" variant="secondary">
                          Investigate
                        </Button>
                      </Link>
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
