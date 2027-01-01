"use client";

import { use, useCallback, useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { ArrowLeft, CheckCircle2, ShieldAlert } from "lucide-react";
import {
  AlertStatusBadge,
  OutcomeBadge,
  RiskLevelBadge,
  SimulatedBadge,
} from "@/components/documents/DocumentBadges";
import {
  AdvisoryOnlyNotice,
  AnomalyScorePair,
  ExplanationBarList,
  ReasonCodeList,
  RiskScoreGauge,
} from "@/components/security/RiskVisualizations";
import {
  Badge,
  Button,
  Card,
  CardHeader,
  FieldLabel,
  PageHeader,
  Select,
  Textarea,
} from "@/components/ui/primitives";
import { formatDateTime, formatLabel } from "@/lib/formatters";
import { adminService } from "@/lib/services";
import type { AlertDetailResponse, AlertStatus } from "@/types";

export default function AdminAlertDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);

  const [detail, setDetail] = useState<AlertDetailResponse | null>(null);
  const [nextStatus, setNextStatus] = useState<AlertStatus>("investigating");
  const [note, setNote] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await adminService.getAlertDetail(id);
      setDetail(res);
      setNextStatus(res.alert.status);
      setNote(res.alert.resolution_note ?? "");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Alert not found.");
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleUpdate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setMessage(null);
    setError(null);
    try {
      const res = await adminService.updateAlert(id, {
        status: nextStatus,
        resolution_note: note.trim() || undefined,
      });
      setDetail((prev) => (prev ? { ...prev, alert: res.alert } : prev));
      setMessage(`Alert updated to "${res.alert.status}" and audited (request_id: ${res.request_id}).`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update alert.");
    } finally {
      setSaving(false);
    }
  }

  if (loading) {
    return (
      <Card className="p-8">
        <div className="h-6 w-1/3 animate-pulse rounded bg-[var(--bg-subtle)]" />
        <div className="mt-4 h-44 animate-pulse rounded bg-[var(--bg-subtle)]" />
      </Card>
    );
  }

  if (!detail) {
    return (
      <Card className="p-8 text-center">
        <ShieldAlert className="mx-auto mb-3 h-8 w-8 text-[var(--danger)]" />
        <p className="text-sm font-semibold text-[var(--text-primary)]">Alert Unavailable</p>
        <p className="mt-1 text-xs text-[var(--text-muted)]">{error}</p>
        <Link href="/admin/alerts" className="mt-4 inline-block">
          <Button variant="secondary" size="sm">Back to Alerts</Button>
        </Link>
      </Card>
    );
  }

  const { alert, risk_assessment: assessment, related_events: events } = detail;

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow={`Security Alert · ${alert.id}`}
        title={`Investigation: ${alert.user_display_code}`}
        subtitle={`${alert.department_name} · ${alert.document_title ?? "Account activity"} · Created ${formatDateTime(alert.created_at)}`}
        action={
          <div className="flex flex-wrap items-center gap-2">
            <SimulatedBadge simulated={alert.simulated} />
            <RiskLevelBadge level={alert.severity} />
            <AlertStatusBadge status={alert.status} />
            <Link href="/admin/alerts">
              <Button variant="secondary" size="sm">
                <ArrowLeft className="h-3.5 w-3.5" /> Back
              </Button>
            </Link>
          </div>
        }
      />

      <AdvisoryOnlyNotice />

      <div className="grid gap-6 lg:grid-cols-12">
        <div className="space-y-6 lg:col-span-7">
          <Card>
            <CardHeader
              title="Risk Assessment Breakdown"
              description={
                assessment
                  ? `model: ${assessment.model_version} · schema: ${assessment.feature_schema_version}`
                  : "No linked assessment payload."
              }
              action={
                assessment && (
                  <Badge tone="info" className="font-mono">
                    rec: {assessment.recommendation}
                  </Badge>
                )
              }
            />
            {assessment ? (
              <div className="space-y-6 p-5">
                <div className="grid gap-6 sm:grid-cols-2 sm:items-center">
                  <RiskScoreGauge
                    score={assessment.risk_score}
                    level={assessment.risk_level}
                    simulated={assessment.simulated}
                  />
                  <AnomalyScorePair
                    dailyScore={assessment.daily_anomaly_score}
                    sessionScore={assessment.session_anomaly_score}
                  />
                </div>

                <div>
                  <p className="mb-2 text-xs font-semibold text-[var(--text-primary)]">
                    Reason Codes
                  </p>
                  <ReasonCodeList codes={assessment.reason_codes} />
                </div>

                <div>
                  <p className="mb-2.5 text-xs font-semibold text-[var(--text-primary)]">
                    Feature Contributions (Not Causal Claims)
                  </p>
                  <ExplanationBarList
                    items={assessment.explanation}
                    methodNote={assessment.explanation_method}
                    isModelBacked={
                      assessment.daily_anomaly_score !== null ||
                      assessment.session_anomaly_score !== null
                    }
                  />
                </div>
              </div>
            ) : (
              <p className="p-5 text-xs text-[var(--text-muted)]">
                Detailed risk assessment record unavailable.
              </p>
            )}
          </Card>

          <Card>
            <CardHeader
              title="Related Privacy-Minimized Events"
              description="Metadata only — document contents and cryptographic keys never enter analytics."
            />
            <div className="divide-y divide-[var(--border)]">
              {events.map((evt) => (
                <div key={evt.id} className="flex items-center justify-between gap-3 px-5 py-3">
                  <div>
                    <p className="text-xs font-medium text-[var(--text-primary)]">
                      {formatLabel(evt.event_type)}
                    </p>
                    <p className="font-mono text-[10px] text-[var(--text-muted)]">
                      {formatDateTime(evt.event_time)} · {evt.reason_code} · {evt.device_ref}
                    </p>
                  </div>
                  <OutcomeBadge outcome={evt.outcome} />
                </div>
              ))}
              {events.length === 0 && (
                <p className="px-5 py-6 text-center text-xs text-[var(--text-muted)]">
                  No related activity events found.
                </p>
              )}
            </div>
          </Card>
        </div>

        <div className="space-y-6 lg:col-span-5">
          <Card>
            <CardHeader
              title="Resolution & Triage"
              description="Status changes are audited in the Main Backend."
            />
            <form onSubmit={handleUpdate} className="space-y-4 p-5">
              <div>
                <FieldLabel htmlFor="alert-status">Alert status</FieldLabel>
                <Select
                  id="alert-status"
                  value={nextStatus}
                  onChange={(e) => setNextStatus(e.target.value as AlertStatus)}
                >
                  <option value="open">Open</option>
                  <option value="investigating">Investigating</option>
                  <option value="resolved">Resolved</option>
                </Select>
              </div>
              <div>
                <FieldLabel htmlFor="alert-note">Investigation / resolution note</FieldLabel>
                <Textarea
                  id="alert-note"
                  rows={4}
                  placeholder="Document findings or corrective actions taken (do not include secrets or plaintext)."
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                />
              </div>

              {error && (
                <div className="rounded-lg border border-[var(--danger-border)] bg-[var(--danger-soft)] px-3 py-2 text-xs text-[var(--danger)]">
                  {error}
                </div>
              )}

              {message && (
                <div className="flex items-center gap-2 rounded-lg border border-[var(--success-border)] bg-[var(--success-soft)] px-3 py-2 text-xs text-[var(--success)]">
                  <CheckCircle2 className="h-4 w-4 shrink-0" />
                  <span>{message}</span>
                </div>
              )}

              <Button type="submit" loading={saving} className="w-full">
                Update Alert Status
              </Button>
            </form>
          </Card>

          <Card>
            <CardHeader title="Traceability" />
            <dl className="divide-y divide-[var(--border)] px-5 text-xs">
              <div className="flex justify-between py-2.5">
                <dt className="text-[var(--text-muted)]">Alert ID</dt>
                <dd className="font-mono text-[var(--text-primary)]">{alert.id}</dd>
              </div>
              <div className="flex justify-between py-2.5">
                <dt className="text-[var(--text-muted)]">Assessment Request</dt>
                <dd className="font-mono text-[var(--text-primary)]">
                  {assessment?.request_id ?? "—"}
                </dd>
              </div>
              <div className="flex justify-between py-2.5">
                <dt className="text-[var(--text-muted)]">Resolved By</dt>
                <dd className="text-[var(--text-primary)]">{alert.resolved_by ?? "—"}</dd>
              </div>
              <div className="flex justify-between py-2.5">
                <dt className="text-[var(--text-muted)]">Resolved At</dt>
                <dd className="tabular-nums text-[var(--text-primary)]">
                  {formatDateTime(alert.resolved_at)}
                </dd>
              </div>
            </dl>
          </Card>
        </div>
      </div>
    </div>
  );
}
