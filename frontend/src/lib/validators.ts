/**
 * Client-side UX validators.
 * IMPORTANT: These improve user feedback only; Main Backend performs authoritative validation.
 */

import { ALLOWED_UPLOAD_EXTENSIONS, APP_CONFIG } from "./config";

export function validateUploadFile(file: File | null): string | null {
  if (!file) return "Select a file to encrypt and upload.";
  if (file.size === 0) return "The selected file is empty.";
  const maxBytes = APP_CONFIG.maxUploadMb * 1024 * 1024;
  if (file.size > maxBytes) {
    return `File exceeds the ${APP_CONFIG.maxUploadMb} MB limit.`;
  }
  const lower = file.name.toLowerCase();
  const hasAllowedExt = ALLOWED_UPLOAD_EXTENSIONS.some((ext) => lower.endsWith(ext));
  if (!hasAllowedExt) {
    return `Unsupported file type. Allowed: ${ALLOWED_UPLOAD_EXTENSIONS.join(", ")}.`;
  }
  return null;
}

export function validateEmail(email: string): string | null {
  const trimmed = email.trim();
  if (!trimmed) return "Email is required.";
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmed)) {
    return "Enter a valid work email address.";
  }
  return null;
}
