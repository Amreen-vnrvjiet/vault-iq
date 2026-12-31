"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  Activity,
  ArrowRight,
  FileText,
  FolderLock,
  Inbox,
  ShieldCheck,
  Upload,
} from "lucide-react";
import {
  OutcomeBadge,
  SensitivityBadge,
  SimulatedBadge,
} from "@/components/documents/DocumentBadges";
import {
  Button,
  Card,
  CardHeader,
  EmptyState,
  PageHeader,
  StatCard,
} from "@/components/ui/primitives";
import { useAuth } from "@/hooks/useAuth";
import { formatDate, formatLabel, formatRelativeTime } from "@/lib/formatters";
import { authService, documentService, requestService } from "@/lib/services";
import type { AccessRequest, ActivityEvent, DocumentSummary } from "@/types";

const loadDocuments = () => documentService.listDocuments({ page: 1, page_size: 50 });
const loadRequests = () => requestService.listRequests({ page: 1, page_size: 20 });
const loadActivity = () => authService.getMyActivity({ page: 1, page_size: 5 });

function useWorkspaceItems<T>(load: () => Promise<{ items: T[] }>) {
  const [items, setItems] = useState<T[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let active = true;
    async function fetchItems() {
      setLoading(true);
      setError(null);
      try {
        const result = await load();
        if (active) setItems(result.items);
      } catch (err) {
        if (active) setError(err instanceof Error ? err.message : "Unable to load this section.");
      } finally {
        if (active) setLoading(false);
      }
    }
    void fetchItems();
    return () => {
      active = false;
    };
  }, [load, attempt]);
  return { items, loading, error, retry: () => setAttempt((value) => value + 1) };
}

function SectionError({ label, error, retry }: { label: string; error: string; retry: () => void }) {
  return (
    <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--danger-border)] bg-[var(--danger-soft)] px-4 py-3 text-sm text-[var(--danger)]">
      <span>Could not load {label}. {error}</span>
      <Button size="sm" variant="secondary" onClick={retry}>Retry</Button>
    </div>
  );
}

export default function WorkspacePage() {
  const { user } = useAuth();
  const documents = useWorkspaceItems<DocumentSummary>(loadDocuments);
  const requestsSection = useWorkspaceItems<AccessRequest>(loadRequests);
  const activitySection = useWorkspaceItems<ActivityEvent>(loadActivity);
  const docs = documents.items;
  const requests = requestsSection.items;
  const activity = activitySection.items;

  const ownedCount = docs.filter((d) => user && d.owner_id === user.id).length;
  const permittedCount = docs.filter((d) => d.permitted_operations.length > 0).length;
  const pendingCount = requests.filter((r) => r.status === "pending").length;

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Protected Workspace"
        title={user ? `Welcome back, ${user.name.split(" ")[0]}` : "Document Workspace"}
        subtitle="Access permitted encrypted documents, configure owner policies, and review your personal security activity."
        action={
          <>
            <Link href="/documents">
              <Button variant="secondary">Browse Documents</Button>
            </Link>
            <Link href="/documents/upload">
              <Button>
                <Upload className="h-4 w-4" /> Upload Encrypted
              </Button>
            </Link>
          </>
        }
      />

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Permitted Documents"
          value={documents.loading || documents.error ? "—" : permittedCount}
          hint="UI hint; backend re-checks on access"
          icon={<ShieldCheck className="h-4.5 w-4.5" />}
          tone="accent"
        />
        <StatCard
          label="Documents I Own"
          value={documents.loading || documents.error ? "—" : ownedCount}
          hint="Eligible for policy management"
          icon={<FolderLock className="h-4.5 w-4.5" />}
          tone="info"
        />
        <StatCard
          label="Pending Requests"
          value={requestsSection.loading || requestsSection.error ? "—" : pendingCount}
          hint="Submitted & incoming reviews"
          icon={<Inbox className="h-4.5 w-4.5" />}
          tone="warning"
        />
        <StatCard
          label="Recent Events"
          value={activitySection.loading || activitySection.error ? "—" : activity.length}
          hint="Privacy-minimized activity"
          icon={<Activity className="h-4.5 w-4.5" />}
          tone="neutral"
        />
      </div>

      {requestsSection.error && (
        <SectionError label="access requests" error={requestsSection.error} retry={requestsSection.retry} />
      )}

      <div className="grid gap-6 lg:grid-cols-12">
        <Card className="lg:col-span-7">
          <CardHeader
            title="Recent Documents"
            description="Encrypted with AES-256-GCM. Sensitivity is uploader-defined."
            action={
              <Link
                href="/documents"
                className="inline-flex items-center gap-1 text-xs font-medium text-[var(--accent)] hover:underline"
              >
                View all <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            }
          />
          {documents.error ? (
            <div className="p-4"><SectionError label="documents" error={documents.error} retry={documents.retry} /></div>
          ) : documents.loading ? (
            <p role="status" className="px-5 py-8 text-center text-xs text-[var(--text-muted)]">Loading documents…</p>
          ) : docs.length === 0 ? (
            <EmptyState
              icon={<FileText className="h-5 w-5" />}
              title="No documents yet"
              description="Upload your first document to encrypt it before storage and attach an access policy."
              action={
                <Link href="/documents/upload">
                  <Button size="sm">Upload Document</Button>
                </Link>
              }
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-[var(--border)] bg-[var(--bg-subtle)] text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                    <th className="px-5 py-2.5">Title</th>
                    <th className="px-4 py-2.5">Sensitivity</th>
                    <th className="px-4 py-2.5">Updated</th>
                    <th className="px-5 py-2.5 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border)]">
                  {docs.slice(0, 5).map((doc) => (
                    <tr key={doc.id} className="hover:bg-[var(--surface-hover)]">
                      <td className="px-5 py-3">
                        <Link
                          href={`/documents/${doc.id}`}
                          className="font-medium text-[var(--text-primary)] hover:text-[var(--accent)]"
                        >
                          {doc.title}
                        </Link>
                        <p className="text-[11px] text-[var(--text-muted)]">{doc.owner_name}</p>
                      </td>
                      <td className="px-4 py-3">
                        <SensitivityBadge level={doc.sensitivity} />
                      </td>
                      <td className="px-4 py-3 text-xs text-[var(--text-muted)] tabular-nums">
                        {formatDate(doc.updated_at)}
                      </td>
                      <td className="px-5 py-3 text-right">
                        <Link href={`/documents/${doc.id}`}>
                          <Button size="sm" variant="ghost">
                            Open
                          </Button>
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card className="lg:col-span-5">
          <CardHeader
            title="My Recent Activity"
            description="Latest recorded access and upload events."
            action={
              <Link
                href="/activity"
                className="inline-flex items-center gap-1 text-xs font-medium text-[var(--accent)] hover:underline"
              >
                Full history <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            }
          />
          <div className="divide-y divide-[var(--border)]">
            {activitySection.error && (
              <div className="p-4"><SectionError label="recent activity" error={activitySection.error} retry={activitySection.retry} /></div>
            )}
            {activitySection.loading && (
              <p role="status" className="px-5 py-8 text-center text-xs text-[var(--text-muted)]">Loading activity…</p>
            )}
            {!activitySection.loading && !activitySection.error && activity.map((event) => (
              <div key={event.id} className="flex items-start justify-between gap-3 px-5 py-3.5">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <p className="text-xs font-semibold text-[var(--text-primary)]">
                      {formatLabel(event.event_type)}
                    </p>
                    <SimulatedBadge simulated={event.simulated} />
                  </div>
                  <p className="truncate text-[11px] text-[var(--text-muted)]">
                    {event.document_title ?? event.reason_code}
                  </p>
                  <p className="mt-0.5 text-[10px] text-[var(--text-muted)] tabular-nums">
                    {formatRelativeTime(event.event_time)} · {event.device_ref}
                  </p>
                </div>
                <OutcomeBadge outcome={event.outcome} />
              </div>
            ))}
            {!activitySection.loading && !activitySection.error && activity.length === 0 && (
              <p className="px-5 py-8 text-center text-xs text-[var(--text-muted)]">
                No recent activity recorded.
              </p>
            )}
          </div>
        </Card>
      </div>
    </div>
  );
}
