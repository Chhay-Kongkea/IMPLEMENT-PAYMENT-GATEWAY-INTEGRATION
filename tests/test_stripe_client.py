"""Unit tests for Stripe gateway client and webhook signature checks."""

from decimal import Decimal

import hashlib

import hmac

import json

import time

import pytest

from app.clients.stripe_client import StripeGatewayClient, to_stripe_unit_amount

from app.core.config import Settings

from app.core.exceptions import WebhookVerificationError

def test_to_stripe_unit_amount() -> None:

    assert to_stripe_unit_amount(Decimal("12.50"), "USD") == 1250

    assert to_stripe_unit_amount(Decimal("1.00"), "USD") == 100

    assert to_stripe_unit_amount(Decimal("5000"), "JPY") == 5000

def _sign_stripe_payload(payload: bytes, secret: str) -> str:

    timestamp = int(time.time())

    signed_payload = f"{timestamp}.{payload.decode('utf-8')}".encode("utf-8")

    signature = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()

    return f"t={timestamp},v1={signature}"

def test_webhook_signature_valid() -> None:

    secret = "whsec_unit_test_secret"

    client = StripeGatewayClient(settings=Settings(stripe_webhook_secret=secret))

    body = json.dumps({"id": "evt_1", "type": "checkout.session.completed", "data": {"object": {}}}).encode()

    header = _sign_stripe_payload(body, secret)

    event = client.construct_webhook_event(payload=body, signature_header=header)

    assert event["type"] == "checkout.session.completed"

def test_webhook_signature_missing_or_invalid() -> None:

    secret = "whsec_unit_test_secret"

    client = StripeGatewayClient(settings=Settings(stripe_webhook_secret=secret))

    body = b'{"id":"evt_1","type":"checkout.session.completed"}'

    with pytest.raises(WebhookVerificationError):

        client.construct_webhook_event(payload=body, signature_header=None)

    with pytest.raises(WebhookVerificationError):

        client.construct_webhook_event(payload=body, signature_header="t=123,v1=bad")
