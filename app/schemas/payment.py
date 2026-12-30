"""Pydantic schemas for the Payment Service API (Section C)."""

from datetime import datetime

from decimal import Decimal

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.payment import PaymentMethod, PaymentStatus, StripeUIMode

class CreatePaymentRequest(BaseModel):

    """Payload for POST /api/payments."""

    order_id: str = Field(min_length=1, max_length=64, examples=["ORD-2026-0001"])

    amount: Decimal = Field(gt=0, examples=[Decimal("12.50")])

    currency: Literal["USD", "KHR"] = "USD"

    method: PaymentMethod

    description: str | None = Field(default=None, max_length=255)

    customer_email: str | None = Field(default=None, max_length=255)

    ui_mode: StripeUIMode = StripeUIMode.ELEMENTS

    return_url: str | None = Field(default=None, max_length=500)

    bill_number: str | None = Field(default=None, max_length=25)

    expiry_seconds: int | None = Field(default=None, ge=30, le=3600)

    generate_deeplink: bool = False

    @model_validator(mode="after")

    def validate_currency_amount(self) -> "CreatePaymentRequest":

        if self.currency == "KHR" and self.amount != self.amount.to_integral_value():

            raise ValueError("KHR amount must be a whole integer.")

        if self.currency == "USD" and self.amount.as_tuple().exponent < -2:

            raise ValueError("USD amount supports at most 2 decimal places.")

        return self

class PaymentResponse(BaseModel):

    """Unified payment response returned by create/get/check endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: str

    order_id: str

    amount: Decimal

    currency: str

    method: PaymentMethod

    status: PaymentStatus

    transaction_ref: str | None = None

    description: str | None = None

    bakong_account_id: str | None = None

    khqr_string: str | None = None

    khqr_md5: str | None = None

    bakong_hash: str | None = None

    bill_number: str | None = None

    deeplink: str | None = None

    qr_image_url: str | None = None

    stripe_session_id: str | None = None

    stripe_payment_intent_id: str | None = None

    stripe_client_secret: str | None = None

    stripe_ui_mode: str | None = None

    failure_reason: str | None = None

    expires_at: datetime | None = None

    paid_at: datetime | None = None

    created_at: datetime

    updated_at: datetime

class BatchCheckRequest(BaseModel):

    """Batch check pending Bakong payments using /v1/check_transaction_by_md5_list."""

    payment_ids: list[str] | None = Field(

        default=None,

        max_length=50,

        description="Optional payment IDs. When omitted, checks up to 50 pending Bakong payments.",

    )

class BatchCheckItemResult(BaseModel):

    payment_id: str

    order_id: str

    md5: str

    status: PaymentStatus

    verified: bool

    message: str

class BatchCheckResponse(BaseModel):

    checked_count: int

    paid_count: int

    expired_count: int

    results: list[BatchCheckItemResult]
