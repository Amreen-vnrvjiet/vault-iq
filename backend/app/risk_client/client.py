"""HTTP client calling Member 2's separate Risk Intelligence Service.

Enforces strict timeouts, schema validation, and fail-safe error translation.
Never sends document contents, emails, credentials, or cryptographic keys.
"""

from __future__ import annotations

import httpx
from pydantic import ValidationError

from app.core.config import get_settings
from app.risk_client.schemas import (
    RiskAssessmentRequest,
    RiskAssessmentResponse,
    RiskHealthResponse,
)


class RiskServiceError(Exception):
    """Raised when the Risk Intelligence Service is unreachable, times out, or returns invalid data."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class RiskServiceClient:
    def __init__(
        self,
        base_url: str | None = None,
        timeout_seconds: float | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        settings = get_settings()
        self.base_url = (base_url or settings.risk_service_url).rstrip("/")
        self.timeout_seconds = (
            timeout_seconds if timeout_seconds is not None else settings.risk_service_timeout_seconds
        )
        self._transport = transport

    def assess(self, payload: RiskAssessmentRequest) -> RiskAssessmentResponse:
        try:
            with httpx.Client(
                base_url=self.base_url,
                timeout=self.timeout_seconds,
                transport=self._transport,
            ) as client:
                response = client.post(
                    "/api/v1/risk/assess",
                    json=payload.model_dump(mode="json"),
                )
        except httpx.TimeoutException as exc:
            raise RiskServiceError(
                "RISK_SERVICE_UNAVAILABLE",
                "Risk assessment timed out; protected access halted safely.",
            ) from exc
        except httpx.HTTPError as exc:
            raise RiskServiceError(
                "RISK_SERVICE_UNAVAILABLE",
                "Risk assessment service is unreachable; protected access halted safely.",
            ) from exc

        if response.status_code == 503:
            raise RiskServiceError(
                "RISK_SERVICE_UNAVAILABLE",
                "Risk model is not ready; protected access halted safely.",
            )
        if response.status_code == 422:
            raise RiskServiceError(
                "RISK_SERVICE_UNAVAILABLE",
                "Risk feature schema mismatch; protected access halted safely.",
            )
        if response.status_code != 200:
            raise RiskServiceError(
                "RISK_SERVICE_UNAVAILABLE",
                f"Risk service returned unexpected status {response.status_code}.",
            )

        try:
            return RiskAssessmentResponse.model_validate(response.json())
        except (ValueError, ValidationError) as exc:
            raise RiskServiceError(
                "RISK_SERVICE_UNAVAILABLE",
                "Risk service returned a malformed response payload.",
            ) from exc

    def check_health(self) -> RiskHealthResponse:
        try:
            with httpx.Client(
                base_url=self.base_url,
                timeout=min(self.timeout_seconds, 2.0),
                transport=self._transport,
            ) as client:
                response = client.get("/health")
            if response.status_code != 200:
                return RiskHealthResponse(status="unavailable", model_ready=False)
            data = RiskHealthResponse.model_validate(response.json())
            return data
        except (httpx.HTTPError, ValueError, ValidationError):
            return RiskHealthResponse(status="unavailable", model_ready=False)
