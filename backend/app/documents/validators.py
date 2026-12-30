"""Upload filename sanitization and content-type/magic-byte validation.

Do not trust the client-provided MIME type alone (docs/PROJECT_SPEC.md FR-02).
"""

from __future__ import annotations

import re
from pathlib import Path

from app.core.errors import VaultIQError

ALLOWED_EXTENSIONS = {
    ".pdf": "application/pdf",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xls": "application/vnd.ms-excel",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".csv": "text/csv",
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}

_ZIP_OFFICE_EXTS = {".docx", ".xlsx"}
_OLE_OFFICE_EXTS = {".doc", ".xls"}
_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._ -]+")


def sanitize_filename(raw_name: str | None) -> str:
    if not raw_name:
        raise VaultIQError(400, "INVALID_REQUEST", "Uploaded file must have a filename.")
    # Strip directory components to defeat path traversal filenames.
    base = Path(raw_name.replace("\\", "/")).name.strip()
    cleaned = _SAFE_NAME_RE.sub("_", base).strip(". ")
    if not cleaned or len(cleaned) > 200:
        raise VaultIQError(400, "INVALID_REQUEST", "Invalid filename.")
    return cleaned


def validate_upload_content(filename: str, payload: bytes, max_bytes: int) -> tuple[str, str]:
    """Return (sanitized_filename, canonical_content_type) or raise VaultIQError."""
    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise VaultIQError(
            415,
            "UNSUPPORTED_FILE_TYPE",
            f"Unsupported file extension '{ext or '(none)'}'.",
        )
    if len(payload) == 0:
        raise VaultIQError(400, "INVALID_REQUEST", "Uploaded file is empty.")
    if len(payload) > max_bytes:
        raise VaultIQError(
            413,
            "FILE_TOO_LARGE",
            f"File exceeds the maximum allowed size of {max_bytes} bytes.",
        )

    # Lightweight magic-byte signature verification for binary formats.
    if ext == ".pdf" and not payload.startswith(b"%PDF-"):
        raise VaultIQError(415, "UNSUPPORTED_FILE_TYPE", "File content does not match PDF signature.")
    if ext == ".png" and not payload.startswith(b"\x89PNG\r\n\x1a\n"):
        raise VaultIQError(415, "UNSUPPORTED_FILE_TYPE", "File content does not match PNG signature.")
    if ext in {".jpg", ".jpeg"} and not payload.startswith(b"\xff\xd8\xff"):
        raise VaultIQError(415, "UNSUPPORTED_FILE_TYPE", "File content does not match JPEG signature.")
    if ext in _ZIP_OFFICE_EXTS and not payload.startswith(b"PK\x03\x04"):
        raise VaultIQError(415, "UNSUPPORTED_FILE_TYPE", "File content does not match Office Open XML signature.")
    if ext in _OLE_OFFICE_EXTS and not payload.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        raise VaultIQError(415, "UNSUPPORTED_FILE_TYPE", "File content does not match legacy Office signature.")
    if ext in {".txt", ".md", ".csv"} and b"\x00" in payload[:1024]:
        raise VaultIQError(415, "UNSUPPORTED_FILE_TYPE", "Text file appears to contain binary data.")

    return safe_name, ALLOWED_EXTENSIONS[ext]
