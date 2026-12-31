"use client";

import { useEffect, useRef, useState, type DragEvent, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft, CheckCircle2, FileUp, Lock, X } from "lucide-react";
import { PolicyEditor, type PolicyDraft } from "@/components/policies/PolicyEditor";
import {
  Button,
  Card,
  CardHeader,
  FieldLabel,
  Input,
  PageHeader,
  Select,
  Textarea,
} from "@/components/ui/primitives";
import { ALLOWED_UPLOAD_EXTENSIONS, APP_CONFIG } from "@/lib/config";
import { formatBytes } from "@/lib/formatters";
import { documentService, policyService } from "@/lib/services";
import { validateUploadFile } from "@/lib/validators";
import {
  SENSITIVITY_LEVELS,
  type Department,
  type SensitivityLevel,
  type UserProfile,
} from "@/types";

export default function UploadDocumentPage() {
  const router = useRouter();
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [file, setFile] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [sensitivity, setSensitivity] = useState<SensitivityLevel>("confidential");
  const [policy, setPolicy] = useState<PolicyDraft>({
    approval_required: false,
    expires_at: "",
    assignments: [],
  });

  const [departments, setDepartments] = useState<Department[]>([]);
  const [users, setUsers] = useState<
    Pick<UserProfile, "id" | "employee_code" | "name" | "department_name" | "status">[]
  >([]);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successId, setSuccessId] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function loadPickers() {
      try {
        const [depts, assignable] = await Promise.all([
          policyService.listDepartments(),
          policyService.listAssignableUsers(),
        ]);
        if (!active) return;
        setDepartments(depts);
        setUsers(assignable);
      } catch {
        // Non-blocking; owner can still upload with default deny policy.
      }
    }
    void loadPickers();
    return () => {
      active = false;
    };
  }, []);

  function pickFile(candidate: File | null) {
    setError(null);
    const validationError = validateUploadFile(candidate);
    if (validationError) {
      setFile(null);
      setError(validationError);
      return;
    }
    setFile(candidate);
    if (candidate && !title.trim()) {
      const base = candidate.name.replace(/\.[^.]+$/, "").replace(/[-_]+/g, " ");
      setTitle(base);
    }
  }

  function resetForm() {
    setFile(null);
    if (fileInputRef.current) fileInputRef.current.value = "";
    setTitle("");
    setDescription("");
    setSensitivity("confidential");
    setPolicy({ approval_required: false, expires_at: "", assignments: [] });
    setError(null);
  }

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragging(false);
    const dropped = event.dataTransfer.files?.[0] ?? null;
    pickFile(dropped);
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);

    const fileError = validateUploadFile(file);
    if (fileError || !file) {
      setError(fileError ?? "Select a file to upload.");
      return;
    }
    if (!title.trim()) {
      setError("Document title is required.");
      return;
    }
    const invalidAssignment = policy.assignments.find((a) => a.operations.length === 0);
    if (invalidAssignment) {
      setError("Each policy assignment must include at least one operation (read or download).");
      return;
    }

    setSubmitting(true);
    try {
      const res = await documentService.uploadDocument({
        file,
        title: title.trim(),
        description: description.trim() || undefined,
        sensitivity,
        policy: {
          default_effect: "deny",
          approval_required: policy.approval_required,
          expires_at: policy.expires_at ? `${policy.expires_at}T23:59:59Z` : null,
          assignments: policy.assignments.map((a) => ({
            subject_type: a.subject_type,
            subject_id: a.subject_id,
            effect: a.effect,
            operations: a.operations,
            expires_at: a.expires_at,
          })),
        },
      });
      setSuccessId(res.document.id);
      resetForm();
      router.refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed. Please try again.");
    } finally {
      setSubmitting(false);
    }
  }

  if (successId) {
    return (
      <Card className="mx-auto max-w-xl p-8 text-center">
        <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-[var(--success-soft)] text-[var(--success)]">
          <CheckCircle2 className="h-6 w-6" />
        </div>
        <h1 className="text-lg font-semibold text-[var(--text-primary)]">
          Document {APP_CONFIG.isMockMode ? "registered (simulated)" : "encrypted and uploaded"}
        </h1>
        <p className="mt-1.5 text-sm text-[var(--text-secondary)]">
          {APP_CONFIG.isMockMode
            ? "Added to the Phase 1 mock catalog with your access policy. Real AES-256-GCM encryption occurs in the Main Backend."
            : "Encrypted with a unique 256-bit DEK wrapped under the KEK before persistent storage."}
        </p>
        <div className="mt-6 flex flex-wrap justify-center gap-3">
          <Link href={`/documents/${successId}`}>
            <Button>Open Document</Button>
          </Link>
          <Button variant="secondary" onClick={() => router.push("/documents")}>
            Back to Library
          </Button>
          <Button variant="secondary" onClick={() => setSuccessId(null)}>
            Upload Another
          </Button>
        </div>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Encrypted Upload"
        title="Upload & Protect Document"
        subtitle="VaultIQ does not inspect document contents. You define sensitivity and the initial access policy."
        action={
          <Link href="/documents">
            <Button variant="secondary">
              <ArrowLeft className="h-4 w-4" /> Back to Documents
            </Button>
          </Link>
        }
      />

      <form onSubmit={handleSubmit} className="space-y-6" noValidate>
        <Card>
          <CardHeader
            title="1. File & Metadata"
            description="Files are encrypted server-side with AES-256-GCM before persistent storage. Plaintext is never stored."
          />
          <div className="space-y-5 p-5">
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={handleDrop}
              onClick={() => fileInputRef.current?.click()}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  fileInputRef.current?.click();
                }
              }}
              className={`flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-8 text-center transition-colors ${
                dragging
                  ? "border-[var(--accent)] bg-[var(--accent-soft)]"
                  : "border-[var(--border-strong)] bg-[var(--bg-subtle)] hover:border-[var(--accent)]"
              }`}
            >
              <input
                ref={fileInputRef}
                type="file"
                className="hidden"
                accept={ALLOWED_UPLOAD_EXTENSIONS.join(",")}
                onClick={(e) => e.stopPropagation()}
                onChange={(e) => {
                  const candidate = e.target.files?.[0] ?? null;
                  if (candidate) pickFile(candidate);
                  e.target.value = "";
                }}
              />
              {file ? (
                <div className="flex items-center gap-3">
                  <Lock className="h-5 w-5 text-[var(--accent)]" />
                  <div className="text-left">
                    <p className="text-sm font-medium text-[var(--text-primary)]">{file.name}</p>
                    <p className="text-xs text-[var(--text-muted)]">
                      {formatBytes(file.size)} · Ready for upload
                    </p>
                  </div>
                  <button
                    type="button"
                    aria-label="Remove selected file"
                    onClick={(e) => {
                      e.stopPropagation();
                      setFile(null);
                      setError(null);
                    }}
                    className="rounded-md p-1 text-[var(--text-muted)] hover:bg-[var(--surface)] hover:text-[var(--danger)]"
                  >
                    <X className="h-4 w-4" />
                  </button>
                </div>
              ) : (
                <>
                  <div className="mb-2.5 flex h-10 w-10 items-center justify-center rounded-xl border border-[var(--border)] bg-[var(--surface)] text-[var(--accent)]">
                    <FileUp className="h-5 w-5" />
                  </div>
                  <p className="text-sm font-medium text-[var(--text-primary)]">
                    Drop a file here or click to browse
                  </p>
                  <p className="mt-1 text-xs text-[var(--text-muted)]">
                    Max {APP_CONFIG.maxUploadMb} MB · Allowed: {ALLOWED_UPLOAD_EXTENSIONS.join(", ")}
                  </p>
                </>
              )}
            </div>

            <div className="grid gap-4 sm:grid-cols-3">
              <div className="sm:col-span-2">
                <FieldLabel htmlFor="doc-title">Document title</FieldLabel>
                <Input
                  id="doc-title"
                  placeholder="e.g., Q4 Architecture Specification"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                />
              </div>
              <div>
                <FieldLabel htmlFor="doc-sensitivity" hint="Uploader-defined">
                  Sensitivity level
                </FieldLabel>
                <Select
                  id="doc-sensitivity"
                  value={sensitivity}
                  onChange={(e) => setSensitivity(e.target.value as SensitivityLevel)}
                >
                  {SENSITIVITY_LEVELS.map((level) => (
                    <option key={level} value={level}>
                      {level[0]?.toUpperCase()}{level.slice(1)}
                    </option>
                  ))}
                </Select>
              </div>
            </div>

            <div>
              <FieldLabel htmlFor="doc-description" hint="Optional">
                Description
              </FieldLabel>
              <Textarea
                id="doc-description"
                rows={2}
                placeholder="Brief context for reviewers (do not paste sensitive document contents here)."
                value={description}
                onChange={(e) => setDescription(e.target.value)}
              />
            </div>
          </div>
        </Card>

        <Card>
          <CardHeader
            title="2. Access Policy"
            description="V1 supports read and download operations only. Edit, co-editing, and versioning are deferred."
          />
          <div className="p-5">
            <PolicyEditor
              value={policy}
              onChange={setPolicy}
              departments={departments}
              users={users}
            />
          </div>
        </Card>

        {error && (
          <div
            role="alert"
            className="rounded-xl border border-[var(--danger-border)] bg-[var(--danger-soft)] px-4 py-3 text-xs text-[var(--danger)]"
          >
            {error}
          </div>
        )}

        <div className="flex flex-wrap items-center justify-end gap-3">
          <Link href="/documents">
            <Button variant="secondary" disabled={submitting}>
              Cancel
            </Button>
          </Link>
          <Button type="submit" size="lg" loading={submitting}>
            <Lock className="h-4 w-4" />
            {APP_CONFIG.isMockMode ? "Save Upload (Simulated)" : "Encrypt & Upload"}
          </Button>
        </div>
      </form>
    </div>
  );
}
