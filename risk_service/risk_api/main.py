"""Run from risk_service with python -m uvicorn risk_api.main:app --port 8001."""
from contextlib import asynccontextmanager
import hmac
import logging
import os
from pathlib import Path
import re
from uuid import uuid4

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jsonschema import ValidationError
from pydantic import ValidationError as ResponseValidationError

from explainability.attribution import ExplanationCache
from models.train_models import SERVICE
from risk_api.schemas import AssessmentRequest, AssessmentResponse
from risk_engine.engine import ModelUnavailable, RiskEngine
from risk_engine.rules import POLICY


LOG = logging.getLogger("vaultiq.risk")
BEARER = HTTPBearer(auto_error=False)
SERVICE_NAME = "vaultiq-risk-service"


def correlation_id(value):
    if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", value):
        return value
    return uuid4().hex


def error(status, code, message, request_id):
    return JSONResponse(status_code=status, content={
        "error": {"code": code, "message": message, "request_id": request_id}
    })


@asynccontextmanager
async def lifespan(app):
    app.state.engine = None
    app.state.explanations = None
    app.state.credential = os.environ.get("VAULTIQ_RISK_SERVICE_TOKEN")
    directory = Path(os.environ.get("VAULTIQ_RISK_MODEL_DIR", SERVICE / "data/api-v1"))
    try:
        engine = RiskEngine(directory)
        if not all("shap_background" in model for model in engine.models.values()):
            raise ModelUnavailable("Missing explanation background")
        app.state.explanations = ExplanationCache(engine.models)
        app.state.engine = engine
    except (ModelUnavailable, OSError, ValueError):
        LOG.error("model_startup_failed")
    try:
        yield
    finally:
        if app.state.explanations:
            app.state.explanations.close()


app = FastAPI(title="VaultIQ Risk Service", lifespan=lifespan, docs_url=None,
              redoc_url=None, openapi_url=None)


@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    body = exc.body if isinstance(exc.body, dict) else {}
    return error(422, "FEATURE_SCHEMA_MISMATCH", "Invalid risk assessment request.",
                 correlation_id(body.get("request_id")))


@app.get("/health")
def health():
    return {"status": "ok", "service": SERVICE_NAME}


@app.get("/api/v1/risk/readiness")
def readiness(request: Request):
    state = request.app.state
    ready = state.engine is not None and bool(state.credential)
    result = {
        "status": "ok" if ready else "unavailable", "service": SERVICE_NAME,
        "model_ready": ready, "ready": ready, "contract_version": "2.0",
        "model_version": "vaultiq-iforest-v1" if ready else None,
        "model_versions": {kind: bundle["model_version"] for kind, bundle in state.engine.models.items()}
        if ready else {},
        "policy_version": POLICY["version"],
    }
    if not ready:
        result["message"] = "Check service credentials and packaged model artifacts."
    return JSONResponse(result, status_code=200 if ready else 503)


@app.post("/api/v1/risk/assess", response_model=AssessmentResponse)
def assess(payload: AssessmentRequest, request: Request,
           authorization: HTTPAuthorizationCredentials | None = Depends(BEARER)):
    state = request.app.state
    request_id = correlation_id(payload.request_id)
    if not state.credential:
        return error(503, "MODEL_NOT_READY", "Risk service is not configured.", request_id)
    if not authorization or not hmac.compare_digest(
            authorization.credentials.encode("utf8"), state.credential.encode("utf8")):
        return error(401, "SERVICE_UNAUTHORIZED", "Service authentication required.", request_id)
    if state.engine is None:
        return error(503, "MODEL_NOT_READY", "Risk models are unavailable.", request_id)
    try:
        result = state.engine.assess(payload.model_dump(), explanations=state.explanations)
    except (ValueError, ValidationError):
        return error(422, "FEATURE_SCHEMA_MISMATCH", "Invalid risk assessment request.", request_id)
    except Exception:
        LOG.error("assessment_failed request_id=%s", request_id)
        return error(503, "MODEL_NOT_READY", "Risk assessment unavailable.", request_id)
    try:
        response = AssessmentResponse.model_validate(result)
    except ResponseValidationError:
        return error(503, "MODEL_NOT_READY", "Risk assessment unavailable.", request_id)
    LOG.info("assessment request_id=%s recommendation=%s", request_id, response.recommendation)
    return response
