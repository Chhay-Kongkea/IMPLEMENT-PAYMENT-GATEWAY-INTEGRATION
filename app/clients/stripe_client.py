"""Stripe client supporting embedded_page, form, and elements UI modes.

Targets Stripe API version ``2026-03-25.dahlia`` (configurable via settings).
Secret keys stay strictly on the server and are never returned to callers.
"""

from __future__ import annotations

import logging

from dataclasses import dataclass

from decimal import Decimal, ROUND_HALF_UP

from typing import Any

import stripe

from app.core.config import Settings, get_settings

from app.core.exceptions import ExternalGatewayError, WebhookVerificationError

from app.models.payment import StripeUIMode

logger = logging.getLogger(__name__)

@dataclass(frozen=True, slots=True)

class StripeSessionResult:

    """Normalized result returned after creating a Stripe Checkout Session."""

    session_id: str

    client_secret: str

    ui_mode: str

    payment_intent_id: str | None

    status: str | None

    url: str | None = None

def to_stripe_unit_amount(amount: Decimal, currency: str) -> int:

    """Convert a decimal amount into Stripe's smallest currency unit (cents/riels)."""

    currency_upper = currency.upper()

    if currency_upper in {"JPY", "KRW", "VND", "CLP", "BIF", "DJF", "GNF", "MGA", "PYG", "RWF", "UGX", "XAF", "XOF", "XPF"}:

        return int(amount.quantize(Decimal("1"), rounding=ROUND_HALF_UP))

    cents = (amount * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP)

    return int(cents)

class StripeGatewayClient:

    """Encapsulates all Stripe API operations using stripe.StripeClient."""

    def __init__(self, settings: Settings | None = None) -> None:

        self.settings = settings or get_settings()

        self._secret_key = self.settings.stripe_secret_key

        self._webhook_secret = self.settings.stripe_webhook_secret

        self._api_version = self.settings.stripe_api_version

        self._client: stripe.StripeClient | None = None

    def _get_client(self) -> stripe.StripeClient:

        if not self._secret_key:

            raise ExternalGatewayError(

                "STRIPE_SECRET_KEY is not configured.",

                status_code=503,

                error_code="stripe_not_configured",

            )

        if self._client is None:

            self._client = stripe.StripeClient(

                api_key=self._secret_key,

                stripe_version=self._api_version,

            )

        return self._client

    def create_checkout_session(

        self,

        *,

        payment_id: str,

        order_id: str,

        amount: Decimal,

        currency: str,

        ui_mode: StripeUIMode,

        description: str | None = None,

        return_url: str | None = None,

        customer_email: str | None = None,

    ) -> StripeSessionResult:

        """Create a Stripe Checkout Session for embedded_page, form, or elements mode."""

        client = self._get_client()

        unit_amount = to_stripe_unit_amount(amount, currency)

        currency_lower = currency.lower()

        target_return_url = return_url or (

            f"{self.settings.frontend_base_url}/payments/return"

            f"?payment_id={payment_id}&session_id={ CHECKOUT_SESSION_ID} "

        )

        params: dict[str, Any] = {

            "mode": "payment",

            "ui_mode": ui_mode.value,

            "return_url": target_return_url,

            "line_items": [

                {

                    "price_data": {

                        "currency": currency_lower,

                        "unit_amount": unit_amount,

                        "product_data": {

                            "name": description or f"Order {order_id}",

                        },

                    },

                    "quantity": 1,

                }

            ],

            "metadata": {

                "payment_id": payment_id,

                "order_id": order_id,

                "ui_mode": ui_mode.value,

            },

            "payment_intent_data": {

                "metadata": {

                    "payment_id": payment_id,

                    "order_id": order_id,

                }

            },

        }

        if customer_email:

            params["customer_email"] = customer_email

        try:

            session = client.v1.checkout.sessions.create(params=params)

        except stripe.StripeError as exc:

            logger.error("Stripe session creation failed (%s): %s", ui_mode.value, exc)

            raise ExternalGatewayError(

                f"Stripe error: {getattr(exc, 'user_message', None) or str(exc)}",

                status_code=502,

                error_code="stripe_api_error",

            ) from exc

        client_secret = getattr(session, "client_secret", None)

        if not client_secret:

            raise ExternalGatewayError(

                "Stripe did not return a client_secret for this Checkout Session.",

                status_code=502,

                error_code="stripe_missing_client_secret",

            )

        payment_intent = getattr(session, "payment_intent", None)

        payment_intent_id = (

            payment_intent

            if isinstance(payment_intent, str)

            else getattr(payment_intent, "id", None)

        )

        return StripeSessionResult(

            session_id=session.id,

            client_secret=client_secret,

            ui_mode=ui_mode.value,

            payment_intent_id=payment_intent_id,

            status=getattr(session, "status", None),

            url=getattr(session, "url", None),

        )

    def retrieve_checkout_session(self, session_id: str) -> Any:

        client = self._get_client()

        try:

            return client.v1.checkout.sessions.retrieve(session_id)

        except stripe.StripeError as exc:

            logger.error("Stripe retrieve session failed for %s: %s", session_id, exc)

            raise ExternalGatewayError(

                f"Could not retrieve Stripe session: {str(exc)}",

                status_code=502,

                error_code="stripe_api_error",

            ) from exc

    def construct_webhook_event(

        self,

        *,

        payload: bytes,

        signature_header: str | None,

    ) -> dict[str, Any]:

        """Verify Stripe webhook signature and return the parsed event dictionary."""

        if not self._webhook_secret:

            raise ExternalGatewayError(

                "STRIPE_WEBHOOK_SECRET is not configured.",

                status_code=503,

                error_code="stripe_webhook_not_configured",

            )

        if not signature_header:

            raise WebhookVerificationError("Missing Stripe-Signature header.")

        try:

            event = stripe.Webhook.construct_event(

                payload=payload,

                sig_header=signature_header,

                secret=self._webhook_secret,

            )

        except ValueError as exc:

            raise WebhookVerificationError("Invalid Stripe webhook payload.") from exc

        except stripe.SignatureVerificationError as exc:

            raise WebhookVerificationError("Invalid Stripe webhook signature.") from exc

        if hasattr(event, "to_dict"):

            return event.to_dict()

        return json_safe_dict(event)

def json_safe_dict(obj: Any) -> dict[str, Any]:

    if isinstance(obj, dict):

        return obj

    return dict(obj)

def get_stripe_client() -> StripeGatewayClient:

    """FastAPI dependency returning a configured StripeGatewayClient."""

    return StripeGatewayClient(settings=get_settings())
