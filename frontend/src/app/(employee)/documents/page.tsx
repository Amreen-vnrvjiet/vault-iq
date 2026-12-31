"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { FileText, Search, Settings2, Upload } from "lucide-react";
import {
  EncryptionMetaChip,
  SensitivityBadge,
} from "@/components/documents/DocumentBadges";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  Input,
  PageHeader,
  Select,
  SkeletonRow,
} from "@/components/ui/primitives";
import { useAuth } from "@/hooks/useAuth";
import { formatBytes, formatDate } from "@/lib/formatters";
import { documentService } from "@/lib/services";
import {
  SENSITIVITY_LEVELS,
  type DocumentSummary,
  type SensitivityLevel,
} from "@/types";

export default function DocumentsListPage() {
  const { user } = useAuth();
  const [docs, setDocs] = useState<DocumentSummary[]>([]);
  const [search, setSearch] = useState("");
  const [sensitivity, setSensitivity] = useState<SensitivityLevel | "all">("all");
  const [ownership, setOwnership] = useState<"all" | "owned" | "shared">("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const res = await documentService.listDocuments({
          search: search.trim() || undefined,
          sensitivity,
          ownership,
          page: 1,
          page_size: 50,
        });
        if (!active) return;
        setDocs(res.items);
      } catch (err) {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to load documents.");
      } finally {
        if (active) setLoading(false);
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, [search, sensitivity, ownership, reload]);

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Document Library"
        title="Encrypted Documents"
        subtitle="Browse documents visible to your account. Permitted operation tags are UI hints only; the Main Backend authorizes every request."
        action={
          <Link href="/documents/upload">
            <Button>
              <Upload className="h-4 w-4" /> Upload Encrypted
            </Button>
          </Link>
        }
      />

      <Card>
        <div className="grid gap-3 border-b border-[var(--border)] p-4 sm:grid-cols-12">
          <div className="relative sm:col-span-6">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--text-muted)]"
              aria-hidden="true"
            />
            <Input
              placeholder="Search by title, filename, or owner..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="pl-9"
            />
          </div>
          <div className="sm:col-span-3">
            <Select
              aria-label="Filter by sensitivity"
              value={sensitivity}
              onChange={(e) => setSensitivity(e.target.value as SensitivityLevel | "all")}
            >
              <option value="all">All sensitivities</option>
              {SENSITIVITY_LEVELS.map((level) => (
                <option key={level} value={level}>
                  {level[0]?.toUpperCase()}{level.slice(1)}
                </option>
              ))}
            </Select>
          </div>
          <div className="sm:col-span-3">
            <Select
              aria-label="Filter by ownership"
              value={ownership}
              onChange={(e) => setOwnership(e.target.value as "all" | "owned" | "shared")}
            >
              <option value="all">All documents</option>
              <option value="owned">Owned by me</option>
              <option value="shared">Shared with me</option>
            </Select>
          </div>
        </div>

        {error && (
          <div role="alert" className="m-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[var(--danger-border)] bg-[var(--danger-soft)] px-4 py-3 text-xs text-[var(--danger)]">
            <span>{error}</span>
            <Button size="sm" variant="secondary" onClick={() => setReload((value) => value + 1)}>
              Retry
            </Button>
          </div>
        )}

        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-[var(--border)] bg-[var(--bg-subtle)] text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                <th className="px-5 py-3">Document</th>
                <th className="px-4 py-3">Sensitivity</th>
                <th className="px-4 py-3">Encryption</th>
                <th className="px-4 py-3">Operations</th>
                <th className="px-4 py-3">Updated</th>
                <th className="px-5 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border)]">
              {loading ? (
                <>
                  <SkeletonRow cols={6} />
                  <SkeletonRow cols={6} />
                  <SkeletonRow cols={6} />
                </>
              ) : error ? null : docs.length === 0 ? (
                <tr>
                  <td colSpan={6}>
                    <EmptyState
                      icon={<FileText className="h-5 w-5" />}
                      title="No matching documents"
                      description="Try clearing your search filters or upload a new encrypted document."
                    />
                  </td>
                </tr>
              ) : (
                docs.map((doc) => {
                  const canManagePolicy =
                    user && (user.role === "admin" || doc.owner_id === user.id);
                  return (
                    <tr key={doc.id} className="hover:bg-[var(--surface-hover)]">
                      <td className="px-5 py-3.5">
                        <Link
                          href={`/documents/${doc.id}`}
                          className="font-medium text-[var(--text-primary)] hover:text-[var(--accent)]"
                        >
                          {doc.title}
                        </Link>
                        <p className="mt-0.5 text-[11px] text-[var(--text-muted)]">
                          {doc.file_name} · {formatBytes(doc.file_size_bytes)} · {doc.owner_name}
                        </p>
                      </td>
                      <td className="px-4 py-3.5">
                        <SensitivityBadge level={doc.sensitivity} />
                      </td>
                      <td className="px-4 py-3.5">
                        <EncryptionMetaChip algorithm={doc.algorithm} keyVersion={doc.key_version} />
                      </td>
                      <td className="px-4 py-3.5">
                        {doc.permitted_operations.length === 0 ? (
                          <Badge tone="danger">Denied / Request</Badge>
                        ) : (
                          <div className="flex gap-1">
                            {doc.permitted_operations.map((op) => (
                              <Badge key={op} tone="accent">
                                {op}
                              </Badge>
                            ))}
                          </div>
                        )}
                      </td>
                      <td className="px-4 py-3.5 text-xs text-[var(--text-muted)] tabular-nums">
                        {formatDate(doc.updated_at)}
                      </td>
                      <td className="px-5 py-3.5">
                        <div className="flex items-center justify-end gap-1.5">
                          {canManagePolicy && (
                            <Link href={`/documents/${doc.id}/policy`}>
                              <Button size="sm" variant="ghost" aria-label="Manage policy">
                                <Settings2 className="h-3.5 w-3.5" /> Policy
                              </Button>
                            </Link>
                          )}
                          <Link href={`/documents/${doc.id}`}>
                            <Button size="sm" variant="secondary">
                              Open
                            </Button>
                          </Link>
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
