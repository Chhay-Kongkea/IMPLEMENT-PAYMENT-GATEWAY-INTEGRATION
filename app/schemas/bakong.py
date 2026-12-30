"""Pydantic schemas for Bakong KHQR generation and all 10 Open API endpoints."""

from datetime import datetime

from decimal import Decimal

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

CurrencyCode = Literal["USD", "KHR"]

class KHQRGenerateRequest(BaseModel):

    amount: Decimal = Field(gt=0, description="Payment amount (positive).")

    currency: CurrencyCode = "USD"

    bill_number: str = Field(min_length=1, max_length=25)

    bakong_account_id: str | None = Field(default=None, max_length=32)

    merchant_name: str | None = Field(default=None, max_length=25)

    merchant_city: str | None = Field(default=None, max_length=15)

    expiry_seconds: int = Field(default=300, ge=30, le=3600)

    purpose_of_transaction: str | None = Field(default=None, max_length=25)

class KHQRGenerateResponse(BaseModel):

    qr_string: str

    md5: str

    crc: str

    account_id: str

    amount: Decimal

    currency: CurrencyCode

    bill_number: str | None = None

    created_at: datetime

    expires_at: datetime

    crc_valid: bool

class BakongRenewTokenRequest(BaseModel):

    email: str | None = Field(default=None, min_length=3, max_length=255)

class BakongDeeplinkRequest(BaseModel):

    qr: str = Field(min_length=10)

    app_name: str = Field(default="Payment Service", max_length=50)

    app_icon_url: str | None = None

    app_deeplink_callback: str | None = None

class BakongMD5Request(BaseModel):

    md5: str = Field(min_length=32, max_length=32)

    @field_validator("md5")

    @classmethod

    def validate_hex_md5(cls, value: str) -> str:

        cleaned = value.strip().lower()

        if any(ch not in "0123456789abcdef" for ch in cleaned):

            raise ValueError("MD5 must be a 32-character hexadecimal string.")

        return cleaned

class BakongHashRequest(BaseModel):

    hash: str = Field(min_length=1, max_length=128)

class BakongShortHashRequest(BaseModel):

    hash: str = Field(min_length=4, max_length=32)

    amount: float = Field(gt=0)

    currency: CurrencyCode = "USD"

class BakongAccountRequest(BaseModel):

    account_id: str = Field(min_length=3, max_length=64)

class BakongInstructionRefRequest(BaseModel):

    instruction_ref: str = Field(min_length=1, max_length=128)

class BakongExternalRefRequest(BaseModel):

    external_ref: str = Field(min_length=1, max_length=128)

class BakongMD5ListRequest(BaseModel):

    md5_list: list[str] = Field(min_length=1, max_length=50)

    @field_validator("md5_list")

    @classmethod

    def normalize_md5s(cls, items: list[str]) -> list[str]:

        normalized: list[str] = []

        for item in items:

            cleaned = item.strip().lower()

            if len(cleaned) != 32 or any(ch not in "0123456789abcdef" for ch in cleaned):

                raise ValueError(f"Invalid MD5 hash in list: '{item}'.")

            normalized.append(cleaned)

        return normalized

class BakongHashListRequest(BaseModel):

    hash_list: list[str] = Field(min_length=1, max_length=50)

class BakongAPIResponse(BaseModel):

    endpoint: str

    data: dict[str, Any]

class BakongQuotaResponse(BaseModel):

    date_utc: str

    used: int

    limit: int

    remaining: int
