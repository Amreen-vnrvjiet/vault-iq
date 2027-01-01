"""Typed environment configuration for the VaultIQ Main Backend.

Secrets, database credentials, and the prototype KEK must be supplied via
environment variables or an uncommitted local `.env` file.
"""

from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: Literal["development", "test", "production"] = "development"
    app_name: str = "vaultiq-main-api"

    database_url: str = "postgresql+psycopg://vaultiq:vaultiq@localhost:5432/vaultiq"

    # Explicit comma-separated origins; wildcard "*" is forbidden with credentials.
    allowed_origins: str = "http://localhost:3000"

    # Agreed V1 auth settings: HttpOnly session cookie + double-submit CSRF cookie.
    session_cookie_name: str = "vaultiq_session"
    csrf_cookie_name: str = "vaultiq_csrf"
    session_ttl_minutes: int = 480
    approval_grant_ttl_minutes: int = 30
    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "strict"] = "lax"

    # Upload / encrypted storage configuration (used by Phase 3).
    max_upload_bytes: int = 25 * 1024 * 1024
    encrypted_storage_dir: str = "./storage_encrypted"

    # Prototype envelope-encryption KEK metadata (kept outside DB and file store).
    kek_key_id: str = "kek-dev-v1"
    kek_base64: str = ""

    # Separate Risk Intelligence Service owned by Member 2 (Phase 4).
    risk_service_url: str = "http://localhost:8001"
    risk_service_timeout_seconds: float = 3.0
    risk_service_enabled: bool = False
    risk_service_token: str = Field(
        default="",
        validation_alias=AliasChoices("VAULTIQ_RISK_SERVICE_TOKEN", "RISK_SERVICE_TOKEN"),
    )

    @field_validator("allowed_origins")
    @classmethod
    def forbid_wildcard_origin(cls, value: str) -> str:
        origins = [item.strip() for item in value.split(",") if item.strip()]
        if "*" in origins:
            raise ValueError("ALLOWED_ORIGINS cannot contain '*' when cookie credentials are enabled.")
        return ",".join(origins)

    @property
    def cors_origins(self) -> list[str]:
        return [item.strip() for item in self.allowed_origins.split(",") if item.strip()]

    @property
    def is_cookie_secure(self) -> bool:
        if self.app_env == "production":
            return True
        return self.cookie_secure


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
