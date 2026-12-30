/**
 * Frontend runtime configuration.
 *
 * SECURITY BOUNDARY:
 * - Browser talks ONLY to Main FastAPI Backend (NEXT_PUBLIC_MAIN_API_URL).
 * - Never configure or invoke the Risk Intelligence Service (:8001) here.
 * - No secrets or encryption keys belong in NEXT_PUBLIC_* variables.
 */

export type DataMode = "mock" | "api";

const rawMode = (process.env.NEXT_PUBLIC_DATA_MODE ?? "mock").toLowerCase();

export const APP_CONFIG = {
  dataMode: (rawMode === "api" ? "api" : "mock") as DataMode,
  isMockMode: rawMode !== "api",
  mainApiUrl: (process.env.NEXT_PUBLIC_MAIN_API_URL ?? "http://localhost:8000").replace(/\/+$/, ""),
  mainWsUrl: (process.env.NEXT_PUBLIC_MAIN_WS_URL ?? "ws://localhost:8000").replace(/\/+$/, ""),
  csrfCookieName: process.env.NEXT_PUBLIC_CSRF_COOKIE_NAME ?? "vaultiq_csrf",
  maxUploadMb: Number(process.env.NEXT_PUBLIC_MAX_UPLOAD_MB ?? "25") || 25,
} as const;

export const ALLOWED_UPLOAD_EXTENSIONS = [
  ".pdf",
  ".doc",
  ".docx",
  ".xls",
  ".xlsx",
  ".csv",
  ".txt",
  ".md",
  ".png",
  ".jpg",
  ".jpeg",
] as const;
