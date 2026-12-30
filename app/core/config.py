"""Application settings loaded from environment variables."""

from functools import lru_cache

from typing import Literal

from pydantic import Field, field_validator

from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):

    """Typed environment configuration for the Payment Service."""

    model_config = SettingsConfigDict(

        env_file=".env",

        env_file_encoding="utf-8",

        case_sensitive=False,

        extra="ignore",

    )

    app_name: str = "Payment Gateway Service"

    app_env: Literal["development", "staging", "production", "test"] = "development"

    debug: bool = False

    api_prefix: str = "/api"

    cors_origins: list[str] = Field(

        default_factory=lambda: [

            "http://localhost:5173",

            "http://127.0.0.1:5173",

            "http://localhost:3000",

        ]

    )

    database_url: str = Field(

        default="postgresql+asyncpg://postgres:postgres@localhost:5432/payment_db",

        description="Async SQLAlchemy database URL.",

    )

    db_echo: bool = False

    db_pool_size: int = Field(default=10, ge=1, le=100)

    db_max_overflow: int = Field(default=20, ge=0, le=100)

    bakong_base_url: str = "https://api-bakong.nbc.gov.kh"

    bakong_api_token: str = Field(default="", repr=False)

    bakong_registered_email: str = ""

    bakong_account_id: str = "merchant@aclb"

    bakong_merchant_name: str = Field(default="ISTAD Store", max_length=25)

    bakong_merchant_city: str = Field(default="Phnom Penh", max_length=15)

    bakong_merchant_id: str | None = Field(default=None, max_length=32)

    bakong_acquiring_bank: str | None = Field(default=None, max_length=32)

    bakong_store_label: str | None = Field(default=None, max_length=25)

    bakong_terminal_label: str | None = Field(default=None, max_length=25)

    bakong_phone_number: str | None = Field(default=None, max_length=25)

    bakong_timeout_seconds: float = Field(default=15.0, gt=0, le=120)

    bakong_qr_expiry_seconds: int = Field(default=300, ge=30, le=3600)

    bakong_min_check_interval_seconds: float = Field(

        default=10.0,

        ge=0,

        le=300,

        description="Minimum delay between repeated status checks for the same payment.",

    )

    bakong_daily_request_limit: int = Field(

        default=100,

        ge=1,

        le=10000,

        description="Bakong Open API daily request cap.",

    )

    stripe_secret_key: str = Field(default="", repr=False)

    stripe_publishable_key: str = ""

    stripe_webhook_secret: str = Field(default="", repr=False)

    stripe_api_version: str = "2026-03-25.dahlia"

    stripe_default_ui_mode: Literal["elements", "embedded_page", "form"] = "elements"

    frontend_base_url: str = "http://localhost:5173"

    @field_validator("bakong_base_url", "frontend_base_url")

    @classmethod

    def strip_trailing_slash(cls, value: str) -> str:

        return value.rstrip("/")

    @field_validator("cors_origins", mode="before")

    @classmethod

    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:

        if isinstance(value, str):

            raw = value.strip()

            if raw.startswith("["):

                import json

                parsed = json.loads(raw)

                return [str(item).strip() for item in parsed if str(item).strip()]

            return [origin.strip() for origin in raw.split(",") if origin.strip()]

        return value

@lru_cache(maxsize=1)

def get_settings() -> Settings:

    """Return cached application settings."""

    return Settings()
