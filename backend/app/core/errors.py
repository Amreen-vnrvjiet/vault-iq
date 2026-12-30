"""Standardized error responses matching docs/API_CONTRACT.md Section 4.

Never expose stack traces, secrets, database internals, or raw personal data
in HTTP error responses.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

logger = logging.getLogger("vaultiq.api")


class VaultIQError(Exception):
    """Domain error mapped cleanly to the shared API error envelope."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def get_request_id(request: Request) -> str:
    rid = getattr(request.state, "request_id", None)
    return rid if isinstance(rid, str) and rid else f"req_{uuid.uuid4().hex[:16]}"


def error_response(status_code: int, code: str, message: str, request_id: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "request_id": request_id,
            }
        },
        headers={"X-Request-Id": request_id},
    )


class RequestIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Any) -> Any:
        incoming = request.headers.get("X-Request-Id", "").strip()
        # Accept safe short correlation IDs only; otherwise generate server-side.
        if incoming and len(incoming) <= 64 and incoming.replace("_", "").replace("-", "").isalnum():
            request_id = incoming
        else:
            request_id = f"req_{uuid.uuid4().hex[:16]}"
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-Id"] = request_id
        return response


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(VaultIQError)
    async def handle_vaultiq_error(request: Request, exc: VaultIQError) -> JSONResponse:
        return error_response(exc.status_code, exc.code, exc.message, get_request_id(request))

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, _exc: RequestValidationError) -> JSONResponse:
        return error_response(
            400,
            "INVALID_REQUEST",
            "Request payload failed validation. Check required fields and formats.",
            get_request_id(request),
        )

    @app.exception_handler(HTTPException)
    async def handle_http_exception(request: Request, exc: HTTPException) -> JSONResponse:
        code_map = {
            400: "INVALID_REQUEST",
            401: "AUTH_REQUIRED",
            403: "FORBIDDEN",
            404: "RESOURCE_NOT_FOUND",
            409: "CONFLICT",
            413: "FILE_TOO_LARGE",
            415: "UNSUPPORTED_FILE_TYPE",
            423: "ACCOUNT_SUSPENDED",
            429: "RATE_LIMITED",
            503: "RISK_SERVICE_UNAVAILABLE",
        }
        code = code_map.get(exc.status_code, "INTERNAL_ERROR")
        message = exc.detail if isinstance(exc.detail, str) else "The request could not be completed."
        return error_response(exc.status_code, code, message, get_request_id(request))

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        request_id = get_request_id(request)
        logger.exception("Unhandled error request_id=%s type=%s", request_id, type(exc).__name__)
        return error_response(
            500,
            "INTERNAL_ERROR",
            "An unexpected internal error occurred.",
            request_id,
        )
