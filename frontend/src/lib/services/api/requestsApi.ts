import type { AccessRequestService } from "@/lib/services/types";
import type {
  AccessRequest,
  AccessRequestListParams,
  CreateAccessRequestInput,
  PaginatedResponse,
  ReviewAccessRequestInput,
} from "@/types";
import { apiRequest, buildQueryString } from "./httpClient";

export const requestsApi: AccessRequestService = {
  listRequests(params?: AccessRequestListParams): Promise<PaginatedResponse<AccessRequest>> {
    const qs = buildQueryString(params as Record<string, string | number | undefined>);
    return apiRequest<PaginatedResponse<AccessRequest>>(`/api/v1/access-requests${qs}`);
  },

  async createRequest(documentId: string, input: CreateAccessRequestInput): Promise<AccessRequest> {
    const res = await apiRequest<{ access_request: AccessRequest }>(
      `/api/v1/documents/${encodeURIComponent(documentId)}/access-requests`,
      { method: "POST", body: input }
    );
    return res.access_request;
  },

  reviewRequest(
    requestId: string,
    input: ReviewAccessRequestInput
  ): Promise<{ access_request: AccessRequest; request_id: string }> {
    return apiRequest(`/api/v1/access-requests/${encodeURIComponent(requestId)}/review`, {
      method: "POST",
      body: input,
    });
  },
};
