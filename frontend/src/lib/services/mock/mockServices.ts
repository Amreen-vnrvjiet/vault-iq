/**
 * Isolated in-memory mock service implementations for Phase 1 UI review.
 * Never imported when NEXT_PUBLIC_DATA_MODE=api.
 */

import type {
  AccessRequestService,
  AdminService,
  AlertsStreamClient,
  AuthService,
  DocumentService,
  PolicyService,
} from "@/lib/services/types";
import {
  VaultIQApiError,
  type AccessPolicy,
  type AccessRequest,
  type AuditLogEntry,
  type DocumentSummary,
  type PaginatedResponse,
  type UserProfile,
} from "@/types";
import {
  createInitialMockState,
  evaluateSimulatedOperations,
  MOCK_DOCUMENT_SCENARIOS,
  type MockState,
} from "./mockFixtures";

const MOCK_USER_STORAGE_KEY = "vaultiq_mock_demo_role_user";

const state: MockState = createInitialMockState();

function makeRequestId(): string {
  return `req_sim_${Math.random().toString(36).slice(2, 10).toUpperCase()}`;
}

function paginate<T>(items: T[], page = 1, pageSize = 20): PaginatedResponse<T> {
  const safePage = Math.max(1, page);
  const safeSize = Math.max(1, pageSize);
  const start = (safePage - 1) * safeSize;
  return {
    items: items.slice(start, start + safeSize),
    total: items.length,
    page: safePage,
    page_size: safeSize,
  };
}

function delay(ms = 180): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function getActiveMockUser(): UserProfile | null {
  if (!state.currentUserId && typeof window !== "undefined") {
    const saved = window.sessionStorage.getItem(MOCK_USER_STORAGE_KEY);
    if (saved) state.currentUserId = saved;
  }
  if (!state.currentUserId) return null;
  return state.users.find((u) => u.id === state.currentUserId) ?? null;
}

function requireMockUser(): UserProfile {
  const user = getActiveMockUser();
  if (!user) {
    throw new VaultIQApiError(401, "AUTH_REQUIRED", "Authentication required.", makeRequestId());
  }
  if (user.status === "suspended") {
    throw new VaultIQApiError(423, "ACCOUNT_SUSPENDED", "This account is suspended.", makeRequestId());
  }
  return user;
}

function pushAudit(entry: Omit<AuditLogEntry, "id" | "timestamp" | "simulated">): void {
  state.auditLogs.unshift({
    ...entry,
    id: `aud_${Math.random().toString(36).slice(2, 7)}`,
    timestamp: new Date().toISOString(),
    simulated: true,
  });
}

export const mockAuthService: AuthService = {
  async login(input) {
    await delay(220);
    const normalized = input.email.trim().toLowerCase();
    const user = state.users.find((u) => u.email.toLowerCase() === normalized);
    if (!user) {
      throw new VaultIQApiError(
        401,
        "AUTH_REQUIRED",
        "Invalid credentials. Try ada.chen@vaultiq.demo (employee) or priya.nair@vaultiq.demo (admin).",
        makeRequestId()
      );
    }
    if (user.status === "suspended") {
      throw new VaultIQApiError(423, "ACCOUNT_SUSPENDED", "Account is suspended.", makeRequestId());
    }
    state.currentUserId = user.id;
    if (typeof window !== "undefined") {
      window.sessionStorage.setItem(MOCK_USER_STORAGE_KEY, user.id);
    }
    pushAudit({
      actor_id: user.id,
      actor_label: `${user.employee_code} (${user.name})`,
      action: "auth.login",
      resource_type: "session",
      resource_id: `sess_${user.employee_code}`,
      outcome: "success",
      reason_code: "SESSION_ESTABLISHED",
      correlation_id: makeRequestId(),
    });
    return { user };
  },

  async logout() {
    await delay(120);
    const user = getActiveMockUser();
    if (user) {
      pushAudit({
        actor_id: user.id,
        actor_label: `${user.employee_code} (${user.name})`,
        action: "auth.logout",
        resource_type: "session",
        resource_id: `sess_${user.employee_code}`,
        outcome: "success",
        reason_code: "SESSION_ENDED",
        correlation_id: makeRequestId(),
      });
    }
    state.currentUserId = null;
    if (typeof window !== "undefined") {
      window.sessionStorage.removeItem(MOCK_USER_STORAGE_KEY);
    }
  },

  async getCurrentUser() {
    await delay(80);
    return getActiveMockUser();
  },

  async getMyActivity(params) {
    await delay(160);
    requireMockUser();
    let list = [...state.activity];
    if (params?.event_type) {
      list = list.filter((e) => e.event_type === params.event_type);
    }
    if (params?.outcome && params.outcome !== "all") {
      list = list.filter((e) => e.outcome === params.outcome);
    }
    return paginate(list, params?.page, params?.page_size);
  },
};

export const mockDocumentService: DocumentService = {
  async listDocuments(params) {
    await delay(180);
    const user = requireMockUser();
    let docs = state.documents.map((d) => ({
      ...d,
      permitted_operations: evaluateSimulatedOperations(user, d, state.policies[d.id]),
    }));

    if (params?.search) {
      const q = params.search.toLowerCase();
      docs = docs.filter(
        (d) =>
          d.title.toLowerCase().includes(q) ||
          d.file_name.toLowerCase().includes(q) ||
          d.owner_name.toLowerCase().includes(q)
      );
    }
    if (params?.sensitivity && params.sensitivity !== "all") {
      docs = docs.filter((d) => d.sensitivity === params.sensitivity);
    }
    if (params?.status && params.status !== "all") {
      docs = docs.filter((d) => d.status === params.status);
    }
    if (params?.ownership === "owned") {
      docs = docs.filter((d) => d.owner_id === user.id);
    } else if (params?.ownership === "shared") {
      docs = docs.filter((d) => d.owner_id !== user.id);
    }

    return paginate(docs, params?.page, params?.page_size);
  },

  async getDocument(id) {
    await delay(140);
    const user = requireMockUser();
    const doc = state.documents.find((d) => d.id === id);
    if (!doc) {
      throw new VaultIQApiError(404, "RESOURCE_NOT_FOUND", "Document not found.", makeRequestId());
    }
    return {
      ...doc,
      permitted_operations: evaluateSimulatedOperations(user, doc, state.policies[doc.id]),
    };
  },

  async uploadDocument(input) {
    await delay(320);
    const user = requireMockUser();
    const requestId = makeRequestId();
    const docId = `doc_${String(state.documents.length + 1).padStart(3, "0")}`;
    const nowIso = new Date().toISOString();

    const newDoc: DocumentSummary = {
      id: docId,
      title: input.title,
      description: input.description ?? null,
      sensitivity: input.sensitivity,
      owner_id: user.id,
      owner_name: user.name,
      file_name: input.file.name,
      content_type: input.file.type || "application/octet-stream",
      file_size_bytes: input.file.size,
      algorithm: "AES-256-GCM",
      key_version: "kek-dev-v1 (simulated)",
      status: "active",
      permitted_operations: ["read", "download"],
      policy_summary: {
        default_effect: "deny",
        approval_required: input.policy.approval_required,
        expires_at: input.policy.expires_at,
      },
      created_at: nowIso,
      updated_at: nowIso,
    };

    const newPolicy: AccessPolicy = {
      document_id: docId,
      sensitivity: input.sensitivity,
      default_effect: "deny",
      approval_required: input.policy.approval_required,
      expires_at: input.policy.expires_at,
      assignments: input.policy.assignments.map((a) => ({
        ...a,
        subject_label:
          a.subject_type === "group"
            ? state.departments.find((d) => d.id === a.subject_id)?.name ?? a.subject_id
            : state.users.find((u) => u.employee_code === a.subject_id || u.id === a.subject_id)?.name ?? a.subject_id,
      })),
    };

    state.documents.unshift(newDoc);
    state.policies[docId] = newPolicy;
    MOCK_DOCUMENT_SCENARIOS[docId] = "normal_allow";

    state.activity.unshift({
      id: `act_${Math.random().toString(36).slice(2, 7)}`,
      event_type: "document_upload",
      event_time: nowIso,
      document_id: docId,
      document_title: newDoc.title,
      operation: null,
      outcome: "allowed",
      reason_code: "SIMULATED_UPLOAD_ENCRYPTED",
      device_ref: "dev_9f2a",
      simulated: true,
    });

    pushAudit({
      actor_id: user.id,
      actor_label: `${user.employee_code} (${user.name})`,
      action: "document.upload",
      resource_type: "document",
      resource_id: docId,
      outcome: "success",
      reason_code: "SIMULATED_ENCRYPTED_AND_STORED",
      correlation_id: requestId,
    });

    return { document: newDoc, policy: newPolicy, request_id: requestId };
  },

  async requestAccess(id, payload) {
    await delay(280);
    const user = requireMockUser();
    const requestId = makeRequestId();
    const doc = state.documents.find((d) => d.id === id);
    if (!doc) {
      throw new VaultIQApiError(404, "RESOURCE_NOT_FOUND", "Document not found.", requestId);
    }

    const policy = state.policies[id];
    const permitted = evaluateSimulatedOperations(user, doc, policy);
    const scenario = MOCK_DOCUMENT_SCENARIOS[id] ?? "normal_allow";

    // Step 1: Policy evaluation always runs BEFORE risk assessment.
    if (!permitted.includes(payload.operation)) {
      const isExplicitDeny =
        policy?.assignments.some(
          (a) =>
            a.effect === "deny" &&
            a.operations.includes(payload.operation) &&
            (a.subject_type === "user"
              ? a.subject_id === user.employee_code || a.subject_id === user.id
              : a.subject_id === user.department_id)
        ) ?? false;

      const reasonCode = isExplicitDeny ? "EXPLICIT_DENY_OVERRIDE" : "DEFAULT_DENY_NO_ALLOW";
      pushAudit({
        actor_id: user.id,
        actor_label: `${user.employee_code} (${user.name})`,
        action: `document.access.${payload.operation}`,
        resource_type: "document",
        resource_id: doc.id,
        outcome: "denied",
        reason_code: reasonCode,
        correlation_id: requestId,
      });
      state.activity.unshift({
        id: `act_${Math.random().toString(36).slice(2, 7)}`,
        event_type: `document_${payload.operation}_request`,
        event_time: new Date().toISOString(),
        document_id: doc.id,
        document_title: doc.title,
        operation: payload.operation,
        outcome: "denied",
        reason_code: reasonCode,
        device_ref: payload.device_ref ?? "dev_9f2a",
        simulated: true,
      });

      return {
        outcome: {
          decision: "deny",
          operation: payload.operation,
          request_id: requestId,
          reason_code: reasonCode,
          message: isExplicitDeny
            ? "Access denied: an explicit DENY rule overrides any matching ALLOW assignment."
            : "Access denied: no matching active ALLOW rule grants this operation (default deny).",
          simulated: true,
        },
      };
    }

    // Step 2: Simulated post-policy outcomes matching PROJECT_SPEC.md Section 9.
    if (scenario === "risk_unavailable") {
      pushAudit({
        actor_id: user.id,
        actor_label: `${user.employee_code} (${user.name})`,
        action: `document.access.${payload.operation}`,
        resource_type: "document",
        resource_id: doc.id,
        outcome: "failed",
        reason_code: "RISK_SERVICE_UNAVAILABLE",
        correlation_id: requestId,
      });
      return {
        outcome: {
          decision: "risk_unavailable",
          operation: payload.operation,
          request_id: requestId,
          reason_code: "RISK_SERVICE_UNAVAILABLE",
          message:
            "Simulated safe fallback: Risk Intelligence Service is unavailable. Protected decryption was halted instead of bypassing verification.",
          simulated: true,
        },
      };
    }

    if (scenario === "tampered_ciphertext") {
      pushAudit({
        actor_id: user.id,
        actor_label: `${user.employee_code} (${user.name})`,
        action: `document.access.${payload.operation}`,
        resource_type: "document",
        resource_id: doc.id,
        outcome: "failed",
        reason_code: "DECRYPTION_FAILED",
        correlation_id: requestId,
      });
      return {
        outcome: {
          decision: "decryption_failed",
          operation: payload.operation,
          request_id: requestId,
          reason_code: "DECRYPTION_FAILED",
          message:
            "Simulated fail-closed error: AES-256-GCM authentication tag verification failed. No bytes were released.",
          simulated: true,
        },
      };
    }

    if (scenario === "suspicious_step_up") {
      pushAudit({
        actor_id: user.id,
        actor_label: `${user.employee_code} (${user.name})`,
        action: `document.access.${payload.operation}`,
        resource_type: "document",
        resource_id: doc.id,
        outcome: "step_up",
        reason_code: "STEP_UP_REQUIRED",
        correlation_id: requestId,
      });
      return {
        outcome: {
          decision: "step_up",
          operation: payload.operation,
          request_id: requestId,
          reason_code: "STEP_UP_REQUIRED",
          message:
            "Simulated step-up trigger: authorization passed, but placeholder risk index (58/100, medium) requires additional verification or administrator approval before decryption.",
          risk_level: "medium",
          risk_score: 58,
          model_version: "simulated-placeholder-v0",
          simulated: true,
        },
      };
    }

    pushAudit({
      actor_id: user.id,
      actor_label: `${user.employee_code} (${user.name})`,
      action: `document.access.${payload.operation}`,
      resource_type: "document",
      resource_id: doc.id,
      outcome: "allowed",
      reason_code: "POLICY_ALLOW_LOW_RISK",
      correlation_id: requestId,
    });
    state.activity.unshift({
      id: `act_${Math.random().toString(36).slice(2, 7)}`,
      event_type: `document_${payload.operation}_request`,
      event_time: new Date().toISOString(),
      document_id: doc.id,
      document_title: doc.title,
      operation: payload.operation,
      outcome: "allowed",
      reason_code: "POLICY_ALLOW_LOW_RISK",
      device_ref: payload.device_ref ?? "dev_9f2a",
      simulated: true,
    });

    const mockContent = `VaultIQ Phase 1 Simulated Document Preview\nDocument: ${doc.title}\nSensitivity: ${doc.sensitivity}\nRequest ID: ${requestId}\nNote: No real encrypted file bytes exist in mock mode.`;
    return {
      blob: new Blob([mockContent], { type: "text/plain" }),
      outcome: {
        decision: "allow",
        operation: payload.operation,
        request_id: requestId,
        reason_code: "POLICY_ALLOW_LOW_RISK",
        message:
          "Simulated allow: policy check passed and placeholder risk index is low (19/100). Real decryption occurs only in Main Backend.",
        risk_level: "low",
        risk_score: 19,
        model_version: "simulated-placeholder-v0",
        file_name: doc.file_name,
        content_type: doc.content_type,
        simulated: true,
      },
    };
  },
};

export const mockPolicyService: PolicyService = {
  async getPolicy(documentId) {
    await delay(140);
    const user = requireMockUser();
    const doc = state.documents.find((d) => d.id === documentId);
    if (!doc) {
      throw new VaultIQApiError(404, "RESOURCE_NOT_FOUND", "Document not found.", makeRequestId());
    }
    if (user.role !== "admin" && doc.owner_id !== user.id) {
      throw new VaultIQApiError(
        403,
        "FORBIDDEN",
        "Only the document owner or an administrator may inspect or modify this access policy.",
        makeRequestId()
      );
    }
    return (
      state.policies[documentId] ?? {
        document_id: documentId,
        sensitivity: doc.sensitivity,
        default_effect: "deny",
        approval_required: false,
        expires_at: null,
        assignments: [],
      }
    );
  },

  async updatePolicy(documentId, input) {
    await delay(240);
    const user = requireMockUser();
    const doc = state.documents.find((d) => d.id === documentId);
    if (!doc) {
      throw new VaultIQApiError(404, "RESOURCE_NOT_FOUND", "Document not found.", makeRequestId());
    }
    if (user.role !== "admin" && doc.owner_id !== user.id) {
      throw new VaultIQApiError(
        403,
        "FORBIDDEN",
        "Only the document owner or an administrator may modify this policy.",
        makeRequestId()
      );
    }
    const requestId = makeRequestId();
    const updated: AccessPolicy = {
      document_id: documentId,
      sensitivity: doc.sensitivity,
      default_effect: "deny",
      approval_required: input.approval_required,
      expires_at: input.expires_at,
      assignments: input.assignments.map((a) => ({
        ...a,
        subject_label:
          a.subject_type === "group"
            ? state.departments.find((d) => d.id === a.subject_id)?.name ?? a.subject_id
            : state.users.find((u) => u.employee_code === a.subject_id || u.id === a.subject_id)?.name ?? a.subject_id,
      })),
    };
    state.policies[documentId] = updated;
    doc.policy_summary = {
      default_effect: "deny",
      approval_required: input.approval_required,
      expires_at: input.expires_at,
    };
    doc.updated_at = new Date().toISOString();

    pushAudit({
      actor_id: user.id,
      actor_label: `${user.employee_code} (${user.name})`,
      action: "policy.update",
      resource_type: "policy",
      resource_id: documentId,
      outcome: "success",
      reason_code: "POLICY_UPDATED",
      correlation_id: requestId,
    });

    return { policy: updated, request_id: requestId };
  },

  async listDepartments() {
    await delay(100);
    return [...state.departments];
  },

  async listAssignableUsers() {
    await delay(100);
    return state.users.map(({ id, employee_code, name, department_name, status }) => ({
      id,
      employee_code,
      name,
      department_name,
      status,
    }));
  },
};

export const mockRequestService: AccessRequestService = {
  async listRequests(params) {
    await delay(150);
    const user = requireMockUser();
    let list = [...state.requests];

    if (params?.scope === "mine") {
      list = list.filter((r) => r.requester_id === user.id);
    } else if (params?.scope === "incoming") {
      const ownedIds = new Set(state.documents.filter((d) => d.owner_id === user.id).map((d) => d.id));
      list = list.filter((r) => ownedIds.has(r.document_id));
    } else if (user.role !== "admin") {
      const ownedIds = new Set(state.documents.filter((d) => d.owner_id === user.id).map((d) => d.id));
      list = list.filter((r) => r.requester_id === user.id || ownedIds.has(r.document_id));
    }

    if (params?.status && params.status !== "all") {
      list = list.filter((r) => r.status === params.status);
    }
    return paginate(list, params?.page, params?.page_size);
  },

  async createRequest(documentId, input) {
    await delay(200);
    const user = requireMockUser();
    const doc = state.documents.find((d) => d.id === documentId);
    if (!doc) {
      throw new VaultIQApiError(404, "RESOURCE_NOT_FOUND", "Document not found.", makeRequestId());
    }
    const created: AccessRequest = {
      id: `req_acc_${Math.floor(200 + Math.random() * 799)}`,
      document_id: doc.id,
      document_title: doc.title,
      document_sensitivity: doc.sensitivity,
      requester_id: user.id,
      requester_name: user.name,
      requester_department: user.department_name,
      operation: input.operation,
      justification: input.justification ?? null,
      status: "pending",
      reviewer_id: null,
      reviewer_name: null,
      review_note: null,
      reviewed_at: null,
      created_at: new Date().toISOString(),
    };
    state.requests.unshift(created);
    pushAudit({
      actor_id: user.id,
      actor_label: `${user.employee_code} (${user.name})`,
      action: "access_request.create",
      resource_type: "access_request",
      resource_id: created.id,
      outcome: "success",
      reason_code: "REQUEST_SUBMITTED",
      correlation_id: makeRequestId(),
    });
    return created;
  },

  async reviewRequest(requestId, input) {
    await delay(220);
    const user = requireMockUser();
    const req = state.requests.find((r) => r.id === requestId);
    if (!req) {
      throw new VaultIQApiError(404, "RESOURCE_NOT_FOUND", "Access request not found.", makeRequestId());
    }
    const doc = state.documents.find((d) => d.id === req.document_id);
    if (user.role !== "admin" && doc?.owner_id !== user.id) {
      throw new VaultIQApiError(403, "FORBIDDEN", "Not authorized to review this request.", makeRequestId());
    }
    const corrId = makeRequestId();
    req.status = input.decision;
    req.reviewer_id = user.id;
    req.reviewer_name = user.name;
    req.review_note = input.review_note ?? null;
    req.reviewed_at = new Date().toISOString();

    pushAudit({
      actor_id: user.id,
      actor_label: `${user.employee_code} (${user.name})`,
      action: "access_request.review",
      resource_type: "access_request",
      resource_id: req.id,
      outcome: input.decision === "approved" ? "allowed" : "denied",
      reason_code: input.decision === "approved" ? "REQUEST_APPROVED" : "REQUEST_REJECTED",
      correlation_id: corrId,
    });
    return { access_request: { ...req }, request_id: corrId };
  },
};

export const mockAdminService: AdminService = {
  async listAlerts(params) {
    await delay(160);
    let list = [...state.alerts];
    if (params?.severity && params.severity !== "all") {
      list = list.filter((a) => a.severity === params.severity);
    }
    if (params?.status && params.status !== "all") {
      list = list.filter((a) => a.status === params.status);
    }
    if (params?.search) {
      const q = params.search.toLowerCase();
      list = list.filter(
        (a) =>
          a.user_display_code.toLowerCase().includes(q) ||
          (a.document_title?.toLowerCase().includes(q) ?? false) ||
          a.reason_codes.some((c) => c.toLowerCase().includes(q))
      );
    }
    return paginate(list, params?.page, params?.page_size);
  },

  async getAlertDetail(alertId) {
    await delay(160);
    const alert = state.alerts.find((a) => a.id === alertId);
    if (!alert) {
      throw new VaultIQApiError(404, "RESOURCE_NOT_FOUND", "Alert not found.", makeRequestId());
    }
    return {
      alert: { ...alert },
      risk_assessment: state.riskAssessments[alert.risk_assessment_id] ?? null,
      related_events: state.activity.filter((e) => !alert.document_id || e.document_id === alert.document_id),
    };
  },

  async updateAlert(alertId, input) {
    await delay(200);
    const user = requireMockUser();
    const alert = state.alerts.find((a) => a.id === alertId);
    if (!alert) {
      throw new VaultIQApiError(404, "RESOURCE_NOT_FOUND", "Alert not found.", makeRequestId());
    }
    const requestId = makeRequestId();
    alert.status = input.status;
    alert.resolution_note = input.resolution_note ?? alert.resolution_note;
    if (input.status === "resolved") {
      alert.resolved_by = user.name;
      alert.resolved_at = new Date().toISOString();
    }
    pushAudit({
      actor_id: user.id,
      actor_label: `${user.employee_code} (${user.name})`,
      action: `alert.status.${input.status}`,
      resource_type: "alert",
      resource_id: alert.id,
      outcome: "success",
      reason_code: input.status === "resolved" ? "ALERT_RESOLVED" : "ALERT_UPDATED",
      correlation_id: requestId,
    });
    return { alert: { ...alert }, request_id: requestId };
  },

  async listAuditLogs(params) {
    await delay(150);
    let list = [...state.auditLogs];
    if (params?.actor_id) {
      const q = params.actor_id.toLowerCase();
      list = list.filter(
        (e) => e.actor_id.toLowerCase().includes(q) || e.actor_label.toLowerCase().includes(q)
      );
    }
    if (params?.action) {
      const q = params.action.toLowerCase();
      list = list.filter((e) => e.action.toLowerCase().includes(q));
    }
    if (params?.resource_type && params.resource_type !== "all") {
      list = list.filter((e) => e.resource_type === params.resource_type);
    }
    if (params?.outcome && params.outcome !== "all") {
      list = list.filter((e) => e.outcome === params.outcome);
    }
    if (params?.correlation_id) {
      const q = params.correlation_id.toLowerCase();
      list = list.filter((e) => e.correlation_id.toLowerCase().includes(q));
    }
    if (params?.reason_code) {
      const q = params.reason_code.toLowerCase();
      list = list.filter((e) => e.reason_code.toLowerCase().includes(q));
    }
    return paginate(list, params?.page, params?.page_size);
  },

  async listUsers() {
    await delay(120);
    return [...state.users];
  },

  async createUser(input) {
    await delay(200);
    const admin = requireMockUser();
    const dept = state.departments.find((d) => d.id === input.department_id);
    if (!dept) {
      throw new VaultIQApiError(400, "INVALID_REQUEST", "Selected department does not exist.", makeRequestId());
    }
    const created: UserProfile = {
      id: `usr_${String(state.users.length + 10).padStart(3, "0")}`,
      employee_code: input.employee_code,
      name: input.name,
      email: input.email,
      role: input.role,
      department_id: dept.id,
      department_name: dept.name,
      status: "active",
      created_at: new Date().toISOString(),
    };
    state.users.push(created);
    pushAudit({
      actor_id: admin.id,
      actor_label: `${admin.employee_code} (${admin.name})`,
      action: "user.create",
      resource_type: "user",
      resource_id: created.id,
      outcome: "success",
      reason_code: "USER_CREATED",
      correlation_id: makeRequestId(),
    });
    return created;
  },

  async updateUser(userId, input) {
    await delay(180);
    const admin = requireMockUser();
    const user = state.users.find((u) => u.id === userId);
    if (!user) {
      throw new VaultIQApiError(404, "RESOURCE_NOT_FOUND", "User not found.", makeRequestId());
    }
    if (input.name) user.name = input.name;
    if (input.role) user.role = input.role;
    if (input.status) user.status = input.status;
    if (input.department_id) {
      const dept = state.departments.find((d) => d.id === input.department_id);
      if (dept) {
        user.department_id = dept.id;
        user.department_name = dept.name;
      }
    }
    pushAudit({
      actor_id: admin.id,
      actor_label: `${admin.employee_code} (${admin.name})`,
      action: input.status === "suspended" ? "user.suspend" : "user.update",
      resource_type: "user",
      resource_id: user.id,
      outcome: "success",
      reason_code: input.status === "suspended" ? "ACCOUNT_SUSPENDED" : "USER_UPDATED",
      correlation_id: makeRequestId(),
    });
    return { ...user };
  },

  async listDepartments() {
    await delay(100);
    return [...state.departments];
  },

  async createDepartment(name) {
    await delay(160);
    const admin = requireMockUser();
    const created = {
      id: `dept_${name.toLowerCase().replace(/[^a-z0-9]+/g, "_").slice(0, 12)}`,
      name: name.trim(),
    };
    state.departments.push(created);
    pushAudit({
      actor_id: admin.id,
      actor_label: `${admin.employee_code} (${admin.name})`,
      action: "department.create",
      resource_type: "department",
      resource_id: created.id,
      outcome: "success",
      reason_code: "DEPARTMENT_CREATED",
      correlation_id: makeRequestId(),
    });
    return created;
  },

  async listRoles() {
    await delay(80);
    return [...state.roles];
  },

  async getSystemHealth() {
    await delay(120);
    return {
      main_api: { status: "ok", service: "vaultiq-main-api (mock)" },
      database: { status: "ok" },
      risk_service: {
        status: "degraded",
        service: "vaultiq-risk-service (not connected)",
        model_ready: false,
        model_version: "simulated-placeholder-v0",
      },
      checked_at: new Date().toISOString(),
      simulated: true,
    };
  },
};

export const mockAlertsStream: AlertsStreamClient = {
  connect(_onEvent, onStatus) {
    onStatus?.("closed");
    return () => undefined;
  },
};
