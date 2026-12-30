/**
 * User-defined access policy contract types.
 * Matches docs/API_CONTRACT.md Section 6.
 *
 * Security invariants:
 * - default_effect is always "deny".
 * - Explicit "deny" always overrides "allow".
 * - Expired assignments are inactive.
 */

import type { DocumentOperation, SensitivityLevel } from "./document";

export type PolicySubjectType = "user" | "group";
export type PolicyEffect = "allow" | "deny";

export interface PolicyAssignment {
  subject_type: PolicySubjectType;
  subject_id: string;
  /** Optional display label supplied by API/mock for readability. */
  subject_label?: string;
  effect: PolicyEffect;
  operations: DocumentOperation[];
  expires_at: string | null;
}

export interface AccessPolicy {
  document_id: string;
  sensitivity: SensitivityLevel;
  default_effect: "deny";
  approval_required: boolean;
  expires_at: string | null;
  assignments: PolicyAssignment[];
}

export interface UpdatePolicyInput {
  default_effect: "deny";
  approval_required: boolean;
  expires_at: string | null;
  assignments: Omit<PolicyAssignment, "subject_label">[];
}

export interface UploadDocumentInput {
  file: File;
  title: string;
  description?: string;
  sensitivity: SensitivityLevel;
  policy: UpdatePolicyInput;
}
