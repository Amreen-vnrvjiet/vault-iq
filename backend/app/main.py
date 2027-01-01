"""VaultIQ Main FastAPI application entrypoint."""

from __future__ import annotations

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.admin_ops.router import router as admin_ops_router
from app.auth.dependencies import require_admin
from app.auth.router import router as auth_router
from app.core.config import get_settings
from app.core.errors import RequestIdMiddleware, register_exception_handlers
from app.core.security import utc_now
from app.db.models import User
from app.db.session import check_database_health
from app.documents.router import get_risk_client, router as documents_router
from app.requests.router import router as requests_router
from app.risk_client.client import RiskServiceClient
from app.users.router import admin_users_router, users_router
from app.ws.router import router as ws_router


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="VaultIQ Main API",
        version="0.1.0",
        docs_url="/docs" if settings.app_env != "production" else None,
        redoc_url=None,
    )

    app.add_middleware(RequestIdMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-CSRF-Token", "X-Request-Id"],
        expose_headers=["X-Request-Id", "X-Risk-Decision"],
    )

    register_exception_handlers(app)

    app.include_router(auth_router)
    app.include_router(users_router)
    app.include_router(admin_users_router)
    app.include_router(documents_router)
    app.include_router(requests_router)
    app.include_router(admin_ops_router)
    app.include_router(ws_router)

    @app.get("/health", tags=["health"])
    def health() -> dict[str, str]:
        return {"status": "ok", "service": settings.app_name}

    @app.get("/api/v1/admin/system-health", tags=["health"])
    def system_health(
        _admin: User = Depends(require_admin),
        risk_client: RiskServiceClient = Depends(get_risk_client),
    ) -> dict:
        db_ok = check_database_health()
        if not settings.risk_service_enabled:
            risk_status: dict = {"status": "unavailable", "model_ready": False, "ready": False}
        else:
            ready_resp = risk_client.check_readiness()
            risk_status = {
                "status": "ok" if ready_resp.status == "ok" and ready_resp.ready and ready_resp.model_ready else "unavailable",
                "ready": ready_resp.ready,
                "model_ready": ready_resp.model_ready,
                "contract_version": ready_resp.contract_version,
                "model_version": ready_resp.model_version,
                "model_versions": ready_resp.model_versions,
                "policy_version": ready_resp.policy_version,
            }
        return {
            "main_api": {"status": "ok", "service": settings.app_name},
            "database": {"status": "ok" if db_ok else "unavailable"},
            "risk_service": risk_status,
            "checked_at": utc_now().isoformat(),
        }

    return app


app = create_app()
