import type { AdminService } from "@/lib/services/types";
import type {
  AlertDetailResponse,
  AlertListParams,
  AuditLogEntry,
  AuditLogParams,
  CreateUserInput,
  Department,
  PaginatedResponse,
  RoleDefinition,
  SecurityAlert,
  SystemHealthResponse,
  UpdateAlertInput,
  UpdateUserInput,
  UserProfile,
} from "@/types";
import { apiRequest, buildQueryString } from "./httpClient";

export const adminApi: AdminService = {
  listAlerts(params?: AlertListParams): Promise<PaginatedResponse<SecurityAlert>> {
    const qs = buildQueryString(params as Record<string, string | number | undefined>);
    return apiRequest<PaginatedResponse<SecurityAlert>>(`/api/v1/admin/alerts${qs}`);
  },

  getAlertDetail(alertId: string): Promise<AlertDetailResponse> {
    return apiRequest<AlertDetailResponse>(
      `/api/v1/admin/alerts/${encodeURIComponent(alertId)}`
    );
  },

  updateAlert(
    alertId: string,
    input: UpdateAlertInput
  ): Promise<{ alert: SecurityAlert; request_id: string }> {
    return apiRequest(`/api/v1/admin/alerts/${encodeURIComponent(alertId)}`, {
      method: "PATCH",
      body: input,
    });
  },

  listAuditLogs(params?: AuditLogParams): Promise<PaginatedResponse<AuditLogEntry>> {
    const qs = buildQueryString(params as Record<string, string | number | undefined>);
    return apiRequest<PaginatedResponse<AuditLogEntry>>(`/api/v1/admin/audit-logs${qs}`);
  },

  async listUsers(): Promise<UserProfile[]> {
    const res = await apiRequest<{ items: UserProfile[] }>("/api/v1/admin/users");
    return res.items;
  },

  async createUser(input: CreateUserInput): Promise<UserProfile> {
    const res = await apiRequest<{ user: UserProfile }>("/api/v1/admin/users", {
      method: "POST",
      body: input,
    });
    return res.user;
  },

  async updateUser(userId: string, input: UpdateUserInput): Promise<UserProfile> {
    const res = await apiRequest<{ user: UserProfile }>(
      `/api/v1/admin/users/${encodeURIComponent(userId)}`,
      { method: "PATCH", body: input }
    );
    return res.user;
  },

  async listDepartments(): Promise<Department[]> {
    const res = await apiRequest<{ items: Department[] }>("/api/v1/admin/departments");
    return res.items;
  },

  async createDepartment(name: string): Promise<Department> {
    const res = await apiRequest<{ department: Department }>("/api/v1/admin/departments", {
      method: "POST",
      body: { name },
    });
    return res.department;
  },

  async listRoles(): Promise<RoleDefinition[]> {
    const res = await apiRequest<{ items: RoleDefinition[] }>("/api/v1/admin/roles");
    return res.items;
  },

  getSystemHealth(): Promise<SystemHealthResponse> {
    return apiRequest<SystemHealthResponse>("/api/v1/admin/system-health");
  },
};
