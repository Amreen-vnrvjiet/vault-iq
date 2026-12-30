import type { AuthService } from "@/lib/services/types";
import {
  VaultIQApiError,
  type ActivityEvent,
  type ActivityListParams,
  type LoginRequest,
  type LoginResponse,
  type PaginatedResponse,
  type UserProfile,
} from "@/types";
import { apiRequest, buildQueryString } from "./httpClient";

export const authApi: AuthService = {
  login(input: LoginRequest): Promise<LoginResponse> {
    return apiRequest<LoginResponse>("/api/v1/auth/login", {
      method: "POST",
      body: input,
    });
  },

  async logout(): Promise<void> {
    await apiRequest<{ ok: boolean }>("/api/v1/auth/logout", {
      method: "POST",
    });
  },

  async getCurrentUser(): Promise<UserProfile | null> {
    try {
      const response = await apiRequest<{ user: UserProfile }>("/api/v1/users/me");
      return response.user;
    } catch (error) {
      if (error instanceof VaultIQApiError && error.status === 401) {
        return null;
      }
      throw error;
    }
  },

  getMyActivity(params?: ActivityListParams): Promise<PaginatedResponse<ActivityEvent>> {
    const qs = buildQueryString(params as Record<string, string | number | undefined>);
    return apiRequest<PaginatedResponse<ActivityEvent>>(`/api/v1/users/me/activity${qs}`);
  },
};
