/**
 * Document metadata and agreed V1 enums.
 * Matches docs/API_CONTRACT.md Section 5.1 & Section 5.3.
 *
 * Agreed V1 decisions:
 * - Sensitivity levels: public | internal | confidential | restricted
 * - Operations: read | download (edit, co-editing, and versioning deferred)
 */

export const SENSITIVITY_LEVELS = [
  "public",
  "internal",
  "confidential",
  "restricted",
] as const;

export type SensitivityLevel = (typeof SENSITIVITY_LEVELS)[number];

export const DOCUMENT_OPERATIONS = ["read", "download"] as const;

export type DocumentOperation = (typeof DOCUMENT_OPERATIONS)[number];

export type DocumentStatus = "active" | "archived" | "revoked";

export interface PolicySummary {
  default_effect: "deny";
  approval_required: boolean;
  expires_at: string | null;
}

export interface DocumentSummary {
  id: string;
  title: string;
  description: string | null;
  sensitivity: SensitivityLevel;
  owner_id: string;
  owner_name: string;
  file_name: string;
  content_type: string;
  file_size_bytes: number;
  /** Cryptographic metadata only; keys/nonces/storage paths are never exposed to the UI. */
  algorithm: string;
  key_version: string;
  status: DocumentStatus;
  /** UI hint only — Main Backend re-enforces authorization on every request. */
  permitted_operations: DocumentOperation[];
  policy_summary: PolicySummary;
  created_at: string;
  updated_at: string;
}

export interface DocumentListParams {
  search?: string;
  sensitivity?: SensitivityLevel | "all";
  ownership?: "all" | "owned" | "shared";
  status?: DocumentStatus | "all";
  page?: number;
  page_size?: number;
}

export interface DocumentAccessRequestPayload {
  operation: DocumentOperation;
  device_ref?: string;
}

export interface DocumentAccessOutcome {
  decision: "allow" | "step_up" | "restrict" | "deny" | "decryption_failed" | "risk_unavailable";
  operation: DocumentOperation;
  request_id: string;
  reason_code: string;
  message: string;
  risk_level?: "low" | "medium" | "high";
  /** Uncalibrated 0-100 risk index, never a probability. */
  risk_score?: number;
  model_version?: string;
  file_name?: string;
  content_type?: string;
  /** True only when produced by the Phase 1 mock service. */
  simulated?: boolean;
}
