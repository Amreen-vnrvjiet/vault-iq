/**
 * Access request submission and review types.
 * Matches docs/API_CONTRACT.md Section 5.3.
 */

import type { DocumentOperation, SensitivityLevel } from "./document";

export type AccessRequestStatus = "pending" | "approved" | "rejected";
export type AccessRequestScope = "mine" | "incoming" | "all";

export interface AccessRequest {
  id: string;
  document_id: string;
  document_title: string;
  document_sensitivity: SensitivityLevel;
  requester_id: string;
  requester_name: string;
  requester_department: string;
  operation: DocumentOperation;
  justification: string | null;
  status: AccessRequestStatus;
  reviewer_id: string | null;
  reviewer_name: string | null;
  review_note: string | null;
  reviewed_at: string | null;
  created_at: string;
}

export interface CreateAccessRequestInput {
  operation: DocumentOperation;
  justification?: string;
}

export interface ReviewAccessRequestInput {
  decision: "approved" | "rejected";
  review_note?: string;
}

export interface AccessRequestListParams {
  scope?: AccessRequestScope;
  status?: AccessRequestStatus | "all";
  page?: number;
  page_size?: number;
}
