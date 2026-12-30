"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Check, Inbox, X } from "lucide-react";
import {
  RequestStatusBadge,
  SensitivityBadge,
} from "@/components/documents/DocumentBadges";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  PageHeader,
  Select,
  SkeletonRow,
} from "@/components/ui/primitives";
import { formatDateTime } from "@/lib/formatters";
import { requestService } from "@/lib/services";
import type { AccessRequest, AccessRequestStatus } from "@/types";

export default function AdminRequestsPage() {
  const [requests, setRequests] = useState<AccessRequest[]>([]);
  const [status, setStatus] = useState<AccessRequestStatus | "all">("all");
  const [loading, setLoading] = useState(true);
  const [reviewingId, setReviewingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await requestService.listRequests({
        scope: "all",
        status,
        page: 1,
        page_size: 50,
      });
      setRequests(res.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load access requests.");
    } finally {
      setLoading(false);
    }
  }, [status]);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleReview(requestId: string, decision: "approved" | "rejected") {
    setReviewingId(requestId);
    setError(null);
    try {
      await requestService.reviewRequest(requestId, {
        decision,
        review_note:
          decision === "approved"
            ? "Approved by administrator review."
            : "Rejected by administrator review.",
      });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to review access request.");
    } finally {
      setReviewingId(null);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Authorization Governance"
        title="Access Request Reviews"
        subtitle="Review organization-wide access requests. Every decision is audited in the Main Backend."
        action={
          <div className="w-40">
            <Select
              aria-label="Filter by status"
              value={status}
              onChange={(e) => setStatus(e.target.value as AccessRequestStatus | "all")}
            >
              <option value="all">All statuses</option>
              <option value="pending">Pending</option>
              <option value="approved">Approved</option>
              <option value="rejected">Rejected</option>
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
                <th className="px-5 py-3">Document</th>
                <th className="px-4 py-3">Requester</th>
                <th className="px-4 py-3">Operation</th>
                <th className="px-4 py-3">Justification</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Submitted</th>
                <th className="px-5 py-3 text-right">Decision</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border)]">
              {loading ? (
                <>
                  <SkeletonRow cols={7} />
                  <SkeletonRow cols={7} />
                </>
              ) : requests.length === 0 ? (
                <tr>
                  <td colSpan={7}>
                    <EmptyState
                      icon={<Inbox className="h-5 w-5" />}
                      title="No access requests"
                      description="No requests match the selected status filter."
                    />
                  </td>
                </tr>
              ) : (
                requests.map((req) => (
                  <tr key={req.id} className="hover:bg-[var(--surface-hover)]">
                    <td className="px-5 py-3.5">
                      <Link
                        href={`/documents/${req.document_id}`}
                        className="font-medium text-[var(--text-primary)] hover:text-[var(--accent)]"
                      >
                        {req.document_title}
                      </Link>
                      <div className="mt-1">
                        <SensitivityBadge level={req.document_sensitivity} />
                      </div>
                    </td>
                    <td className="px-4 py-3.5">
                      <p className="text-xs font-medium text-[var(--text-primary)]">
                        {req.requester_name}
                      </p>
                      <p className="text-[11px] text-[var(--text-muted)]">
                        {req.requester_department}
                      </p>
                    </td>
                    <td className="px-4 py-3.5">
                      <Badge tone="accent">{req.operation}</Badge>
                    </td>
                    <td className="px-4 py-3.5 max-w-xs text-xs text-[var(--text-secondary)]">
                      {req.justification ?? "—"}
                    </td>
                    <td className="px-4 py-3.5">
                      <RequestStatusBadge status={req.status} />
                    </td>
                    <td className="px-4 py-3.5 text-xs text-[var(--text-muted)] tabular-nums">
                      {formatDateTime(req.created_at)}
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      {req.status === "pending" ? (
                        <div className="flex justify-end gap-1.5">
                          <Button
                            size="sm"
                            variant="secondary"
                            loading={reviewingId === req.id}
                            onClick={() => handleReview(req.id, "approved")}
                          >
                            <Check className="h-3.5 w-3.5 text-[var(--success)]" /> Approve
                          </Button>
                          <Button
                            size="sm"
                            variant="danger"
                            disabled={reviewingId === req.id}
                            onClick={() => handleReview(req.id, "rejected")}
                          >
                            <X className="h-3.5 w-3.5" /> Reject
                          </Button>
                        </div>
                      ) : (
                        <span className="text-[11px] text-[var(--text-muted)]">
                          Reviewed by {req.reviewer_name ?? "—"}
                        </span>
                      )}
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
