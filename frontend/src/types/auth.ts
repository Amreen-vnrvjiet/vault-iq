/**
 * Authentication, role, department, and user profile types.
 * Matches docs/API_CONTRACT.md Section 5.
 * Note: Document ownership is modeled per-document (documents.owner_id),
 * not as a separate login role.
 */

export type UserRole = "employee" | "admin";

export type UserStatus = "active" | "suspended";

export interface Department {
  id: string;
  name: string;
}

export interface RoleDefinition {
  id: string;
  name: UserRole;
}

export interface UserProfile {
  id: string;
  employee_code: string;
  name: string;
  email: string;
  role: UserRole;
  department_id: string;
  department_name: string;
  status: UserStatus;
  created_at: string;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface LoginResponse {
  user: UserProfile;
}

export interface CreateUserInput {
  employee_code: string;
  name: string;
  email: string;
  password: string;
  role: UserRole;
  department_id: string;
}

export interface UpdateUserInput {
  name?: string;
  role?: UserRole;
  department_id?: string;
  status?: UserStatus;
}
