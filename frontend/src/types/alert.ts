/**
 * Security alert and WebSocket notification event types.
 * Matches docs/API_CONTRACT.md Section 5.3 & Section 5.4.
 */

import type { DocumentOperation } from "./document";
import type { RiskAssessment, RiskLevel } from "./risk";

export type AlertStatus = "open" | "investigating" | "resolved";

export interface SecurityAlert {
  id: string;
  user_id: string;
  user_display_code: string;
  department_name: string;
  document_id: string | null;
  document_title: string | null;
  risk_assessment_id: string;
  severity: RiskLevel;
  status: AlertStatus;
  risk_score: number;
  model_version: string;
  reason_codes: string[];
  resolution_note: string | null;
  created_at: string;
  resolved_by: string | null;
  resolved_at: string | null;
  /** Explicitly true when produced by Phase 1 mock fixtures. */
  simulated?: boolean;
}

export interface ActivityEvent {
  id: string;
  event_type: string;
  event_time: string;
  document_id: string | null;
  document_title: string | null;
  operation: DocumentOperation | null;
  outcome: "allowed" | "denied" | "step_up" | "restricted" | "failed";
  reason_code: string;
  device_ref: string;
  /** Explicitly true when produced by Phase 1 mock fixtures. */
  simulated?: boolean;
}

export interface AlertDetailResponse {
  alert: SecurityAlert;
  risk_assessment: RiskAssessment | null;
  related_events: ActivityEvent[];
}

export interface UpdateAlertInput {
  status: AlertStatus;
  resolution_note?: string;
}

export interface AlertListParams {
  severity?: RiskLevel | "all";
  status?: AlertStatus | "all";
  search?: string;
  page?: number;
  page_size?: number;
}

export interface ActivityListParams {
  event_type?: string;
  outcome?: ActivityEvent["outcome"] | "all";
  from?: string;
  to?: string;
  page?: number;
  page_size?: number;
}

/**
 * WebSocket event envelope (WS /api/v1/ws/alerts).
 * Separate from REST endpoints; server-to-client push only.
 */
export type AlertSocketEventType = "alert.created" | "alert.updated" | "service.health";

export interface AlertSocketEvent<TPayload = unknown> {
  type: AlertSocketEventType;
  timestamp: string;
  simulated: boolean;
  payload: TPayload;
}
