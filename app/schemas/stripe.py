"""Pydantic schemas for Stripe client configuration and webhook handling."""

from pydantic import BaseModel

from app.models.payment import StripeUIMode

class StripeConfigResponse(BaseModel):

    """Public configuration safe to expose to the browser (never includes secret key)."""

    publishable_key: str

    api_version: str

    default_ui_mode: StripeUIMode

    supported_ui_modes: list[StripeUIMode] = [

        StripeUIMode.ELEMENTS,

        StripeUIMode.EMBEDDED_PAGE,

        StripeUIMode.FORM,

    ]

class StripeWebhookResponse(BaseModel):

    received: bool = True

    event_type: str

    payment_id: str | None = None

    payment_status: str | None = None
