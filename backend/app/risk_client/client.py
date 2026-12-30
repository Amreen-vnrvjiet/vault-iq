"""HTTP client calling Member 2's separate Risk Intelligence Service (Contract v2.0).

Enforces strict timeouts, Bearer authentication, readiness checks, schema validation,
correlation ID verification, and fail-safe error translation.
Never sends document contents, emails, credentials, or cryptographic keys.
"""

from __future__ import annotations

import httpx
from pydantic import ValidationError

from app.core.config import get_settings
from app.risk_client.schemas import (
    RiskAssessmentRequestV2,
    RiskAssessmentResponseV2,
    RiskHealthResponse,
    RiskReadinessResponse,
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
        service_token: str | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        settings = get_settings()
        self.base_url = (base_url or settings.risk_service_url).rstrip("/")
        self.timeout_seconds = (
            timeout_seconds if timeout_seconds is not None else settings.risk_service_timeout_seconds
        )
        self.service_token = (
            service_token if service_token is not None else settings.risk_service_token
        ).strip()
        self._transport = transport

    def assess(self, payload: RiskAssessmentRequestV2) -> RiskAssessmentResponseV2:
        if not self.service_token:
            raise RiskServiceError(
                "RISK_SERVICE_UNAVAILABLE",
                "Risk service credential is not configured; protected access halted safely.",
            )

        headers = {"Authorization": f"Bearer {self.service_token}"}
        try:
            with httpx.Client(
                base_url=self.base_url,
                timeout=self.timeout_seconds,
                transport=self._transport,
            ) as client:
                response = client.post(
                    "/api/v1/risk/assess",
                    json=payload.model_dump(mode="json"),
                    headers=headers,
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

        if response.status_code == 401:
            raise RiskServiceError(
                "RISK_SERVICE_UNAVAILABLE",
                "Risk service authentication failed; protected access halted safely.",
            )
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
            parsed = RiskAssessmentResponseV2.model_validate(response.json())
        except (ValueError, ValidationError) as exc:
            raise RiskServiceError(
                "RISK_SERVICE_UNAVAILABLE",
                "Risk service returned a malformed response payload.",
            ) from exc

        if (
            parsed.contract_version != "2.0"
            or parsed.request_id != payload.request_id
            or parsed.user_id != payload.user_id
        ):
            raise RiskServiceError(
                "RISK_SERVICE_UNAVAILABLE",
                "Risk service response correlation check failed; protected access halted safely.",
            )
        return parsed

    def check_readiness(self) -> RiskReadinessResponse:
        try:
            with httpx.Client(
                base_url=self.base_url,
                timeout=min(self.timeout_seconds, 2.0),
                transport=self._transport,
            ) as client:
                response = client.get("/api/v1/risk/readiness")
            if response.status_code != 200:
                return RiskReadinessResponse(status="unavailable", model_ready=False, ready=False)
            data = RiskReadinessResponse.model_validate(response.json())
            if data.contract_version != "2.0" or not (data.ready and data.model_ready):
                return RiskReadinessResponse(
                    status="unavailable",
                    service=data.service,
                    model_ready=False,
                    ready=False,
                    contract_version=data.contract_version,
                    model_version=data.model_version,
                    model_versions=data.model_versions,
                    policy_version=data.policy_version,
                    message=data.message or "Risk service is not ready for contract v2.0.",
                )
            return data
        except (httpx.HTTPError, ValueError, ValidationError):
            return RiskReadinessResponse(status="unavailable", model_ready=False, ready=False)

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
            return RiskHealthResponse.model_validate(response.json())
        except (httpx.HTTPError, ValueError, ValidationError):
            return RiskHealthResponse(status="unavailable", model_ready=False)
