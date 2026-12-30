"""Integration & security tests for upload encryption, policies, retrieval, requests, and audits."""

from __future__ import annotations

import base64
import json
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
from app.db.models import AuditLog, Department, Document, Role, User, UserRole, UserStatus
from app.db.session import get_db
from app.main import create_app


@pytest.fixture()
def env_and_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[tuple[TestClient, sessionmaker, Path], None, None]:
    kek_b64 = base64.b64encode(os.urandom(32)).decode("ascii")
    storage_dir = tmp_path / "encrypted_store"
    monkeypatch.setenv("KEK_BASE64", kek_b64)
    monkeypatch.setenv("KEK_KEY_ID", "kek-test-v1")
    monkeypatch.setenv("ENCRYPTED_STORAGE_DIR", str(storage_dir))
    monkeypatch.setenv("RISK_SERVICE_ENABLED", "false")
    get_settings.cache_clear()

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
        fin = Department(id="dept_fin", name="Finance")
        db.add_all([emp_role, admin_role, eng, fin])
        db.flush()

        db.add_all(
            [
                User(
                    employee_code="emp_001",
                    name="Ada Chen",
                    email="ada@vaultiq.demo",
                    password_hash=hash_password("AdaPass!123"),
                    role_id=emp_role.id,
                    department_id=eng.id,
                    status=UserStatus.ACTIVE,
                ),
                User(
                    employee_code="emp_002",
                    name="Marcus Rivera",
                    email="marcus@vaultiq.demo",
                    password_hash=hash_password("MarcusPass!123"),
                    role_id=emp_role.id,
                    department_id=fin.id,
                    status=UserStatus.ACTIVE,
                ),
                User(
                    employee_code="emp_009",
                    name="Liam Brooks",
                    email="liam@vaultiq.demo",
                    password_hash=hash_password("LiamPass!123"),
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
                    department_id=eng.id,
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
            yield client, TestingSession, storage_dir
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()
        engine.dispose()
        Path(db_path).unlink(missing_ok=True)


def _login(client: TestClient, email: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    csrf = res.cookies.get("vaultiq_csrf")
    assert csrf
    return csrf


def test_upload_encrypts_at_rest_and_enforces_explicit_deny_and_tamper_fail_closed(env_and_client) -> None:
    client, session_factory, storage_dir = env_and_client

    # Owner Ada uploads a confidential text file: allow Engineering, explicitly DENY emp_009.
    ada_csrf = _login(client, "ada@vaultiq.demo", "AdaPass!123")
    original_bytes = b"VaultIQ top-secret architecture note - never store plaintext!"
    policy_payload = {
        "default_effect": "deny",
        "approval_required": False,
        "expires_at": None,
        "assignments": [
            {
                "subject_type": "group",
                "subject_id": "dept_eng",
                "effect": "allow",
                "operations": ["read", "download"],
            },
            {
                "subject_type": "user",
                "subject_id": "emp_009",
                "effect": "deny",
                "operations": ["read", "download"],
            },
        ],
    }

    upload_res = client.post(
        "/api/v1/documents",
        files={"file": ("arch-notes.txt", original_bytes, "text/plain")},
        data={
            "title": "Architecture Notes",
            "description": "Confidential review",
            "sensitivity": "confidential",
            "policy": json.dumps(policy_payload),
        },
        headers={"X-CSRF-Token": ada_csrf},
    )
    assert upload_res.status_code == 201
    doc_id = upload_res.json()["document"]["id"]
    assert "storage_key" not in upload_res.text
    assert "wrapped_dek" not in upload_res.text
    assert "nonce" not in upload_res.text

    # Stored file on disk MUST be ciphertext, never plaintext.
    enc_files = list(storage_dir.glob("*.enc"))
    assert len(enc_files) == 1
    assert original_bytes not in enc_files[0].read_bytes()

    # Owner can download exact original bytes.
    owner_dl = client.post(
        f"/api/v1/documents/{doc_id}/access",
        json={"operation": "download"},
        headers={"X-CSRF-Token": ada_csrf},
    )
    assert owner_dl.status_code == 200
    assert owner_dl.content == original_bytes

    # Unauthorized user (Finance, no allow rule) -> denied (403 POLICY_DENIED).
    marcus_csrf = _login(client, "marcus@vaultiq.demo", "MarcusPass!123")
    denied_marcus = client.post(
        f"/api/v1/documents/{doc_id}/access",
        json={"operation": "read"},
        headers={"X-CSRF-Token": marcus_csrf},
    )
    assert denied_marcus.status_code == 403
    assert denied_marcus.json()["error"]["code"] == "POLICY_DENIED"

    # Non-owner cannot view or edit policy.
    assert client.get(f"/api/v1/documents/{doc_id}/policy").status_code == 403

    # Explicitly denied user (emp_009 is IN Engineering, which has allow) -> DENIED.
    liam_csrf = _login(client, "liam@vaultiq.demo", "LiamPass!123")
    denied_liam = client.post(
        f"/api/v1/documents/{doc_id}/access",
        json={"operation": "read"},
        headers={"X-CSRF-Token": liam_csrf},
    )
    assert denied_liam.status_code == 403
    assert denied_liam.json()["error"]["code"] == "POLICY_DENIED"

    # Tamper ciphertext on disk -> owner decryption MUST fail closed (500 DECRYPTION_FAILED).
    raw_cipher = bytearray(enc_files[0].read_bytes())
    raw_cipher[3] ^= 0xAA
    enc_files[0].write_bytes(bytes(raw_cipher))

    ada_csrf = _login(client, "ada@vaultiq.demo", "AdaPass!123")
    tampered_res = client.post(
        f"/api/v1/documents/{doc_id}/access",
        json={"operation": "read"},
        headers={"X-CSRF-Token": ada_csrf},
    )
    assert tampered_res.status_code == 500
    assert tampered_res.json()["error"]["code"] == "DECRYPTION_FAILED"

    # Admin can inspect audit trail showing denied explicit-deny & failed decryption.
    _login(client, "priya@vaultiq.demo", "AdminPass!456")
    audit_res = client.get("/api/v1/admin/audit-logs")
    assert audit_res.status_code == 200
    reason_codes = {item["reason_code"] for item in audit_res.json()["items"]}
    assert "EXPLICIT_DENY_OVERRIDE" in reason_codes
    assert "DEFAULT_DENY_NO_ALLOW" in reason_codes
    assert "DECRYPTION_FAILED" in reason_codes


def test_spoofed_pdf_magic_bytes_rejected(env_and_client) -> None:
    client, _, _ = env_and_client
    csrf = _login(client, "ada@vaultiq.demo", "AdaPass!123")

    res = client.post(
        "/api/v1/documents",
        files={"file": ("fake.pdf", b"not actually a pdf file", "application/pdf")},
        data={
            "title": "Spoofed PDF",
            "sensitivity": "internal",
            "policy": json.dumps({"default_effect": "deny", "assignments": []}),
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert res.status_code == 415
    assert res.json()["error"]["code"] == "UNSUPPORTED_FILE_TYPE"


def test_approval_required_flow_and_risk_service_fail_safe(env_and_client, monkeypatch: pytest.MonkeyPatch) -> None:
    client, _, _ = env_and_client
    ada_csrf = _login(client, "ada@vaultiq.demo", "AdaPass!123")

    policy_payload = {
        "default_effect": "deny",
        "approval_required": True,
        "expires_at": None,
        "assignments": [
            {
                "subject_type": "group",
                "subject_id": "dept_fin",
                "effect": "allow",
                "operations": ["read"],
            }
        ],
    }
    upload_res = client.post(
        "/api/v1/documents",
        files={"file": ("budget.txt", b"FY26 numbers", "text/plain")},
        data={
            "title": "FY26 Budget",
            "sensitivity": "restricted",
            "policy": json.dumps(policy_payload),
        },
        headers={"X-CSRF-Token": ada_csrf},
    )
    assert upload_res.status_code == 201
    doc_id = upload_res.json()["document"]["id"]

    # Marcus (Finance) has allow rule, but approval_required=True blocks access until approved.
    marcus_csrf = _login(client, "marcus@vaultiq.demo", "MarcusPass!123")
    blocked = client.post(
        f"/api/v1/documents/{doc_id}/access",
        json={"operation": "read"},
        headers={"X-CSRF-Token": marcus_csrf},
    )
    assert blocked.status_code == 403

    # Marcus submits access request.
    req_res = client.post(
        f"/api/v1/documents/{doc_id}/access-requests",
        json={"operation": "read", "justification": "Quarterly audit check"},
        headers={"X-CSRF-Token": marcus_csrf},
    )
    assert req_res.status_code == 201
    req_id = req_res.json()["access_request"]["id"]

    # Owner Ada approves request.
    ada_csrf = _login(client, "ada@vaultiq.demo", "AdaPass!123")
    review_res = client.post(
        f"/api/v1/access-requests/{req_id}/review",
        json={"decision": "approved", "review_note": "Confirmed need."},
        headers={"X-CSRF-Token": ada_csrf},
    )
    assert review_res.status_code == 200

    # Now Marcus can read the decrypted document.
    marcus_csrf = _login(client, "marcus@vaultiq.demo", "MarcusPass!123")
    allowed = client.post(
        f"/api/v1/documents/{doc_id}/access",
        json={"operation": "read"},
        headers={"X-CSRF-Token": marcus_csrf},
    )
    assert allowed.status_code == 200
    assert allowed.content == b"FY26 numbers"

    # When RISK_SERVICE_ENABLED=true and Risk Service is unavailable -> fail safe (503).
    monkeypatch.setenv("RISK_SERVICE_ENABLED", "true")
    get_settings.cache_clear()
    fail_safe = client.post(
        f"/api/v1/documents/{doc_id}/access",
        json={"operation": "read"},
        headers={"X-CSRF-Token": marcus_csrf},
    )
    assert fail_safe.status_code == 503
    assert fail_safe.json()["error"]["code"] == "RISK_SERVICE_UNAVAILABLE"
