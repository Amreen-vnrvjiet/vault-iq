"use client";

import { Plus, ShieldOff, Trash2 } from "lucide-react";
import { Button, FieldLabel, Input, Select } from "@/components/ui/primitives";
import {
  DOCUMENT_OPERATIONS,
  type Department,
  type DocumentOperation,
  type PolicyAssignment,
  type PolicyEffect,
  type PolicySubjectType,
  type UserProfile,
} from "@/types";

export interface PolicyDraft {
  approval_required: boolean;
  expires_at: string;
  assignments: PolicyAssignment[];
}

interface PolicyEditorProps {
  value: PolicyDraft;
  onChange: (next: PolicyDraft) => void;
  departments: Department[];
  users: Pick<UserProfile, "id" | "employee_code" | "name" | "department_name" | "status">[];
}

export function DenyPrecedenceCallout() {
  return (
    <div className="flex items-start gap-2.5 rounded-lg border border-[var(--warning-border)] bg-[var(--warning-soft)] px-3.5 py-2.5 text-xs text-[var(--warning)]">
      <ShieldOff className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
      <p>
        <strong>Default access is DENY.</strong> Explicit <strong>DENY</strong> assignments always override matching <strong>ALLOW</strong> rules. Expired assignments are automatically inactive.
      </p>
    </div>
  );
}

export function PolicyEditor({ value, onChange, departments, users }: PolicyEditorProps) {
  function addAssignment(effect: PolicyEffect = "allow") {
    const firstDept = departments[0];
    const next: PolicyAssignment = {
      subject_type: "group",
      subject_id: firstDept?.id ?? "",
      subject_label: firstDept?.name,
      effect,
      operations: ["read"],
      expires_at: null,
    };
    onChange({ ...value, assignments: [...value.assignments, next] });
  }

  function updateRow(index: number, patch: Partial<PolicyAssignment>) {
    const rows = value.assignments.map((row, idx) => (idx === index ? { ...row, ...patch } : row));
    onChange({ ...value, assignments: rows });
  }

  function toggleOperation(index: number, op: DocumentOperation) {
    const current = value.assignments[index];
    if (!current) return;
    const exists = current.operations.includes(op);
    const operations = exists
      ? current.operations.filter((item) => item !== op)
      : [...current.operations, op];
    updateRow(index, { operations });
  }

  function removeRow(index: number) {
    onChange({
      ...value,
      assignments: value.assignments.filter((_, idx) => idx !== index),
    });
  }

  function changeSubjectType(index: number, nextType: PolicySubjectType) {
    if (nextType === "group") {
      const dept = departments[0];
      updateRow(index, {
        subject_type: "group",
        subject_id: dept?.id ?? "",
        subject_label: dept?.name,
      });
    } else {
      const usr = users[0];
      updateRow(index, {
        subject_type: "user",
        subject_id: usr?.employee_code ?? "",
        subject_label: usr ? `${usr.name} (${usr.employee_code})` : "",
      });
    }
  }

  return (
    <div className="space-y-4">
      <DenyPrecedenceCallout />

      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <FieldLabel htmlFor="policy-expiry" hint="Optional">
            Policy expiration date
          </FieldLabel>
          <Input
            id="policy-expiry"
            type="date"
            value={value.expires_at}
            onChange={(e) => onChange({ ...value, expires_at: e.target.value })}
          />
        </div>
        <div className="flex items-end">
          <label className="flex h-9 w-full cursor-pointer items-center gap-2.5 rounded-lg border border-[var(--border-strong)] bg-[var(--surface)] px-3 text-xs font-medium text-[var(--text-primary)]">
            <input
              type="checkbox"
              checked={value.approval_required}
              onChange={(e) => onChange({ ...value, approval_required: e.target.checked })}
              className="h-4 w-4 rounded accent-[var(--accent)]"
            />
            Require owner/admin approval before access
          </label>
        </div>
      </div>

      <div className="space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-xs font-semibold text-[var(--text-primary)]">
            Assignments ({value.assignments.length})
          </p>
          <div className="flex gap-2">
            <Button size="sm" variant="secondary" onClick={() => addAssignment("allow")}>
              <Plus className="h-3.5 w-3.5" /> Add Allow
            </Button>
            <Button size="sm" variant="danger" onClick={() => addAssignment("deny")}>
              <Plus className="h-3.5 w-3.5" /> Add Explicit Deny
            </Button>
          </div>
        </div>

        {value.assignments.length === 0 ? (
          <div className="rounded-lg border border-dashed border-[var(--border-strong)] bg-[var(--bg-subtle)] px-4 py-6 text-center text-xs text-[var(--text-muted)]">
            No assignments added. Only the document owner and authorized administrators may access this document (default deny).
          </div>
        ) : (
          <div className="space-y-2">
            {value.assignments.map((row, idx) => (
              <div
                key={idx}
                className="grid gap-2.5 rounded-lg border border-[var(--border)] bg-[var(--bg-subtle)] p-3 md:grid-cols-12 md:items-center"
              >
                <div className="md:col-span-2">
                  <Select
                    aria-label="Effect"
                    value={row.effect}
                    onChange={(e) => updateRow(idx, { effect: e.target.value as PolicyEffect })}
                  >
                    <option value="allow">ALLOW</option>
                    <option value="deny">DENY</option>
                  </Select>
                </div>

                <div className="md:col-span-2">
                  <Select
                    aria-label="Subject type"
                    value={row.subject_type}
                    onChange={(e) => changeSubjectType(idx, e.target.value as PolicySubjectType)}
                  >
                    <option value="group">Department</option>
                    <option value="user">User</option>
                  </Select>
                </div>

                <div className="md:col-span-3">
                  <Select
                    aria-label="Subject"
                    value={row.subject_id}
                    onChange={(e) => updateRow(idx, { subject_id: e.target.value })}
                  >
                    {row.subject_type === "group"
                      ? departments.map((dept) => (
                          <option key={dept.id} value={dept.id}>
                            {dept.name}
                          </option>
                        ))
                      : users.map((u) => (
                          <option key={u.id} value={u.employee_code}>
                            {u.name} ({u.employee_code})
                          </option>
                        ))}
                  </Select>
                </div>

                <div className="flex items-center gap-3 md:col-span-3">
                  {DOCUMENT_OPERATIONS.map((op) => (
                    <label
                      key={op}
                      className="flex cursor-pointer items-center gap-1.5 text-xs font-medium text-[var(--text-primary)]"
                    >
                      <input
                        type="checkbox"
                        checked={row.operations.includes(op)}
                        onChange={() => toggleOperation(idx, op)}
                        className="h-3.5 w-3.5 accent-[var(--accent)]"
                      />
                      {op === "read" ? "Read" : "Download"}
                    </label>
                  ))}
                </div>

                <div className="flex items-center justify-end gap-1.5 md:col-span-2">
                  <Input
                    type="date"
                    aria-label="Assignment expiry"
                    value={row.expires_at ? row.expires_at.slice(0, 10) : ""}
                    onChange={(e) =>
                      updateRow(idx, {
                        expires_at: e.target.value ? `${e.target.value}T23:59:59Z` : null,
                      })
                    }
                    className="h-8 text-[11px]"
                  />
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => removeRow(idx)}
                    aria-label="Remove assignment"
                  >
                    <Trash2 className="h-3.5 w-3.5 text-[var(--danger)]" />
                  </Button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
