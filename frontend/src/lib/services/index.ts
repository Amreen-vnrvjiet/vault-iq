/**
 * Single service factory selecting EITHER real Main API clients OR clearly
 * separated Phase 1 mock services based on NEXT_PUBLIC_DATA_MODE.
 *
 * UI components MUST import services from here — never directly from mock/.
 */

import { APP_CONFIG } from "@/lib/config";
import { adminApi } from "./api/adminApi";
import { alertsSocketApi } from "./api/alertsSocket";
import { authApi } from "./api/authApi";
import { documentsApi } from "./api/documentsApi";
import { policiesApi } from "./api/policiesApi";
import { requestsApi } from "./api/requestsApi";
import {
  mockAdminService,
  mockAlertsStream,
  mockAuthService,
  mockDocumentService,
  mockPolicyService,
  mockRequestService,
} from "./mock/mockServices";
import type {
  AccessRequestService,
  AdminService,
  AlertsStreamClient,
  AuthService,
  DocumentService,
  PolicyService,
} from "./types";

export const authService: AuthService = APP_CONFIG.isMockMode ? mockAuthService : authApi;
export const documentService: DocumentService = APP_CONFIG.isMockMode
  ? mockDocumentService
  : documentsApi;
export const policyService: PolicyService = APP_CONFIG.isMockMode ? mockPolicyService : policiesApi;
export const requestService: AccessRequestService = APP_CONFIG.isMockMode
  ? mockRequestService
  : requestsApi;
export const adminService: AdminService = APP_CONFIG.isMockMode ? mockAdminService : adminApi;
export const alertsStreamClient: AlertsStreamClient = APP_CONFIG.isMockMode
  ? mockAlertsStream
  : alertsSocketApi;

export type {
  AccessRequestService,
  AdminService,
  AlertsStreamClient,
  AuthService,
  DocumentService,
  PolicyService,
};
