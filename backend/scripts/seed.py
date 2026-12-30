"""Idempotent seed script for V1 roles, departments, and optional local dev accounts.

Passwords are never hardcoded in source control — pass VAULTIQ_SEED_ADMIN_PASSWORD
and VAULTIQ_SEED_EMPLOYEE_PASSWORD via environment variables when creating accounts.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select

from app.core.security import hash_password
from app.db.base import Base
from app.db.models import Department, Role, User, UserRole, UserStatus
from app.db.session import get_engine, get_session_factory


def seed() -> None:
    engine = get_engine()
    Base.metadata.create_all(bind=engine)
    SessionLocal = get_session_factory()

    with SessionLocal() as db:
        role_map: dict[UserRole, Role] = {}
        for role_enum, role_id in ((UserRole.EMPLOYEE, "role_emp"), (UserRole.ADMIN, "role_admin")):
            existing = db.scalar(select(Role).where(Role.name == role_enum))
            if existing is None:
                existing = Role(id=role_id, name=role_enum)
                db.add(existing)
                db.flush()
            role_map[role_enum] = existing

        dept_defaults = [
            ("dept_eng", "Engineering"),
            ("dept_fin", "Finance"),
            ("dept_sec", "Security Operations"),
            ("dept_hr", "Human Resources"),
        ]
        dept_map: dict[str, Department] = {}
        for dept_id, dept_name in dept_defaults:
            existing = db.scalar(select(Department).where(Department.name == dept_name))
            if existing is None:
                existing = Department(id=dept_id, name=dept_name)
                db.add(existing)
                db.flush()
            dept_map[dept_id] = existing

        admin_password = os.getenv("VAULTIQ_SEED_ADMIN_PASSWORD")
        if admin_password:
            admin_email = os.getenv("VAULTIQ_SEED_ADMIN_EMAIL", "admin@vaultiq.demo").lower()
            if db.scalar(select(User).where(User.email == admin_email)) is None:
                db.add(
                    User(
                        employee_code="emp_admin",
                        name="VaultIQ Administrator",
                        email=admin_email,
                        password_hash=hash_password(admin_password),
                        role_id=role_map[UserRole.ADMIN].id,
                        department_id=dept_map["dept_sec"].id,
                        status=UserStatus.ACTIVE,
                    )
                )

        emp_password = os.getenv("VAULTIQ_SEED_EMPLOYEE_PASSWORD")
        if emp_password:
            emp_email = os.getenv("VAULTIQ_SEED_EMPLOYEE_EMAIL", "employee@vaultiq.demo").lower()
            if db.scalar(select(User).where(User.email == emp_email)) is None:
                db.add(
                    User(
                        employee_code="emp_001",
                        name="Sample Employee",
                        email=emp_email,
                        password_hash=hash_password(emp_password),
                        role_id=role_map[UserRole.EMPLOYEE].id,
                        department_id=dept_map["dept_eng"].id,
                        status=UserStatus.ACTIVE,
                    )
                )

        db.commit()
        print("VaultIQ seed completed cleanly.")


if __name__ == "__main__":
    seed()
