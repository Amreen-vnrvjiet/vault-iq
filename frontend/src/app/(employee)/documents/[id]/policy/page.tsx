"use client";

import { use, useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { ArrowLeft, CheckCircle2, Save, ShieldOff } from "lucide-react";
import { PolicyEditor, type PolicyDraft } from "@/components/policies/PolicyEditor";
import { Button, Card, CardHeader, PageHeader } from "@/components/ui/primitives";
import { documentService, policyService } from "@/lib/services";
import type { Department, DocumentSummary, UserProfile } from "@/types";

export default function DocumentPolicyPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);

  const [doc, setDoc] = useState<DocumentSummary | null>(null);
  const [draft, setDraft] = useState<PolicyDraft | null>(null);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [users, setUsers] = useState<
    Pick<UserProfile, "id" | "employee_code" | "name" | "department_name" | "status">[]
  >([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [savedNotice, setSavedNotice] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const [loadedDoc, loadedPolicy, depts, assignable] = await Promise.all([
          documentService.getDocument(id),
          policyService.getPolicy(id),
          policyService.listDepartments(),
          policyService.listAssignableUsers(),
        ]);
        if (!active) return;
        setDoc(loadedDoc);
        setDepartments(depts);
        setUsers(assignable);
        setDraft({
          approval_required: loadedPolicy.approval_required,
          expires_at: loadedPolicy.expires_at ? loadedPolicy.expires_at.slice(0, 10) : "",
          assignments: loadedPolicy.assignments,
        });
      } catch (err) {
        if (!active) return;
        setError(
          err instanceof Error
            ? err.message
            : "Only the document owner or an authorized administrator may manage this policy."
        );
      } finally {
        if (active) setLoading(false);
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, [id]);

  async function handleSave(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!draft) return;
    setError(null);
    setSavedNotice(null);

    if (draft.assignments.some((a) => a.operations.length === 0)) {
      setError("Each assignment must select at least one operation (read or download).");
      return;
    }

    setSaving(true);
    try {
      const res = await policyService.updatePolicy(id, {
        default_effect: "deny",
        approval_required: draft.approval_required,
        expires_at: draft.expires_at ? `${draft.expires_at}T23:59:59Z` : null,
        assignments: draft.assignments.map((a) => ({
          subject_type: a.subject_type,
          subject_id: a.subject_id,
          effect: a.effect,
          operations: a.operations,
          expires_at: a.expires_at,
        })),
      });
      setSavedNotice(`Policy updated and audited (request_id: ${res.request_id}).`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save policy.");
    } finally {
      setSaving(false);
    }
  }

  if (loading) {
    return (
      <Card className="p-8">
        <div className="h-6 w-1/3 animate-pulse rounded bg-[var(--bg-subtle)]" />
        <div className="mt-4 h-36 animate-pulse rounded bg-[var(--bg-subtle)]" />
      </Card>
    );
  }

  if (!draft || !doc) {
    return (
      <Card className="p-8 text-center">
        <ShieldOff className="mx-auto mb-3 h-8 w-8 text-[var(--danger)]" />
        <h1 className="text-base font-semibold text-[var(--text-primary)]">
          Policy Access Restricted
        </h1>
        <p className="mt-1 text-xs text-[var(--text-muted)]">{error}</p>
        <Link href={`/documents/${id}`} className="mt-4 inline-block">
          <Button variant="secondary" size="sm">
            Back to Document
          </Button>
        </Link>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Owner Policy Control"
        title={`Access Policy — ${doc.title}`}
        subtitle="Changes are validated by the Main Backend and written to the audit log."
        action={
          <Link href={`/documents/${id}`}>
            <Button variant="secondary">
              <ArrowLeft className="h-4 w-4" /> Back to Document
            </Button>
          </Link>
        }
      />

      <form onSubmit={handleSave} className="space-y-5">
        <Card>
          <CardHeader
            title="Policy Rules"
            description={`Document sensitivity: ${doc.sensitivity.toUpperCase()} · V1 operations: read, download`}
          />
          <div className="p-5">
            <PolicyEditor
              value={draft}
              onChange={setDraft}
              departments={departments}
              users={users}
            />
          </div>
        </Card>

        {error && (
          <div
            role="alert"
            className="rounded-lg border border-[var(--danger-border)] bg-[var(--danger-soft)] px-4 py-3 text-xs text-[var(--danger)]"
          >
            {error}
          </div>
        )}

        {savedNotice && (
          <div
            role="status"
            className="flex items-center gap-2 rounded-lg border border-[var(--success-border)] bg-[var(--success-soft)] px-4 py-3 text-xs text-[var(--success)]"
          >
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            <span>{savedNotice}</span>
          </div>
        )}

        <div className="flex justify-end gap-3">
          <Link href={`/documents/${id}`}>
            <Button variant="secondary" disabled={saving}>
              Cancel
            </Button>
          </Link>
          <Button type="submit" loading={saving}>
            <Save className="h-4 w-4" /> Save Policy Changes
          </Button>
        </div>
      </form>
    </div>
  );
}
