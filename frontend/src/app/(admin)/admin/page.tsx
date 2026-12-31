"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { DonutChart } from "@/components/charts/DonutChart";
import {
  ArrowRight,
  Inbox,
  Radio,
  ShieldAlert,
  ShieldBan,
  ShieldCheck,
} from "lucide-react";
import {
  AlertStatusBadge,
  OutcomeBadge,
  RiskLevelBadge,
  SimulatedBadge,
} from "@/components/documents/DocumentBadges";
import {
  AdvisoryOnlyNotice,
  ServiceHealthPill,
} from "@/components/security/RiskVisualizations";
import {
  Badge,
  Button,
  Card,
  CardHeader,
  PageHeader,
  StatCard,
} from "@/components/ui/primitives";
import { useAlertsStream } from "@/hooks/useAlertsStream";
import { APP_CONFIG } from "@/lib/config";
import { formatRelativeTime, formatRiskScore } from "@/lib/formatters";
import { adminService, requestService } from "@/lib/services";
import type {
  AlertSocketEvent,
  AuditLogEntry,
  SecurityAlert,
  SystemHealthResponse,
} from "@/types";

export default function AdminDashboardPage() {
  const [alerts, setAlerts] = useState<SecurityAlert[]>([]);
  const [audits, setAudits] = useState<AuditLogEntry[]>([]);
  const [pendingReviews, setPendingReviews] = useState(0);
  const [health, setHealth] = useState<SystemHealthResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [alertRes, auditRes, reqRes, sysHealth] = await Promise.all([
        adminService.listAlerts({ page: 1, page_size: 20 }),
        adminService.listAuditLogs({ page: 1, page_size: 8 }),
        requestService.listRequests({ scope: "all", status: "pending", page: 1, page_size: 20 }),
        adminService.getSystemHealth(),
      ]);
      setAlerts(alertRes.items);
      setAudits(auditRes.items);
      setPendingReviews(reqRes.total);
      setHealth(sysHealth);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load security overview.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleSocketEvent = useCallback(
    (evt: AlertSocketEvent) => {
      if (evt.type === "alert.created" || evt.type === "alert.updated") {
        void load();
      }
    },
    [load]
  );

  const wsState = useAlertsStream(!APP_CONFIG.isMockMode, handleSocketEvent);

  const openAlerts = alerts.filter((a) => a.status !== "resolved").length;
  const highAlerts = alerts.filter((a) => a.severity === "high" && a.status !== "resolved").length;
  const restrictedOrDenied = audits.filter(
    (e) => e.outcome === "denied" || e.outcome === "restricted"
  ).length;

  return (
    <div className="admin-dashboard space-y-6">
      <PageHeader
        eyebrow="Security Operations"
        title="VaultIQ Command Center"
        subtitle="Monitor behavioural risk alerts, access decisions, audit events, and service readiness."
        action={
          <div className="flex items-center gap-2">
            <Badge tone={wsState === "open" ? "success" : "neutral"}>
              <Radio className="h-3 w-3" aria-hidden="true" />
              {APP_CONFIG.isMockMode
                ? "WS Stream: Inactive (mock mode)"
                : `WS Stream: ${wsState}`}
            </Badge>
            <Link href="/admin/alerts">
              <Button size="sm">Triage Alerts</Button>
            </Link>
          </div>
        }
      />

      <AdvisoryOnlyNotice />

      {error && (
        <div className="rounded-xl border border-[var(--danger-border)] bg-[var(--danger-soft)] px-4 py-3 text-xs text-[var(--danger)]">
          {error}
        </div>
      )}

      <div className="dashboard-kpis grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Open Alerts"
          value={loading ? "—" : openAlerts}
          hint="Open or investigating"
          icon={<ShieldAlert className="h-4.5 w-4.5" />}
          tone="warning"
        />
        <StatCard
          label="High Severity"
          value={loading ? "—" : highAlerts}
          hint="Requires admin review"
          icon={<ShieldBan className="h-4.5 w-4.5" />}
          tone="danger"
        />
        <StatCard
          label="Pending Reviews"
          value={loading ? "—" : pendingReviews}
          hint="Access requests awaiting action"
          icon={<Inbox className="h-4.5 w-4.5" />}
          tone="accent"
        />
        <StatCard
          label="Recent Denies"
          value={loading ? "—" : restrictedOrDenied}
          hint="Policy denies or risk holds"
          icon={<ShieldCheck className="h-4.5 w-4.5" />}
          tone="info"
        />
      </div>

      <div className="dashboard-panels grid gap-6 lg:grid-cols-12">
        <Card className="dashboard-panel lg:col-span-8">
          <CardHeader
            title="Recent Security Alerts"
            description="Advisory anomaly alerts generated from privacy-minimized behavioural features."
            action={
              <Link
                href="/admin/alerts"
                className="inline-flex items-center gap-1 text-xs font-medium text-[var(--accent)] hover:underline"
              >
                View all <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            }
          />
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-[var(--border)] bg-[var(--bg-subtle)] text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                  <th className="px-5 py-2.5">Subject</th>
                  <th className="px-4 py-2.5">Severity</th>
                  <th className="px-4 py-2.5">Risk Index</th>
                  <th className="px-4 py-2.5">Status</th>
                  <th className="px-5 py-2.5 text-right">Inspect</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border)]">
                {alerts.slice(0, 5).map((alert) => (
                  <tr key={alert.id} className="hover:bg-[var(--surface-hover)]">
                    <td className="px-5 py-3">
                      <div className="flex items-center gap-1.5">
                        <span className="font-mono text-xs font-medium text-[var(--text-primary)]">
                          {alert.user_display_code}
                        </span>
                        <SimulatedBadge simulated={alert.simulated} />
                      </div>
                      <p className="text-[11px] text-[var(--text-muted)]">
                        {alert.document_title ?? "Account activity"} · {formatRelativeTime(alert.created_at)}
                      </p>
                    </td>
                    <td className="px-4 py-3">
                      <RiskLevelBadge level={alert.severity} />
                    </td>
                    <td className="px-4 py-3 tabular-nums font-mono text-xs text-[var(--text-primary)]">
                      {formatRiskScore(alert.risk_score)}/100
                    </td>
                    <td className="px-4 py-3">
                      <AlertStatusBadge status={alert.status} />
                    </td>
                    <td className="px-5 py-3 text-right">
                      <Link href={`/admin/alerts/${alert.id}`}>
                        <Button size="sm" variant="ghost">
                          Details
                        </Button>
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        <Card className="dashboard-panel lg:col-span-4">
          <CardHeader
            title="Service Health"
            description="Main API orchestrates Risk API checks server-side."
          />
          <div className="space-y-2.5 p-5">
            {health ? (
              <>
                <ServiceHealthPill
                  label="Main Backend API"
                  status={health.main_api.status}
                  detail={health.main_api.service}
                />
                <ServiceHealthPill label="PostgreSQL" status={health.database.status} />
                <ServiceHealthPill
                  label="Risk Intelligence API"
                  status={health.risk_service.status}
                  detail={health.risk_service.model_version}
                />
                <DonutChart
                  variant="neon"
                  title="Service Status Breakdown"
                  description="Number of services by reported status in this snapshot."
                  data={([
                    { status: "ok", label: "Healthy", color: "#22C55E" },
                    { status: "degraded", label: "Degraded", color: "#F59E0B" },
                    { status: "unavailable", label: "Unavailable", color: "#EF4444" },
                  ] as const).map(({ status, label, color }) => ({
                    label,
                    color,
                    value: [health.main_api, health.database, health.risk_service]
                      .filter((service) => service.status === status).length,
                  }))}
                />
                {health.simulated && (
                  <p className="pt-1 text-[11px] text-[var(--warning)]">
                    Simulated health snapshot — live Risk API is not connected in mock mode.
                  </p>
                )}
              </>
            ) : (
              <div className="space-y-2">
                <div className="h-9 animate-pulse rounded-lg bg-[var(--bg-subtle)]" />
                <div className="h-9 animate-pulse rounded-lg bg-[var(--bg-subtle)]" />
                <div className="h-9 animate-pulse rounded-lg bg-[var(--bg-subtle)]" />
              </div>
            )}
          </div>
        </Card>
      </div>

      <Card className="dashboard-panel">
        <CardHeader
          title="Recent Audit Trail"
          description="Append-oriented event log linked by correlation ID."
          action={
            <Link
              href="/admin/audit-logs"
              className="inline-flex items-center gap-1 text-xs font-medium text-[var(--accent)] hover:underline"
            >
              Open explorer <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          }
        />
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-[var(--border)] bg-[var(--bg-subtle)] text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                <th className="px-5 py-2.5">Actor</th>
                <th className="px-4 py-2.5">Action</th>
                <th className="px-4 py-2.5">Resource</th>
                <th className="px-4 py-2.5">Outcome</th>
                <th className="px-5 py-2.5">Correlation ID</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border)]">
              {audits.map((entry) => (
                <tr key={entry.id} className="hover:bg-[var(--surface-hover)]">
                  <td className="px-5 py-3 text-xs text-[var(--text-primary)]">
                    {entry.actor_label}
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
                  <td className="px-5 py-3 font-mono text-[11px] text-[var(--text-muted)]">
                    {entry.correlation_id}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
