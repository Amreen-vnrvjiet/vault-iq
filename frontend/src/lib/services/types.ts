/**
 * Service interface contracts separating UI components from transport/mock implementations.
 * Matches docs/API_CONTRACT.md Section 5.
 */

import type {
  AccessPolicy,
  AccessRequest,
  AccessRequestListParams,
  ActivityEvent,
  ActivityListParams,
  AlertDetailResponse,
  AlertListParams,
  AlertSocketEvent,
  AuditLogEntry,
  AuditLogParams,
  CreateAccessRequestInput,
  CreateUserInput,
  Department,
  DocumentAccessOutcome,
  DocumentAccessRequestPayload,
  DocumentListParams,
  DocumentSummary,
  LoginRequest,
  LoginResponse,
  PaginatedResponse,
  ReviewAccessRequestInput,
  RoleDefinition,
  SecurityAlert,
  SystemHealthResponse,
  UpdateAlertInput,
  UpdatePolicyInput,
  UpdateUserInput,
  UploadDocumentInput,
  UserProfile,
} from "@/types";

export interface AuthService {
  login(input: LoginRequest): Promise<LoginResponse>;
  logout(): Promise<void>;
  getCurrentUser(): Promise<UserProfile | null>;
  getMyActivity(params?: ActivityListParams): Promise<PaginatedResponse<ActivityEvent>>;
}

export interface DocumentService {
  listDocuments(params?: DocumentListParams): Promise<PaginatedResponse<DocumentSummary>>;
  getDocument(id: string): Promise<DocumentSummary>;
  uploadDocument(input: UploadDocumentInput): Promise<{
    document: DocumentSummary;
    policy: AccessPolicy;
    request_id: string;
  }>;
  requestAccess(
    id: string,
    payload: DocumentAccessRequestPayload
  ): Promise<{
    outcome: DocumentAccessOutcome;
    blob?: Blob;
  }>;
}

export interface PolicyService {
  getPolicy(documentId: string): Promise<AccessPolicy>;
  updatePolicy(
    documentId: string,
    input: UpdatePolicyInput
  ): Promise<{ policy: AccessPolicy; request_id: string }>;
  listDepartments(): Promise<Department[]>;
  listAssignableUsers(): Promise<Pick<UserProfile, "id" | "employee_code" | "name" | "department_name" | "status">[]>;
}

export interface AccessRequestService {
  listRequests(params?: AccessRequestListParams): Promise<PaginatedResponse<AccessRequest>>;
  createRequest(documentId: string, input: CreateAccessRequestInput): Promise<AccessRequest>;
  reviewRequest(
    requestId: string,
    input: ReviewAccessRequestInput
  ): Promise<{ access_request: AccessRequest; request_id: string }>;
}

export interface AdminService {
  listAlerts(params?: AlertListParams): Promise<PaginatedResponse<SecurityAlert>>;
  getAlertDetail(alertId: string): Promise<AlertDetailResponse>;
  updateAlert(
    alertId: string,
    input: UpdateAlertInput
  ): Promise<{ alert: SecurityAlert; request_id: string }>;
  listAuditLogs(params?: AuditLogParams): Promise<PaginatedResponse<AuditLogEntry>>;
  listUsers(): Promise<UserProfile[]>;
  createUser(input: CreateUserInput): Promise<UserProfile>;
  updateUser(userId: string, input: UpdateUserInput): Promise<UserProfile>;
  listDepartments(): Promise<Department[]>;
  createDepartment(name: string): Promise<Department>;
  listRoles(): Promise<RoleDefinition[]>;
  getSystemHealth(): Promise<SystemHealthResponse>;
}

export interface AlertsStreamClient {
  connect(onEvent: (event: AlertSocketEvent) => void, onStatus?: (state: "connecting" | "open" | "closed") => void): () => void;
}
