/**
 * Centralized HTTP client for the Main FastAPI Backend ONLY.
 *
 * Security design (agreed V1 decisions):
 * - Uses credentials: "include" so HttpOnly session cookies travel automatically.
 * - Never stores or reads auth tokens from localStorage/sessionStorage.
 * - Reads non-HttpOnly CSRF cookie and attaches X-CSRF-Token on mutating methods.
 * - Parses standardized API_CONTRACT.md Section 4 error envelopes.
 */

import { APP_CONFIG } from "@/lib/config";
import { VaultIQApiError, type ApiErrorEnvelope } from "@/types";

const MUTATING_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const escaped = name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const match = document.cookie.match(new RegExp(`(?:^|; )${escaped}=([^;]*)`));
  return match?.[1] ? decodeURIComponent(match[1]) : null;
}

export function buildQueryString(params?: Record<string, string | number | boolean | undefined | null>): string {
  if (!params) return "";
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "" && value !== "all") {
      search.set(key, String(value));
    }
  }
  const qs = search.toString();
  return qs ? `?${qs}` : "";
}

async function parseErrorResponse(response: Response): Promise<VaultIQApiError> {
  const fallbackRequestId = response.headers.get("X-Request-Id") ?? "unknown";
  try {
    const data = (await response.json()) as Partial<ApiErrorEnvelope>;
    if (data?.error?.code && data?.error?.message) {
      return new VaultIQApiError(
        response.status,
        data.error.code,
        data.error.message,
        data.error.request_id || fallbackRequestId
      );
    }
  } catch {
    // Non-JSON error body; fall through to safe generic message.
  }
  return new VaultIQApiError(
    response.status,
    response.status === 401 ? "AUTH_REQUIRED" : "INTERNAL_ERROR",
    "The request could not be completed. Please try again.",
    fallbackRequestId
  );
}

export interface RequestOptions extends Omit<RequestInit, "body"> {
  body?: unknown;
  isFormData?: boolean;
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const method = (options.method ?? "GET").toUpperCase();
  const headers = new Headers(options.headers);

  if (MUTATING_METHODS.has(method)) {
    const csrfToken = readCookie(APP_CONFIG.csrfCookieName);
    if (csrfToken) {
      headers.set("X-CSRF-Token", csrfToken);
    }
  }

  let body: BodyInit | undefined;
  if (options.isFormData && options.body instanceof FormData) {
    body = options.body;
  } else if (options.body !== undefined) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(options.body);
  }

  const response = await fetch(`${APP_CONFIG.mainApiUrl}${path}`, {
    ...options,
    method,
    headers,
    body,
    credentials: "include",
    cache: "no-store",
  });

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }

  return (await response.json()) as T;
}

export async function apiRawRequest(path: string, options: RequestOptions = {}): Promise<Response> {
  const method = (options.method ?? "GET").toUpperCase();
  const headers = new Headers(options.headers);

  if (MUTATING_METHODS.has(method)) {
    const csrfToken = readCookie(APP_CONFIG.csrfCookieName);
    if (csrfToken) {
      headers.set("X-CSRF-Token", csrfToken);
    }
  }

  let body: BodyInit | undefined;
  if (options.body !== undefined) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(options.body);
  }

  return fetch(`${APP_CONFIG.mainApiUrl}${path}`, {
    ...options,
    method,
    headers,
    body,
    credentials: "include",
    cache: "no-store",
  });
}

export { parseErrorResponse };
