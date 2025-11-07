# app/config/settings.py
from __future__ import annotations
from typing import Literal
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, field_validator, model_validator

class Settings(BaseSettings):
    # -------------------- Core --------------------
    app_name: str = "UCWARE Admin API"
    env: Literal["dev", "prod"] = "dev"  # dev | prod

    # CORS (prod에서는 쉼표로 여러 도메인)
    allow_origins: str = "*"  # e.g. "https://admin.example.com,https://app.example.com"

    # -------------------- Database --------------------
    # dev:  sqlite+aiosqlite:///./dev.db
    # prod: postgresql+asyncpg://user:pass@host:5432/db
    db_url: str = "sqlite+aiosqlite:///./dev.db"

    # -------------------- Auth (JWT) --------------------
    jwt_secret: str = "change-me"
    jwt_algo: str = "HS256"
    access_minutes: int = Field(15, ge=1, le=24 * 60)
    refresh_days: int = Field(7, ge=1, le=60)
    jwt_leeway_sec: int = Field(30, ge=0, le=300)
    jwt_issuer: str | None = None
    jwt_audience: str | None = None
    cookie_domain: str | None = None  # (선택) 쿠키로 쓸 때만

    # bcrypt cost(라운드)
    bcrypt_rounds: int = Field(12, ge=8, le=15)

    # -------------------- Storage --------------------
    storage_mode: Literal["local", "s3"] = "local"
    local_storage_root: str = "./_dev_storage"

    s3_endpoint: str | None = None
    s3_access_key: str | None = None
    s3_secret_key: str | None = None
    s3_bucket: str | None = None
    s3_region: str = "ap-northeast-2"
    presign_expires_sec: int = Field(300, ge=60, le=24 * 3600)

    # -------------------- Webhook --------------------
    webhook_secret: str = "dev-webhook-secret"

    # -------------------- VectorDB / Cleanup (추가) --------------------
    # - dev에서 떠들지 않게 하려면 False
    # - 주기 실행은 cleanup_scheduler에서 이 값으로 제어
    enable_cleanup: bool = False

    # 서버형 Chroma를 쓸 때 설정 (예: "http://localhost:9000")
    chroma_server_url: str | None = None

    # 임베디드(파일 저장형) Chroma를 쓸 때 경로 (예: "./_chroma_store")
    chroma_persist_path: str | None = None

    # pydantic v2 설정: .env 읽기
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --------- Helpers ---------
    @property
    def allow_origins_list(self) -> list[str]:
        if self.env == "dev":
            return ["*"]
        return [o.strip() for o in self.allow_origins.split(",") if o.strip()]

    @property
    def is_dev(self) -> bool:
        return self.env == "dev"

    @property
    def is_prod(self) -> bool:
        return self.env == "prod"

    # --------- Validators ---------
    @field_validator("jwt_secret")
    @classmethod
    def _jwt_secret_not_default(cls, v: str) -> str:
        # dev에서는 허용하되 경고 수준, prod에서는 강제
        if not v or len(v) < 8:
            # 너무 짧은 건 아예 금지
            raise ValueError("jwt_secret must be at least 8 characters")
        return v

    @model_validator(mode="after")
    def _validate_prod_and_storage(self) -> "Settings":
        # prod 강제 정책
        if self.env == "prod":
            if self.allow_origins.strip() == "*":
                raise ValueError("In prod, allow_origins cannot be '*'. Specify explicit origins.")
            if self.db_url.startswith("sqlite"):
                raise ValueError("In prod, sqlite is not allowed. Use Postgres (postgresql+asyncpg://).")
            if len(self.jwt_secret) < 32:
                raise ValueError("In prod, jwt_secret must be at least 32 characters.")

        # S3 사용 시 필수값 체크
        if self.storage_mode == "s3":
            missing = [k for k in ("s3_endpoint", "s3_access_key", "s3_secret_key", "s3_bucket")
                       if not getattr(self, k)]
            if missing:
                raise ValueError(f"S3 mode requires {', '.join(missing)} to be set.")

        return self


settings = Settings()
