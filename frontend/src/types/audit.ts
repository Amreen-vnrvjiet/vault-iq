/**
 * Append-oriented audit log types.
 * Matches docs/ARCHITECTURE.md Section 7 & docs/API_CONTRACT.md Section 5.3.
 */

export type AuditOutcome = "allowed" | "denied" | "step_up" | "restricted" | "success" | "failed";

export interface AuditLogEntry {
  id: string;
  actor_id: string;
  actor_label: string;
  action: string;
  resource_type: "document" | "policy" | "access_request" | "user" | "department" | "alert" | "session";
  resource_id: string;
  outcome: AuditOutcome;
  reason_code: string;
  timestamp: string;
  correlation_id: string;
  simulated?: boolean;
}

export interface AuditLogParams {
  actor_id?: string;
  action?: string;
  resource_type?: AuditLogEntry["resource_type"] | "all";
  resource_id?: string;
  outcome?: AuditOutcome | "all";
  reason_code?: string;
  correlation_id?: string;
  from?: string;
  to?: string;
  page?: number;
  page_size?: number;
}
