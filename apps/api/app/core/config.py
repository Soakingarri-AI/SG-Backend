"""Centralized, typed application settings.

Loaded once at import and injected everywhere via ``get_settings()``. In AWS,
values arrive from ECS task definition secrets / SSM Parameter Store rather
than a committed ``.env`` file.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # --- Core ---
    ENVIRONMENT: Literal["development", "staging", "production"] = "development"
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    PROJECT_NAME: str = "SoakinGarri AI"
    ROOT_DOMAIN: str = "soakingarri.com"
    API_V1_PREFIX: str = "/api/v1"

    # --- Database ---
    DATABASE_URL: str = (
        "postgresql+asyncpg://soakingarri:soakingarri_dev@localhost:5432/soakingarri"
    )

    # --- Redis ---
    REDIS_URL: str = "redis://localhost:6379/0"

    # --- Auth ---
    JWT_SECRET_KEY: str = "change-me"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 14
    PASSWORD_RESET_EXPIRE_MINUTES: int = 30
    EMAIL_VERIFICATION_EXPIRE_HOURS: int = 24
    # When true, an account must confirm its email before it can log in.
    # Accounts that predate email verification were backfilled as verified.
    REQUIRE_EMAIL_VERIFICATION: bool = True
    COOKIE_DOMAIN: str = ".soakingarri.com"

    # --- Email (Resend) ---
    # Accepts either RESEND_API_KEY or the shorter RESEND_API already used in
    # the deployed .env files. Unset disables sending: emails are logged
    # instead of dispatched, so local dev needs no credentials.
    RESEND_API_KEY: str | None = Field(
        default=None, validation_alias=AliasChoices("RESEND_API_KEY", "RESEND_API")
    )
    EMAIL_FROM: str = "noreply@soakingarri.com"
    EMAIL_FROM_NAME: str = "SoakinGarri AI"
    EMAIL_REPLY_TO: str | None = None
    EMAIL_LOGO_URL: str = "https://www.soakingarri.com/sologo.png"
    EMAIL_TIMEOUT_SECONDS: int = 15
    # Base URL of the user-facing app; verification and reset links are built
    # from it, so it must match wherever the frontend is actually served.
    FRONTEND_URL: str = "https://soakingarri-frontend.vercel.app" 

    GOOGLE_CLIENT_ID: str = ""

    # --- CORS ---
    # ``NoDecode`` stops pydantic-settings from JSON-decoding the env value so the
    # validator below can accept a plain comma-separated string (e.g. from .env).
    CORS_ORIGINS: Annotated[list[str], NoDecode] = Field(default_factory=list)

    # --- Rate limiting ---
    RATE_LIMIT_PER_MINUTE: int = 60
    RATE_LIMIT_BURST: int = 20

    # --- AI ---
    AI_PROVIDER: Literal["bedrock", "anthropic", "openai"] = "bedrock"
    # Model id must match the provider. Bedrock: a model or inference-profile
    # id, e.g. "deepseek.v3.2", "us.deepseek.r1-v1:0" (reasoning; slower, and
    # needs a larger max_tokens) or "us.anthropic.claude-sonnet-4-5-20250929-v1:0".
    # OpenAI: e.g. "gpt-4o-mini". DeepSeek models are text-only.
    AI_MODEL: str = "deepseek.v3.2"
    # Embeddings are pinned independently of the chat provider: the RAG index
    # is only searchable with the model that built it.
    EMBEDDING_PROVIDER: Literal["bedrock", "openai"] = "bedrock"
    AI_EMBEDDING_MODEL: str = "amazon.titan-embed-text-v2:0"
    OPENAI_EMBEDDING_MODEL: str = "text-embedding-3-small"
    AI_MAX_RETRIES: int = 4
    AI_TIMEOUT_SECONDS: int = 60
    ANTHROPIC_API_KEY: str | None = None
    OPENAI_API_KEY: str | None = None
    EMBEDDING_DIM: int = 1024  # Titan v2 default; keep in sync with models

    # --- Ask SoakinGarri / RAG ---
    # The vector index is still being built from the PDF corpus. Until it is
    # loaded, retrieval is stubbed: RAG_ENABLED=false short-circuits to no
    # sources while keeping the pgvector code path one env flip away.
    RAG_ENABLED: bool = False
    # Where RAG_ENABLED searches: "bedrock_kb" is the Bedrock Knowledge Base
    # over the S3 PDF corpus (infra/bedrock_kb/setup_kb.py builds it);
    # "pgvector" is the history_chunks table filled by scripts.ingest_history.
    RAG_BACKEND: Literal["pgvector", "bedrock_kb"] = "pgvector"
    BEDROCK_KB_ID: str | None = None
    # Knowledge Base hits scoring below this are dropped, so an off-topic
    # question gets no citations rather than the least-bad papers. Measured on
    # the full corpus: history questions 0.81-0.94, off-topic ones <= 0.68.
    RAG_MIN_SCORE: float = 0.70
    # In development only: return a canned mock chunk so the full context
    # pipeline (templating, citations, UI panels) can be exercised end to end.
    RAG_DEV_MOCK: bool = False
    RAG_TOP_K: int = 3
    ASK_HISTORY_MESSAGES: int = 12  # last N messages replayed as conversation memory
    ASK_MAX_PROMPT_TOKENS: int = 1200  # ~4 chars/token heuristic over the 4000-char cap

    # --- Chat file uploads ---
    # S3 is the eventual home, but the production box has no AWS credentials,
    # so the default backend writes to a mounted volume. Flipping this to "s3"
    # is the only change needed once credentials exist.
    STORAGE_BACKEND: Literal["local", "s3"] = "local"
    UPLOAD_DIR: str = "/var/lib/soakingarri/uploads"
    UPLOAD_MAX_BYTES: int = 10 * 1024 * 1024  # 10 MB per file
    UPLOAD_MAX_PER_MESSAGE: int = 5
    # Extracted document text is injected into the prompt, so it is capped to
    # keep one large PDF from crowding out the conversation or the context.
    UPLOAD_EXTRACT_MAX_CHARS: int = 20_000
    UPLOAD_USER_QUOTA_BYTES: int = 200 * 1024 * 1024  # 200 MB per account

    # --- AWS ---
    AWS_REGION: str = "us-east-1"
    BEDROCK_REGION: str = "us-east-1"
    S3_BUCKET: str = "soakingarri-assets"
    S3_PUBLIC_BASE_URL: str = "https://cdn.soakingarri.com"

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _split_origins(cls, v: str | list[str]) -> list[str]:
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    @model_validator(mode="after")
    def _forbid_default_secret_outside_dev(self) -> Settings:
        """Refuse to boot staging/production with the placeholder JWT secret —
        a known signing key lets anyone forge tokens for any user."""
        if self.ENVIRONMENT != "development" and self.JWT_SECRET_KEY == "change-me":
            raise ValueError(
                "JWT_SECRET_KEY must be set to a strong random value when "
                f"ENVIRONMENT={self.ENVIRONMENT!r}"
            )
        return self

    @model_validator(mode="after")
    def _require_kb_id(self) -> Settings:
        """A missing KB id would silently answer every question unsourced."""
        if self.RAG_ENABLED and self.RAG_BACKEND == "bedrock_kb" and not self.BEDROCK_KB_ID:
            raise ValueError("RAG_BACKEND=bedrock_kb needs BEDROCK_KB_ID")
        return self

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT == "production"

    @property
    def email_enabled(self) -> bool:
        """False when no Resend credential is configured (emails are logged)."""
        return bool(self.RESEND_API_KEY)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
