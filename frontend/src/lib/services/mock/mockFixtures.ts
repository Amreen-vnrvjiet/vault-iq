/**
 * PHASE 1 REVIEW MOCK STORE — SYNTHETIC DATA ONLY.
 *
 * IMPORTANT (per AGENTS.md Rule #10):
 * - Nothing in this file represents real ML model output, real encryption,
 *   or real backend authorization.
 * - Every risk score, alert, and activity record carries `simulated: true`
 *   and placeholder model version "simulated-placeholder-v0".
 * - This module is NEVER imported when NEXT_PUBLIC_DATA_MODE=api.
 */

import type {
  AccessPolicy,
  AccessRequest,
  ActivityEvent,
  AuditLogEntry,
  Department,
  DocumentOperation,
  DocumentSummary,
  RiskAssessment,
  RoleDefinition,
  SecurityAlert,
  UserProfile,
} from "@/types";

export const MOCK_ROLES: RoleDefinition[] = [
  { id: "role_emp", name: "employee" },
  { id: "role_admin", name: "admin" },
];

export const MOCK_DEPARTMENTS: Department[] = [
  { id: "dept_eng", name: "Engineering" },
  { id: "dept_fin", name: "Finance" },
  { id: "dept_sec", name: "Security Operations" },
  { id: "dept_hr", name: "Human Resources" },
];

export const MOCK_USERS: UserProfile[] = [
  {
    id: "usr_001",
    employee_code: "emp_001",
    name: "Ada Chen",
    email: "ada.chen@vaultiq.demo",
    role: "employee",
    department_id: "dept_eng",
    department_name: "Engineering",
    status: "active",
    created_at: "2026-09-12T08:30:00Z",
  },
  {
    id: "usr_002",
    employee_code: "emp_002",
    name: "Marcus Rivera",
    email: "marcus.rivera@vaultiq.demo",
    role: "employee",
    department_id: "dept_fin",
    department_name: "Finance",
    status: "active",
    created_at: "2026-09-18T10:15:00Z",
  },
  {
    id: "usr_003",
    employee_code: "emp_003",
    name: "Priya Nair",
    email: "priya.nair@vaultiq.demo",
    role: "admin",
    department_id: "dept_sec",
    department_name: "Security Operations",
    status: "active",
    created_at: "2026-09-01T09:00:00Z",
  },
  {
    id: "usr_004",
    employee_code: "emp_004",
    name: "David Okafor",
    email: "david.okafor@vaultiq.demo",
    role: "employee",
    department_id: "dept_hr",
    department_name: "Human Resources",
    status: "active",
    created_at: "2026-10-03T11:00:00Z",
  },
  {
    id: "usr_009",
    employee_code: "emp_009",
    name: "Liam Brooks",
    email: "liam.brooks@vaultiq.demo",
    role: "employee",
    department_id: "dept_eng",
    department_name: "Engineering",
    status: "active",
    created_at: "2026-10-10T14:20:00Z",
  },
];

/**
 * Demo scenario tags attached only to mock documents so reviewers can easily
 * exercise all 6 documented scenarios from docs/PROJECT_SPEC.md Section 9.
 */
export type MockDocumentScenario =
  | "normal_allow"
  | "unauthorized_deny"
  | "explicit_deny_override"
  | "suspicious_step_up"
  | "tampered_ciphertext"
  | "risk_unavailable";

export const MOCK_DOCUMENT_SCENARIOS: Record<string, MockDocumentScenario> = {
  doc_001: "normal_allow",
  doc_002: "suspicious_step_up",
  doc_003: "explicit_deny_override",
  doc_004: "unauthorized_deny",
  doc_005: "tampered_ciphertext",
  doc_006: "risk_unavailable",
};

const now = Date.now();
const minsAgo = (m: number) => new Date(now - m * 60_000).toISOString();
const hoursAgo = (h: number) => new Date(now - h * 3_600_000).toISOString();
const daysAgo = (d: number) => new Date(now - d * 86_400_000).toISOString();
const daysAhead = (d: number) => new Date(now + d * 86_400_000).toISOString();

export const MOCK_DOCUMENTS: DocumentSummary[] = [
  {
    id: "doc_001",
    title: "Q4 Platform Architecture Review",
    description: "Target architecture notes for internal service isolation and audit logging.",
    sensitivity: "confidential",
    owner_id: "usr_001",
    owner_name: "Ada Chen",
    file_name: "q4-platform-architecture.pdf",
    content_type: "application/pdf",
    file_size_bytes: 2_480_128,
    algorithm: "AES-256-GCM",
    key_version: "kek-dev-v1",
    status: "active",
    permitted_operations: ["read", "download"],
    policy_summary: { default_effect: "deny", approval_required: false, expires_at: daysAhead(60) },
    created_at: daysAgo(12),
    updated_at: daysAgo(2),
  },
  {
    id: "doc_002",
    title: "FY26 Operating Budget Draft",
    description: "Department-level budget allocation workbook. Triggers simulated step-up verification in Phase 1.",
    sensitivity: "restricted",
    owner_id: "usr_002",
    owner_name: "Marcus Rivera",
    file_name: "fy26-operating-budget.xlsx",
    content_type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    file_size_bytes: 1_142_784,
    algorithm: "AES-256-GCM",
    key_version: "kek-dev-v1",
    status: "active",
    permitted_operations: ["read", "download"],
    policy_summary: { default_effect: "deny", approval_required: true, expires_at: daysAhead(30) },
    created_at: daysAgo(9),
    updated_at: hoursAgo(18),
  },
  {
    id: "doc_003",
    title: "Incident Response Runbook",
    description: "Escalation procedures for Engineering & SecOps. Demonstrates explicit DENY overriding group ALLOW.",
    sensitivity: "confidential",
    owner_id: "usr_003",
    owner_name: "Priya Nair",
    file_name: "ir-runbook-v3.pdf",
    content_type: "application/pdf",
    file_size_bytes: 984_320,
    algorithm: "AES-256-GCM",
    key_version: "kek-dev-v1",
    status: "active",
    permitted_operations: [],
    policy_summary: { default_effect: "deny", approval_required: false, expires_at: null },
    created_at: daysAgo(20),
    updated_at: daysAgo(5),
  },
  {
    id: "doc_004",
    title: "Annual Compensation Summary",
    description: "Restricted HR planning record. No allow rule matches emp_001 (default deny demo).",
    sensitivity: "restricted",
    owner_id: "usr_004",
    owner_name: "David Okafor",
    file_name: "annual-compensation-summary.pdf",
    content_type: "application/pdf",
    file_size_bytes: 632_410,
    algorithm: "AES-256-GCM",
    key_version: "kek-dev-v1",
    status: "active",
    permitted_operations: [],
    policy_summary: { default_effect: "deny", approval_required: true, expires_at: daysAhead(14) },
    created_at: daysAgo(7),
    updated_at: daysAgo(1),
  },
  {
    id: "doc_005",
    title: "Vendor Security Questionnaire",
    description: "Internal checklist. Simulates GCM authentication tag failure (fail-closed decryption).",
    sensitivity: "internal",
    owner_id: "usr_001",
    owner_name: "Ada Chen",
    file_name: "vendor-sec-questionnaire.docx",
    content_type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    file_size_bytes: 418_240,
    algorithm: "AES-256-GCM",
    key_version: "kek-dev-v1",
    status: "active",
    permitted_operations: ["read", "download"],
    policy_summary: { default_effect: "deny", approval_required: false, expires_at: null },
    created_at: daysAgo(15),
    updated_at: daysAgo(4),
  },
  {
    id: "doc_006",
    title: "Engineering Onboarding Handbook",
    description: "General internal handbook. Simulates Risk Service unavailable safe fallback.",
    sensitivity: "public",
    owner_id: "usr_001",
    owner_name: "Ada Chen",
    file_name: "engineering-onboarding.pdf",
    content_type: "application/pdf",
    file_size_bytes: 1_845_000,
    algorithm: "AES-256-GCM",
    key_version: "kek-dev-v1",
    status: "active",
    permitted_operations: ["read", "download"],
    policy_summary: { default_effect: "deny", approval_required: false, expires_at: null },
    created_at: daysAgo(30),
    updated_at: daysAgo(10),
  },
];

export const MOCK_POLICIES: Record<string, AccessPolicy> = {
  doc_001: {
    document_id: "doc_001",
    sensitivity: "confidential",
    default_effect: "deny",
    approval_required: false,
    expires_at: daysAhead(60),
    assignments: [
      {
        subject_type: "user",
        subject_id: "emp_001",
        subject_label: "Ada Chen (emp_001)",
        effect: "allow",
        operations: ["read", "download"],
        expires_at: null,
      },
      {
        subject_type: "group",
        subject_id: "dept_eng",
        subject_label: "Engineering",
        effect: "allow",
        operations: ["read"],
        expires_at: daysAhead(60),
      },
      {
        subject_type: "user",
        subject_id: "emp_009",
        subject_label: "Liam Brooks (emp_009)",
        effect: "deny",
        operations: ["read", "download"],
        expires_at: null,
      },
    ],
  },
  doc_002: {
    document_id: "doc_002",
    sensitivity: "restricted",
    default_effect: "deny",
    approval_required: true,
    expires_at: daysAhead(30),
    assignments: [
      {
        subject_type: "group",
        subject_id: "dept_fin",
        subject_label: "Finance",
        effect: "allow",
        operations: ["read", "download"],
        expires_at: daysAhead(30),
      },
      {
        subject_type: "user",
        subject_id: "emp_001",
        subject_label: "Ada Chen (emp_001)",
        effect: "allow",
        operations: ["read", "download"],
        expires_at: daysAhead(14),
      },
    ],
  },
  doc_003: {
    document_id: "doc_003",
    sensitivity: "confidential",
    default_effect: "deny",
    approval_required: false,
    expires_at: null,
    assignments: [
      {
        subject_type: "group",
        subject_id: "dept_eng",
        subject_label: "Engineering",
        effect: "allow",
        operations: ["read", "download"],
        expires_at: null,
      },
      {
        subject_type: "user",
        subject_id: "emp_001",
        subject_label: "Ada Chen (emp_001)",
        effect: "deny",
        operations: ["read", "download"],
        expires_at: null,
      },
    ],
  },
  doc_004: {
    document_id: "doc_004",
    sensitivity: "restricted",
    default_effect: "deny",
    approval_required: true,
    expires_at: daysAhead(14),
    assignments: [
      {
        subject_type: "group",
        subject_id: "dept_hr",
        subject_label: "Human Resources",
        effect: "allow",
        operations: ["read"],
        expires_at: daysAhead(14),
      },
    ],
  },
  doc_005: {
    document_id: "doc_005",
    sensitivity: "internal",
    default_effect: "deny",
    approval_required: false,
    expires_at: null,
    assignments: [
      {
        subject_type: "group",
        subject_id: "dept_eng",
        subject_label: "Engineering",
        effect: "allow",
        operations: ["read", "download"],
        expires_at: null,
      },
    ],
  },
  doc_006: {
    document_id: "doc_006",
    sensitivity: "public",
    default_effect: "deny",
    approval_required: false,
    expires_at: null,
    assignments: [
      {
        subject_type: "group",
        subject_id: "dept_eng",
        subject_label: "Engineering",
        effect: "allow",
        operations: ["read", "download"],
        expires_at: null,
      },
    ],
  },
};

export const MOCK_ACCESS_REQUESTS: AccessRequest[] = [
  {
    id: "req_acc_101",
    document_id: "doc_004",
    document_title: "Annual Compensation Summary",
    document_sensitivity: "restricted",
    requester_id: "usr_001",
    requester_name: "Ada Chen",
    requester_department: "Engineering",
    operation: "read",
    justification: "Need high-level headcount alignment for Q1 engineering capacity review.",
    status: "pending",
    reviewer_id: null,
    reviewer_name: null,
    review_note: null,
    reviewed_at: null,
    created_at: hoursAgo(3),
  },
  {
    id: "req_acc_102",
    document_id: "doc_001",
    document_title: "Q4 Platform Architecture Review",
    document_sensitivity: "confidential",
    requester_id: "usr_002",
    requester_name: "Marcus Rivera",
    requester_department: "Finance",
    operation: "download",
    justification: "Cloud infrastructure cost validation for annual budget forecast.",
    status: "pending",
    reviewer_id: null,
    reviewer_name: null,
    review_note: null,
    reviewed_at: null,
    created_at: hoursAgo(5),
  },
  {
    id: "req_acc_103",
    document_id: "doc_002",
    document_title: "FY26 Operating Budget Draft",
    document_sensitivity: "restricted",
    requester_id: "usr_009",
    requester_name: "Liam Brooks",
    requester_department: "Engineering",
    operation: "download",
    justification: "Reviewing server procurement estimates.",
    status: "rejected",
    reviewer_id: "usr_003",
    reviewer_name: "Priya Nair",
    review_note: "Explicit policy restriction applies; share redacted summary instead.",
    reviewed_at: daysAgo(1),
    created_at: daysAgo(2),
  },
];

export const MOCK_RISK_ASSESSMENTS: Record<string, RiskAssessment> = {
  ra_001: {
    request_id: "req_01JSIM0001",
    user_id: "emp_009",
    model_version: "simulated-placeholder-v0",
    feature_schema_version: "provisional-v0",
    daily_anomaly_score: 0.42,
    session_anomaly_score: 0.84,
    risk_score: 81,
    risk_level: "high",
    recommendation: "restrict",
    reason_codes: ["UNUSUAL_DEVICE_ACTIVITY", "HIGH_DOWNLOAD_ACTIVITY", "AFTER_HOURS_SPIKE"],
    explanation: [
      { feature: "distinct_devices", direction: "increases_anomaly", contribution: 0.34 },
      { feature: "recent_download_requests", direction: "increases_anomaly", contribution: 0.28 },
      { feature: "after_hours_activity_count", direction: "increases_anomaly", contribution: 0.19 },
      { feature: "session_duration_minutes", direction: "decreases_anomaly", contribution: 0.05 },
    ],
    explanation_method: "Simulated placeholder contributions (not live SHAP output)",
    assessed_at: minsAgo(24),
    simulated: true,
  },
  ra_002: {
    request_id: "req_01JSIM0002",
    user_id: "emp_001",
    model_version: "simulated-placeholder-v0",
    feature_schema_version: "provisional-v0",
    daily_anomaly_score: 0.29,
    session_anomaly_score: 0.56,
    risk_score: 58,
    risk_level: "medium",
    recommendation: "step_up",
    reason_codes: ["NEW_DEVICE_DETECTED", "SENSITIVE_DOCUMENT_ACCESS"],
    explanation: [
      { feature: "new_device", direction: "increases_anomaly", contribution: 0.24 },
      { feature: "recent_download_requests", direction: "increases_anomaly", contribution: 0.14 },
      { feature: "failed_access_attempts", direction: "decreases_anomaly", contribution: 0.08 },
    ],
    explanation_method: "Simulated placeholder contributions (not live SHAP output)",
    assessed_at: hoursAgo(2),
    simulated: true,
  },
  ra_003: {
    request_id: "req_01JSIM0003",
    user_id: "emp_002",
    model_version: "simulated-placeholder-v0",
    feature_schema_version: "provisional-v0",
    daily_anomaly_score: 0.14,
    session_anomaly_score: 0.18,
    risk_score: 19,
    risk_level: "low",
    recommendation: "allow",
    reason_codes: ["BASELINE_BEHAVIOUR"],
    explanation: [
      { feature: "distinct_devices", direction: "decreases_anomaly", contribution: 0.12 },
      { feature: "daily_login_count", direction: "decreases_anomaly", contribution: 0.09 },
    ],
    explanation_method: "Simulated placeholder contributions (not live SHAP output)",
    assessed_at: daysAgo(1),
    simulated: true,
  },
};

export const MOCK_ALERTS: SecurityAlert[] = [
  {
    id: "alt_001",
    user_id: "usr_009",
    user_display_code: "emp_009",
    department_name: "Engineering",
    document_id: "doc_002",
    document_title: "FY26 Operating Budget Draft",
    risk_assessment_id: "ra_001",
    severity: "high",
    status: "open",
    risk_score: 81,
    model_version: "simulated-placeholder-v0",
    reason_codes: ["UNUSUAL_DEVICE_ACTIVITY", "HIGH_DOWNLOAD_ACTIVITY", "AFTER_HOURS_SPIKE"],
    resolution_note: null,
    created_at: minsAgo(24),
    resolved_by: null,
    resolved_at: null,
    simulated: true,
  },
  {
    id: "alt_002",
    user_id: "usr_001",
    user_display_code: "emp_001",
    department_name: "Engineering",
    document_id: "doc_002",
    document_title: "FY26 Operating Budget Draft",
    risk_assessment_id: "ra_002",
    severity: "medium",
    status: "investigating",
    risk_score: 58,
    model_version: "simulated-placeholder-v0",
    reason_codes: ["NEW_DEVICE_DETECTED", "SENSITIVE_DOCUMENT_ACCESS"],
    resolution_note: null,
    created_at: hoursAgo(2),
    resolved_by: null,
    resolved_at: null,
    simulated: true,
  },
  {
    id: "alt_003",
    user_id: "usr_002",
    user_display_code: "emp_002",
    department_name: "Finance",
    document_id: "doc_001",
    document_title: "Q4 Platform Architecture Review",
    risk_assessment_id: "ra_003",
    severity: "low",
    status: "resolved",
    risk_score: 19,
    model_version: "simulated-placeholder-v0",
    reason_codes: ["BASELINE_BEHAVIOUR"],
    resolution_note: "Confirmed routine cross-team access after review.",
    created_at: daysAgo(1),
    resolved_by: "Priya Nair",
    resolved_at: hoursAgo(16),
    simulated: true,
  },
];

export const MOCK_ACTIVITY_EVENTS: ActivityEvent[] = [
  {
    id: "act_001",
    event_type: "document_download_request",
    event_time: minsAgo(45),
    document_id: "doc_001",
    document_title: "Q4 Platform Architecture Review",
    operation: "download",
    outcome: "allowed",
    reason_code: "POLICY_ALLOW_LOW_RISK",
    device_ref: "dev_9f2a",
    simulated: true,
  },
  {
    id: "act_002",
    event_type: "document_read_request",
    event_time: hoursAgo(2),
    document_id: "doc_002",
    document_title: "FY26 Operating Budget Draft",
    operation: "read",
    outcome: "step_up",
    reason_code: "STEP_UP_REQUIRED",
    device_ref: "dev_c31d",
    simulated: true,
  },
  {
    id: "act_003",
    event_type: "document_read_request",
    event_time: hoursAgo(4),
    document_id: "doc_003",
    document_title: "Incident Response Runbook",
    operation: "read",
    outcome: "denied",
    reason_code: "EXPLICIT_DENY_OVERRIDE",
    device_ref: "dev_9f2a",
    simulated: true,
  },
  {
    id: "act_004",
    event_type: "auth_login",
    event_time: hoursAgo(6),
    document_id: null,
    document_title: null,
    operation: null,
    outcome: "allowed",
    reason_code: "SESSION_ESTABLISHED",
    device_ref: "dev_9f2a",
    simulated: true,
  },
  {
    id: "act_005",
    event_type: "document_upload",
    event_time: daysAgo(2),
    document_id: "doc_001",
    document_title: "Q4 Platform Architecture Review",
    operation: null,
    outcome: "allowed",
    reason_code: "ENCRYPTED_AND_STORED",
    device_ref: "dev_9f2a",
    simulated: true,
  },
];

export const MOCK_AUDIT_LOGS: AuditLogEntry[] = [
  {
    id: "aud_901",
    actor_id: "usr_009",
    actor_label: "emp_009 (Liam Brooks)",
    action: "document.access.download",
    resource_type: "document",
    resource_id: "doc_002",
    outcome: "restricted",
    reason_code: "RISK_HIGH_RESTRICT",
    timestamp: minsAgo(24),
    correlation_id: "req_01JSIM0001",
    simulated: true,
  },
  {
    id: "aud_902",
    actor_id: "usr_001",
    actor_label: "emp_001 (Ada Chen)",
    action: "document.access.download",
    resource_type: "document",
    resource_id: "doc_001",
    outcome: "allowed",
    reason_code: "POLICY_ALLOW_LOW_RISK",
    timestamp: minsAgo(45),
    correlation_id: "req_01JSIM0011",
    simulated: true,
  },
  {
    id: "aud_903",
    actor_id: "usr_001",
    actor_label: "emp_001 (Ada Chen)",
    action: "document.access.read",
    resource_type: "document",
    resource_id: "doc_002",
    outcome: "step_up",
    reason_code: "STEP_UP_REQUIRED",
    timestamp: hoursAgo(2),
    correlation_id: "req_01JSIM0002",
    simulated: true,
  },
  {
    id: "aud_904",
    actor_id: "usr_001",
    actor_label: "emp_001 (Ada Chen)",
    action: "document.access.read",
    resource_type: "document",
    resource_id: "doc_003",
    outcome: "denied",
    reason_code: "EXPLICIT_DENY_OVERRIDE",
    timestamp: hoursAgo(4),
    correlation_id: "req_01JSIM0014",
    simulated: true,
  },
  {
    id: "aud_905",
    actor_id: "usr_003",
    actor_label: "emp_003 (Priya Nair)",
    action: "policy.update",
    resource_type: "policy",
    resource_id: "doc_003",
    outcome: "success",
    reason_code: "POLICY_UPDATED",
    timestamp: daysAgo(1),
    correlation_id: "req_01JSIM0019",
    simulated: true,
  },
  {
    id: "aud_906",
    actor_id: "usr_003",
    actor_label: "emp_003 (Priya Nair)",
    action: "access_request.review",
    resource_type: "access_request",
    resource_id: "req_acc_103",
    outcome: "denied",
    reason_code: "REQUEST_REJECTED",
    timestamp: daysAgo(1),
    correlation_id: "req_01JSIM0021",
    simulated: true,
  },
];

export interface MockState {
  currentUserId: string | null;
  users: UserProfile[];
  departments: Department[];
  roles: RoleDefinition[];
  documents: DocumentSummary[];
  policies: Record<string, AccessPolicy>;
  requests: AccessRequest[];
  alerts: SecurityAlert[];
  riskAssessments: Record<string, RiskAssessment>;
  activity: ActivityEvent[];
  auditLogs: AuditLogEntry[];
}

export function createInitialMockState(): MockState {
  return {
    currentUserId: null,
    users: structuredClone(MOCK_USERS),
    departments: structuredClone(MOCK_DEPARTMENTS),
    roles: structuredClone(MOCK_ROLES),
    documents: structuredClone(MOCK_DOCUMENTS),
    policies: structuredClone(MOCK_POLICIES),
    requests: structuredClone(MOCK_ACCESS_REQUESTS),
    alerts: structuredClone(MOCK_ALERTS),
    riskAssessments: structuredClone(MOCK_RISK_ASSESSMENTS),
    activity: structuredClone(MOCK_ACTIVITY_EVENTS),
    auditLogs: structuredClone(MOCK_AUDIT_LOGS),
  };
}

/**
 * Mirrors policy precedence (explicit deny > allow > default deny) strictly
 * for Phase 1 UI simulation. Real enforcement ALWAYS runs in the Main Backend.
 */
export function evaluateSimulatedOperations(
  user: UserProfile,
  doc: DocumentSummary,
  policy: AccessPolicy | undefined
): DocumentOperation[] {
  if (user.role === "admin") return ["read", "download"];
  if (!policy) return doc.owner_id === user.id ? ["read", "download"] : [];

  const ops: DocumentOperation[] = ["read", "download"];
  const allowed: DocumentOperation[] = [];
  const nowMs = Date.now();

  if (policy.expires_at && new Date(policy.expires_at).getTime() <= nowMs) {
    return [];
  }

  for (const op of ops) {
    const activeMatching = policy.assignments.filter((a) => {
      if (!a.operations.includes(op)) return false;
      if (a.expires_at && new Date(a.expires_at).getTime() <= nowMs) return false;
      if (a.subject_type === "user") {
        return a.subject_id === user.employee_code || a.subject_id === user.id;
      }
      return a.subject_id === user.department_id;
    });

    // Explicit deny ALWAYS overrides allow.
    const hasDeny = activeMatching.some((a) => a.effect === "deny");
    const hasAllow = activeMatching.some((a) => a.effect === "allow");
    if (!hasDeny && (hasAllow || doc.owner_id === user.id)) {
      allowed.push(op);
    }
  }
  return allowed;
}
