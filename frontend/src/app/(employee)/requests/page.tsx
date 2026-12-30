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
  SkeletonRow,
} from "@/components/ui/primitives";
import { formatDateTime } from "@/lib/formatters";
import { requestService } from "@/lib/services";
import type { AccessRequest } from "@/types";

export default function EmployeeRequestsPage() {
  const [scope, setScope] = useState<"mine" | "incoming">("mine");
  const [requests, setRequests] = useState<AccessRequest[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reviewingId, setReviewingId] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await requestService.listRequests({ scope, page: 1, page_size: 50 });
      setRequests(res.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load access requests.");
    } finally {
      setLoading(false);
    }
  }, [scope]);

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
            ? "Approved by document owner."
            : "Rejected by document owner.",
      });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Review action failed.");
    } finally {
      setReviewingId(null);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Access Workflow"
        title="Access Requests"
        subtitle="Track requests you submitted and review incoming requests for documents you own."
      />

      <Card>
        <div className="flex gap-2 border-b border-[var(--border)] px-5 py-3">
          {(["mine", "incoming"] as const).map((tab) => (
            <button
              key={tab}
              type="button"
              onClick={() => setScope(tab)}
              className={`rounded-lg px-3.5 py-1.5 text-xs font-medium transition-colors cursor-pointer ${
                scope === tab
                  ? "bg-[var(--accent-soft)] text-[var(--accent)] border border-[var(--accent-border)]"
                  : "text-[var(--text-secondary)] border border-transparent hover:bg-[var(--surface-hover)]"
              }`}
            >
              {tab === "mine" ? "My Submitted Requests" : "Incoming Reviews (Owned Docs)"}
            </button>
          ))}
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
                <th className="px-5 py-3">Document</th>
                <th className="px-4 py-3">Requester</th>
                <th className="px-4 py-3">Operation</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Submitted</th>
                <th className="px-5 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border)]">
              {loading ? (
                <>
                  <SkeletonRow cols={6} />
                  <SkeletonRow cols={6} />
                </>
              ) : requests.length === 0 ? (
                <tr>
                  <td colSpan={6}>
                    <EmptyState
                      icon={<Inbox className="h-5 w-5" />}
                      title="No access requests"
                      description={
                        scope === "mine"
                          ? "You have not submitted any access requests yet."
                          : "No pending or past requests for documents you own."
                      }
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
                    <td className="px-4 py-3.5">
                      <RequestStatusBadge status={req.status} />
                      {req.review_note && (
                        <p className="mt-1 max-w-xs text-[11px] text-[var(--text-muted)]">
                          {req.review_note}
                        </p>
                      )}
                    </td>
                    <td className="px-4 py-3.5 text-xs text-[var(--text-muted)] tabular-nums">
                      {formatDateTime(req.created_at)}
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      {scope === "incoming" && req.status === "pending" ? (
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
                        <span className="text-xs text-[var(--text-muted)]">—</span>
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
