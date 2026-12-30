/**
 * Standard API error envelope and pagination primitives.
 * Matches docs/API_CONTRACT.md Section 4 & Section 5.
 */

export type ApiErrorCode =
  | "INVALID_REQUEST"
  | "SERVICE_UNAUTHORIZED"
  | "FEATURE_SCHEMA_MISMATCH"
  | "RATE_LIMITED"
  | "MODEL_NOT_READY"
  | "INTERNAL_ERROR"
  | "AUTH_REQUIRED"
  | "FORBIDDEN"
  | "POLICY_DENIED"
  | "CSRF_INVALID"
  | "RESOURCE_NOT_FOUND"
  | "CONFLICT"
  | "FILE_TOO_LARGE"
  | "UNSUPPORTED_FILE_TYPE"
  | "ACCOUNT_SUSPENDED"
  | "DECRYPTION_FAILED"
  | "RISK_SERVICE_UNAVAILABLE";

export interface ApiErrorBody {
  code: ApiErrorCode | (string & {});
  message: string;
  request_id: string;
}

export interface ApiErrorEnvelope {
  error: ApiErrorBody;
}

export class VaultIQApiError extends Error {
  public readonly status: number;
  public readonly code: string;
  public readonly requestId: string;

  constructor(status: number, code: string, message: string, requestId: string) {
    super(message);
    this.name = "VaultIQApiError";
    this.status = status;
    this.code = code;
    this.requestId = requestId;
  }
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface PaginationParams {
  page?: number;
  page_size?: number;
}

export interface ServiceHealthStatus {
  status: "ok" | "degraded" | "unavailable";
  service?: string;
  model_ready?: boolean;
  model_version?: string;
}

export interface SystemHealthResponse {
  main_api: ServiceHealthStatus;
  database: ServiceHealthStatus;
  risk_service: ServiceHealthStatus;
  checked_at: string;
  /** True only when returned by Phase 1 mock adapter. */
  simulated?: boolean;
}
