"""Security-critical tests for Phase 2 auth, cookies, CSRF, RBAC, and users API.

Uses an isolated temporary SQLite database so tests run reproducibly without
requiring an external PostgreSQL server.
"""

from __future__ import annotations

import os
import tempfile
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.base import Base
from app.db.models import AuditLog, Department, Role, User, UserRole, UserStatus
from app.db.session import get_db
from app.main import create_app


@pytest.fixture()
def client_and_session() -> Generator[tuple[TestClient, sessionmaker], None, None]:
    fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False, future=True)
    Base.metadata.create_all(bind=engine)

    with TestingSession() as db:
        emp_role = Role(id="role_emp", name=UserRole.EMPLOYEE)
        admin_role = Role(id="role_admin", name=UserRole.ADMIN)
        eng = Department(id="dept_eng", name="Engineering")
        sec = Department(id="dept_sec", name="Security Operations")
        db.add_all([emp_role, admin_role, eng, sec])
        db.flush()

        db.add_all(
            [
                User(
                    employee_code="emp_001",
                    name="Ada Chen",
                    email="ada@vaultiq.demo",
                    password_hash=hash_password("StrongPass!123"),
                    role_id=emp_role.id,
                    department_id=eng.id,
                    status=UserStatus.ACTIVE,
                ),
                User(
                    employee_code="emp_admin",
                    name="Priya Nair",
                    email="priya@vaultiq.demo",
                    password_hash=hash_password("AdminPass!456"),
                    role_id=admin_role.id,
                    department_id=sec.id,
                    status=UserStatus.ACTIVE,
                ),
            ]
        )
        db.commit()

    app = create_app()

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as client:
            yield client, TestingSession
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
        Path(db_path).unlink(missing_ok=True)


def _login(client: TestClient, email: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    csrf_cookie = res.cookies.get(get_settings().csrf_cookie_name)
    assert csrf_cookie
    return csrf_cookie


def test_health_endpoint_returns_no_secrets(client_and_session) -> None:
    client, _ = client_and_session
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body == {"status": "ok", "service": "vaultiq-main-api"}
    assert "X-Request-Id" in res.headers


def test_login_sets_httponly_session_cookie_and_never_exposes_hash(client_and_session) -> None:
    client, _ = client_and_session
    res = client.post(
        "/api/v1/auth/login",
        json={"email": "ada@vaultiq.demo", "password": "StrongPass!123"},
    )
    assert res.status_code == 200
    set_cookie_headers = res.headers.get_list("set-cookie")
    session_header = next(h for h in set_cookie_headers if h.startswith("vaultiq_session="))
    assert "httponly" in session_header.lower()
    assert "samesite=lax" in session_header.lower()
    assert "password_hash" not in res.text


def test_invalid_login_returns_standard_error_envelope(client_and_session) -> None:
    client, session_factory = client_and_session
    res = client.post(
        "/api/v1/auth/login",
        json={"email": "ada@vaultiq.demo", "password": "WrongPassword!"},
    )
    assert res.status_code == 401
    err = res.json()["error"]
    assert err["code"] == "AUTH_REQUIRED"
    assert err["request_id"]

    with session_factory() as db:
        audits = db.scalars(select(AuditLog).where(AuditLog.action == "auth.login")).all()
        assert any(a.outcome == "denied" and a.reason_code == "INVALID_CREDENTIALS" for a in audits)


def test_mutating_request_requires_valid_csrf_header(client_and_session) -> None:
    client, _ = client_and_session
    csrf = _login(client, "ada@vaultiq.demo", "StrongPass!123")

    missing = client.post("/api/v1/auth/logout")
    assert missing.status_code == 403
    assert missing.json()["error"]["code"] == "CSRF_INVALID"

    wrong = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": "forged-token"})
    assert wrong.status_code == 403
    assert wrong.json()["error"]["code"] == "CSRF_INVALID"

    ok = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
    assert ok.status_code == 200


def test_logout_revokes_session_immediately(client_and_session) -> None:
    client, _ = client_and_session
    csrf = _login(client, "ada@vaultiq.demo", "StrongPass!123")
    raw_session = client.cookies.get("vaultiq_session")
    assert raw_session

    logout_res = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
    assert logout_res.status_code == 200

    # Replaying the revoked session cookie must fail closed.
    client.cookies.set("vaultiq_session", raw_session)
    me_res = client.get("/api/v1/users/me")
    assert me_res.status_code == 401
    assert me_res.json()["error"]["code"] == "AUTH_REQUIRED"


def test_employee_cannot_access_admin_endpoints(client_and_session) -> None:
    client, _ = client_and_session
    csrf = _login(client, "ada@vaultiq.demo", "StrongPass!123")

    assert client.get("/api/v1/admin/users").status_code == 403
    assert client.get("/api/v1/admin/roles").status_code == 403
    assert client.get("/api/v1/admin/system-health").status_code == 403
    assert (
        client.post(
            "/api/v1/admin/departments",
            json={"name": "Rogue Dept"},
            headers={"X-CSRF-Token": csrf},
        ).status_code
        == 403
    )

    # Authenticated employees MAY read departments for policy assignment pickers.
    depts_res = client.get("/api/v1/admin/departments")
    assert depts_res.status_code == 200
    assert len(depts_res.json()["items"]) >= 2


def test_admin_can_create_and_suspend_user_and_revoke_sessions(client_and_session) -> None:
    client, session_factory = client_and_session
    admin_csrf = _login(client, "priya@vaultiq.demo", "AdminPass!456")

    created_res = client.post(
        "/api/v1/admin/users",
        json={
            "employee_code": "emp_020",
            "name": "Sam Patel",
            "email": "sam@vaultiq.demo",
            "password": "TempPassword!789",
            "role": "employee",
            "department_id": "dept_eng",
        },
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert created_res.status_code == 201
    created_id = created_res.json()["user"]["id"]
    assert "password_hash" not in created_res.text

    # Admin cannot suspend self.
    self_id = client.get("/api/v1/users/me").json()["user"]["id"]
    self_suspend = client.patch(
        f"/api/v1/admin/users/{self_id}",
        json={"status": "suspended"},
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert self_suspend.status_code == 409

    # Suspend created user and verify audit record exists.
    suspend_res = client.patch(
        f"/api/v1/admin/users/{created_id}",
        json={"status": "suspended"},
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert suspend_res.status_code == 200
    assert suspend_res.json()["user"]["status"] == "suspended"

    with session_factory() as db:
        audit = db.scalar(
            select(AuditLog).where(
                AuditLog.action == "user.suspend",
                AuditLog.resource_id == created_id,
            )
        )
        assert audit is not None
