import type { DocumentService } from "@/lib/services/types";
import type {
  AccessPolicy,
  DocumentAccessOutcome,
  DocumentAccessRequestPayload,
  DocumentListParams,
  DocumentSummary,
  PaginatedResponse,
  UploadDocumentInput,
} from "@/types";
import { apiRawRequest, apiRequest, buildQueryString, parseErrorResponse } from "./httpClient";

interface StepUpPayload {
  decision: "step_up";
  request_id: string;
  reason_code: string;
  message: string;
  risk_level?: "low" | "medium" | "high";
  risk_score?: number;
  model_version?: string;
}

export const documentsApi: DocumentService = {
  listDocuments(params?: DocumentListParams): Promise<PaginatedResponse<DocumentSummary>> {
    const qs = buildQueryString(params as Record<string, string | number | undefined>);
    return apiRequest<PaginatedResponse<DocumentSummary>>(`/api/v1/documents${qs}`);
  },

  async getDocument(id: string): Promise<DocumentSummary> {
    const res = await apiRequest<{ document: DocumentSummary }>(
      `/api/v1/documents/${encodeURIComponent(id)}`
    );
    return res.document;
  },

  uploadDocument(input: UploadDocumentInput): Promise<{
    document: DocumentSummary;
    policy: AccessPolicy;
    request_id: string;
  }> {
    const formData = new FormData();
    formData.append("file", input.file);
    formData.append("title", input.title);
    if (input.description) formData.append("description", input.description);
    formData.append("sensitivity", input.sensitivity);
    formData.append("policy", JSON.stringify(input.policy));

    return apiRequest("/api/v1/documents", {
      method: "POST",
      body: formData,
      isFormData: true,
    });
  },

  async requestAccess(
    id: string,
    payload: DocumentAccessRequestPayload
  ): Promise<{ outcome: DocumentAccessOutcome; blob?: Blob }> {
    const response = await apiRawRequest(`/api/v1/documents/${encodeURIComponent(id)}/access`, {
      method: "POST",
      body: payload,
    });

    const requestId = response.headers.get("X-Request-Id") ?? "unknown";

    if (response.status === 202) {
      const data = (await response.json()) as StepUpPayload;
      return {
        outcome: {
          decision: "step_up",
          operation: payload.operation,
          request_id: data.request_id || requestId,
          reason_code: data.reason_code,
          message: data.message,
          risk_level: data.risk_level,
          risk_score: data.risk_score,
          model_version: data.model_version,
        },
      };
    }

    if (!response.ok) {
      const err = await parseErrorResponse(response);
      if (err.code === "DECRYPTION_FAILED") {
        return {
          outcome: {
            decision: "decryption_failed",
            operation: payload.operation,
            request_id: err.requestId,
            reason_code: err.code,
            message: err.message,
          },
        };
      }
      if (err.code === "RISK_SERVICE_UNAVAILABLE") {
        return {
          outcome: {
            decision: "risk_unavailable",
            operation: payload.operation,
            request_id: err.requestId,
            reason_code: err.code,
            message: err.message,
          },
        };
      }
      if (err.status === 403) {
        return {
          outcome: {
            decision: "deny",
            operation: payload.operation,
            request_id: err.requestId,
            reason_code: err.code,
            message: err.message,
          },
        };
      }
      throw err;
    }

    const blob = await response.blob();
    const contentDisposition = response.headers.get("Content-Disposition") ?? "";
    const fileNameMatch = contentDisposition.match(/filename="?([^";]+)"?/i);

    return {
      blob,
      outcome: {
        decision: "allow",
        operation: payload.operation,
        request_id: requestId,
        reason_code: "POLICY_ALLOW_LOW_RISK",
        message: "Access authorized and authenticated decryption succeeded.",
        file_name: fileNameMatch?.[1],
        content_type: response.headers.get("Content-Type") ?? undefined,
      },
    };
  },
};
