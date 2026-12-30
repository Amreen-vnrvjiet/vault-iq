import type { PolicyService } from "@/lib/services/types";
import type { AccessPolicy, Department, UpdatePolicyInput, UserProfile } from "@/types";
import { apiRequest } from "./httpClient";

export const policiesApi: PolicyService = {
  async getPolicy(documentId: string): Promise<AccessPolicy> {
    const res = await apiRequest<{ policy: AccessPolicy }>(
      `/api/v1/documents/${encodeURIComponent(documentId)}/policy`
    );
    return res.policy;
  },

  updatePolicy(
    documentId: string,
    input: UpdatePolicyInput
  ): Promise<{ policy: AccessPolicy; request_id: string }> {
    return apiRequest(`/api/v1/documents/${encodeURIComponent(documentId)}/policy`, {
      method: "PUT",
      body: input,
    });
  },

  async listDepartments(): Promise<Department[]> {
    const res = await apiRequest<{ items: Department[] }>("/api/v1/admin/departments");
    return res.items;
  },

  async listAssignableUsers(): Promise<
    Pick<UserProfile, "id" | "employee_code" | "name" | "department_name" | "status">[]
  > {
    const res = await apiRequest<{ items: UserProfile[] }>("/api/v1/admin/users");
    return res.items.map(({ id, employee_code, name, department_name, status }) => ({
      id,
      employee_code,
      name,
      department_name,
      status,
    }));
  },
};
