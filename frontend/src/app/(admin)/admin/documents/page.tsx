"use client";

import { useEffect, useState } from "react";
import { FileKey2, Search, Settings2 } from "lucide-react";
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
import { formatBytes, formatDate } from "@/lib/formatters";
import { documentService } from "@/lib/services";
import {
  SENSITIVITY_LEVELS,
  type DocumentSummary,
  type SensitivityLevel,
} from "@/types";

export default function AdminDocumentsPage() {
  const [docs, setDocs] = useState<DocumentSummary[]>([]);
  const [search, setSearch] = useState("");
  const [sensitivity, setSensitivity] = useState<SensitivityLevel | "all">("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const res = await documentService.listDocuments({
          search: search.trim() || undefined,
          sensitivity,
          page: 1,
          page_size: 50,
        });
        if (!active) return;
        setDocs(res.items);
      } catch (err) {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to load document inventory.");
      } finally {
        if (active) setLoading(false);
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, [search, sensitivity]);

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Oversight Inventory"
        title="Documents & Policies"
        subtitle="Metadata-only view of encrypted documents. Plaintext contents, DEKs, and storage paths are never exposed."
      />

      <Card>
        <div className="grid gap-3 border-b border-[var(--border)] p-4 sm:grid-cols-12">
          <div className="relative sm:col-span-8">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--text-muted)]"
              aria-hidden="true"
            />
            <Input
              placeholder="Search title, filename, or owner..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="pl-9"
            />
          </div>
          <div className="sm:col-span-4">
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
                <th className="px-4 py-3">Sensitivity</th>
                <th className="px-4 py-3">Encryption</th>
                <th className="px-4 py-3">Approval</th>
                <th className="px-4 py-3">Policy Expiry</th>
                <th className="px-5 py-3 text-right">Policy</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border)]">
              {loading ? (
                <>
                  <SkeletonRow cols={6} />
                  <SkeletonRow cols={6} />
                </>
              ) : docs.length === 0 ? (
                <tr>
                  <td colSpan={6}>
                    <EmptyState
                      icon={<FileKey2 className="h-5 w-5" />}
                      title="No documents found"
                      description="No encrypted documents match the current filters."
                    />
                  </td>
                </tr>
              ) : (
                docs.map((doc) => (
                  <tr key={doc.id} className="hover:bg-[var(--surface-hover)]">
                    <td className="px-5 py-3.5">
                      <p className="text-xs font-semibold text-[var(--text-primary)]">{doc.title}</p>
                      <p className="text-[11px] text-[var(--text-muted)]">
                        {doc.owner_name} · {doc.file_name} · {formatBytes(doc.file_size_bytes)}
                      </p>
                    </td>
                    <td className="px-4 py-3.5">
                      <SensitivityBadge level={doc.sensitivity} />
                    </td>
                    <td className="px-4 py-3.5">
                      <EncryptionMetaChip algorithm={doc.algorithm} keyVersion={doc.key_version} />
                    </td>
                    <td className="px-4 py-3.5">
                      <Badge tone={doc.policy_summary.approval_required ? "warning" : "neutral"}>
                        {doc.policy_summary.approval_required ? "Required" : "Optional"}
                      </Badge>
                    </td>
                    <td className="px-4 py-3.5 text-xs text-[var(--text-muted)] tabular-nums">
                      {formatDate(doc.policy_summary.expires_at)}
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      <Button size="sm" variant="secondary" disabled>
                        <Settings2 className="h-3.5 w-3.5" /> Inspect Policy
                      </Button>
                      <p className="mt-1 text-xs text-[var(--text-muted)]">
                        Admin policy inspection is not yet available.
                      </p>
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
