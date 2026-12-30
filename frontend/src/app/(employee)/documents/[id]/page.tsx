"use client";

import { use, useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Download,
  Eye,
  Send,
  Settings2,
  ShieldAlert,
  ShieldOff,
} from "lucide-react";
import {
  EncryptionMetaChip,
  SensitivityBadge,
  SimulatedBadge,
} from "@/components/documents/DocumentBadges";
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
import { useAuth } from "@/hooks/useAuth";
import { formatBytes, formatDate, formatDateTime, formatRiskScore } from "@/lib/formatters";
import { documentService, requestService } from "@/lib/services";
import type {
  DocumentAccessOutcome,
  DocumentOperation,
  DocumentSummary,
} from "@/types";

export default function DocumentDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const { user } = useAuth();

  const [doc, setDoc] = useState<DocumentSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [activeOp, setActiveOp] = useState<DocumentOperation | null>(null);
  const [outcome, setOutcome] = useState<DocumentAccessOutcome | null>(null);
  const [previewText, setPreviewText] = useState<string | null>(null);

  const [requestOp, setRequestOp] = useState<DocumentOperation>("read");
  const [justification, setJustification] = useState("");
  const [submittingReq, setSubmittingReq] = useState(false);
  const [reqConfirmation, setReqConfirmation] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      setLoadError(null);
      try {
        const loaded = await documentService.getDocument(id);
        if (!active) return;
        setDoc(loaded);
      } catch (err) {
        if (!active) return;
        setLoadError(err instanceof Error ? err.message : "Could not load document metadata.");
      } finally {
        if (active) setLoading(false);
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, [id]);

  async function handleAccess(operation: DocumentOperation) {
    setActiveOp(operation);
    setOutcome(null);
    setPreviewText(null);
    try {
      const res = await documentService.requestAccess(id, { operation });
      setOutcome(res.outcome);

      if (res.outcome.decision === "allow" && res.blob) {
        if (operation === "download") {
          const url = URL.createObjectURL(res.blob);
          const anchor = document.createElement("a");
          anchor.href = url;
          anchor.download = res.outcome.file_name ?? doc?.file_name ?? "vaultiq-document";
          document.body.appendChild(anchor);
          anchor.click();
          anchor.remove();
          URL.revokeObjectURL(url);
        } else if (res.blob.type.startsWith("text/")) {
          setPreviewText(await res.blob.text());
        } else {
          setPreviewText(`Authenticated file stream received (${res.blob.type}, ${formatBytes(res.blob.size)}).`);
        }
      }
    } catch (err) {
      setOutcome({
        decision: "deny",
        operation,
        request_id: "unknown",
        reason_code: "REQUEST_FAILED",
        message: err instanceof Error ? err.message : "Access request failed safely.",
      });
    } finally {
      setActiveOp(null);
    }
  }

  async function handleSubmitAccessRequest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmittingReq(true);
    setReqConfirmation(null);
    try {
      const created = await requestService.createRequest(id, {
        operation: requestOp,
        justification: justification.trim() || undefined,
      });
      setJustification("");
      setReqConfirmation(`Request ${created.id} submitted for owner/administrator review.`);
    } catch (err) {
      setReqConfirmation(err instanceof Error ? err.message : "Failed to submit access request.");
    } finally {
      setSubmittingReq(false);
    }
  }

  if (loading) {
    return (
      <Card className="p-8">
        <div className="h-6 w-1/3 animate-pulse rounded bg-[var(--bg-subtle)]" />
        <div className="mt-4 h-24 animate-pulse rounded bg-[var(--bg-subtle)]" />
      </Card>
    );
  }

  if (loadError || !doc) {
    return (
      <Card className="p-8 text-center">
        <ShieldOff className="mx-auto mb-3 h-8 w-8 text-[var(--danger)]" />
        <h1 className="text-base font-semibold text-[var(--text-primary)]">
          Document Unavailable
        </h1>
        <p className="mt-1 text-xs text-[var(--text-muted)]">
          {loadError ?? "You do not have permission to view this document metadata."}
        </p>
        <Link href="/documents" className="mt-4 inline-block">
          <Button variant="secondary" size="sm">
            Back to Documents
          </Button>
        </Link>
      </Card>
    );
  }

  const canManagePolicy = user && (user.role === "admin" || doc.owner_id === user.id);

  const outcomeStyles: Record<
    DocumentAccessOutcome["decision"],
    { border: string; bg: string; text: string; icon: React.ReactNode; title: string }
  > = {
    allow: {
      border: "border-[var(--success-border)]",
      bg: "bg-[var(--success-soft)]",
      text: "text-[var(--success)]",
      icon: <CheckCircle2 className="h-5 w-5" />,
      title: "Access Permitted & Authenticated",
    },
    step_up: {
      border: "border-[var(--warning-border)]",
      bg: "bg-[var(--warning-soft)]",
      text: "text-[var(--warning)]",
      icon: <ShieldAlert className="h-5 w-5" />,
      title: "Additional Verification (Step-Up) Required",
    },
    restrict: {
      border: "border-[var(--danger-border)]",
      bg: "bg-[var(--danger-soft)]",
      text: "text-[var(--danger)]",
      icon: <ShieldAlert className="h-5 w-5" />,
      title: "Request Restricted by Risk Policy",
    },
    deny: {
      border: "border-[var(--danger-border)]",
      bg: "bg-[var(--danger-soft)]",
      text: "text-[var(--danger)]",
      icon: <ShieldOff className="h-5 w-5" />,
      title: "Access Denied by Policy",
    },
    decryption_failed: {
      border: "border-[var(--danger-border)]",
      bg: "bg-[var(--danger-soft)]",
      text: "text-[var(--danger)]",
      icon: <AlertTriangle className="h-5 w-5" />,
      title: "Decryption Failed Closed",
    },
    risk_unavailable: {
      border: "border-[var(--warning-border)]",
      bg: "bg-[var(--warning-soft)]",
      text: "text-[var(--warning)]",
      icon: <AlertTriangle className="h-5 w-5" />,
      title: "Risk Service Unavailable — Safe Fallback Applied",
    },
  };

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow={`Document · ${doc.id}`}
        title={doc.title}
        subtitle={doc.description ?? "No description provided."}
        action={
          <>
            <Link href="/documents">
              <Button variant="secondary">
                <ArrowLeft className="h-4 w-4" /> Library
              </Button>
            </Link>
            {canManagePolicy && (
              <Link href={`/documents/${doc.id}/policy`}>
                <Button variant="secondary">
                  <Settings2 className="h-4 w-4" /> Manage Policy
                </Button>
              </Link>
            )}
          </>
        }
      />

      <div className="grid gap-6 lg:grid-cols-12">
        <div className="space-y-6 lg:col-span-8">
          <Card>
            <CardHeader
              title="Authenticated Retrieval"
              description="Every read or download request evaluates policy first, then risk assessment, then AES-256-GCM decryption in the Main Backend."
            />
            <div className="space-y-4 p-5">
              <div className="flex flex-wrap gap-3">
                <Button
                  loading={activeOp === "read"}
                  disabled={activeOp !== null}
                  onClick={() => handleAccess("read")}
                >
                  <Eye className="h-4 w-4" /> Request View (Read)
                </Button>
                <Button
                  variant="secondary"
                  loading={activeOp === "download"}
                  disabled={activeOp !== null}
                  onClick={() => handleAccess("download")}
                >
                  <Download className="h-4 w-4" /> Request Download
                </Button>
              </div>

              {outcome && (
                <div
                  role="status"
                  className={`rounded-xl border p-4 ${outcomeStyles[outcome.decision].border} ${outcomeStyles[outcome.decision].bg}`}
                >
                  <div className={`flex items-start gap-3 ${outcomeStyles[outcome.decision].text}`}>
                    <div className="mt-0.5 shrink-0">{outcomeStyles[outcome.decision].icon}</div>
                    <div className="min-w-0 flex-1 space-y-1.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="text-sm font-semibold">
                          {outcomeStyles[outcome.decision].title}
                        </p>
                        <SimulatedBadge simulated={outcome.simulated} />
                      </div>
                      <p className="text-xs opacity-90">{outcome.message}</p>
                      <div className="flex flex-wrap gap-2 pt-1 font-mono text-[10px] opacity-85">
                        <span>reason: {outcome.reason_code}</span>
                        <span>·</span>
                        <span>request_id: {outcome.request_id}</span>
                        {outcome.risk_score !== undefined && (
                          <>
                            <span>·</span>
                            <span>risk_index: {formatRiskScore(outcome.risk_score)}/100 ({outcome.risk_level})</span>
                          </>
                        )}
                        {outcome.model_version && (
                          <>
                            <span>·</span>
                            <span>model: {outcome.model_version}</span>
                          </>
                        )}
                      </div>
                    </div>
                  </div>
                </div>
              )}

              {previewText && (
                <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-subtle)] p-4">
                  <p className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                    Authenticated Read Preview
                  </p>
                  <pre className="overflow-x-auto whitespace-pre-wrap font-mono text-xs text-[var(--text-primary)]">
                    {previewText}
                  </pre>
                </div>
              )}
            </div>
          </Card>

          <Card>
            <CardHeader
              title="Request Access"
              description="Need permission or approval? Submit a formal request to the document owner or administrator."
            />
            <form onSubmit={handleSubmitAccessRequest} className="space-y-4 p-5">
              <div className="grid gap-4 sm:grid-cols-3">
                <div>
                  <FieldLabel htmlFor="req-op">Requested operation</FieldLabel>
                  <Select
                    id="req-op"
                    value={requestOp}
                    onChange={(e) => setRequestOp(e.target.value as DocumentOperation)}
                  >
                    <option value="read">Read (View)</option>
                    <option value="download">Download</option>
                  </Select>
                </div>
                <div className="sm:col-span-2">
                  <FieldLabel htmlFor="req-just" hint="Optional">
                    Business justification
                  </FieldLabel>
                  <Textarea
                    id="req-just"
                    rows={2}
                    placeholder="Briefly explain why you need access to this document."
                    value={justification}
                    onChange={(e) => setJustification(e.target.value)}
                  />
                </div>
              </div>
              {reqConfirmation && (
                <p className="rounded-lg border border-[var(--info-border)] bg-[var(--info-soft)] px-3 py-2 text-xs text-[var(--info)]">
                  {reqConfirmation}
                </p>
              )}
              <Button type="submit" variant="secondary" loading={submittingReq}>
                <Send className="h-3.5 w-3.5" /> Submit Access Request
              </Button>
            </form>
          </Card>
        </div>

        <div className="space-y-6 lg:col-span-4">
          <Card>
            <CardHeader title="Security & File Metadata" description="Encryption keys and storage paths are never exposed." />
            <dl className="divide-y divide-[var(--border)] px-5 text-xs">
              <div className="flex items-center justify-between py-3">
                <dt className="text-[var(--text-muted)]">Sensitivity</dt>
                <dd><SensitivityBadge level={doc.sensitivity} /></dd>
              </div>
              <div className="flex items-center justify-between gap-2 py-3">
                <dt className="text-[var(--text-muted)]">Protection</dt>
                <dd><EncryptionMetaChip algorithm={doc.algorithm} keyVersion={doc.key_version} /></dd>
              </div>
              <div className="flex items-center justify-between py-3">
                <dt className="text-[var(--text-muted)]">Default Policy</dt>
                <dd><Badge tone="danger">DENY</Badge></dd>
              </div>
              <div className="flex items-center justify-between py-3">
                <dt className="text-[var(--text-muted)]">Approval Required</dt>
                <dd className="font-medium text-[var(--text-primary)]">
                  {doc.policy_summary.approval_required ? "Yes" : "No"}
                </dd>
              </div>
              <div className="flex items-center justify-between py-3">
                <dt className="text-[var(--text-muted)]">Policy Expiry</dt>
                <dd className="text-[var(--text-primary)]">{formatDate(doc.policy_summary.expires_at)}</dd>
              </div>
              <div className="flex items-center justify-between py-3">
                <dt className="text-[var(--text-muted)]">Owner</dt>
                <dd className="font-medium text-[var(--text-primary)]">{doc.owner_name}</dd>
              </div>
              <div className="flex items-center justify-between gap-2 py-3">
                <dt className="text-[var(--text-muted)]">File</dt>
                <dd className="truncate font-mono text-[11px] text-[var(--text-primary)]">{doc.file_name}</dd>
              </div>
              <div className="flex items-center justify-between py-3">
                <dt className="text-[var(--text-muted)]">Size</dt>
                <dd className="tabular-nums text-[var(--text-primary)]">{formatBytes(doc.file_size_bytes)}</dd>
              </div>
              <div className="flex items-center justify-between py-3">
                <dt className="text-[var(--text-muted)]">Last Updated</dt>
                <dd className="tabular-nums text-[var(--text-primary)]">{formatDateTime(doc.updated_at)}</dd>
              </div>
            </dl>
          </Card>
        </div>
      </div>
    </div>
  );
}
