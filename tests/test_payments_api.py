"""Integration tests for Payment Service API (Section C) and verification rules."""

from decimal import Decimal

import pytest

from httpx import AsyncClient

from app.services.payment_service import verify_bakong_transaction_match

@pytest.mark.asyncio

async def test_stripe_config_never_exposes_secret_key(api_client: AsyncClient) -> None:

    res = await api_client.get("/api/payments/stripe/config")

    assert res.status_code == 200

    body = res.json()

    assert "secret" not in str(body).lower()

    assert "sk_test_" not in str(body)

    assert body["supported_ui_modes"] == ["elements", "embedded_page", "form"]

@pytest.mark.asyncio

async def test_create_bakong_payment_and_qr_png(api_client: AsyncClient) -> None:

    create_res = await api_client.post(

        "/api/payments",

        json={

            "order_id": "ORD-1001",

            "amount": "1.25",

            "currency": "USD",

            "method": "BAKONG",

            "bill_number": "INV-1001",

            "expiry_seconds": 300,

        },

    )

    assert create_res.status_code == 201

    payment = create_res.json()

    assert payment["status"] == "PENDING"

    assert payment["method"] == "BAKONG"

    assert payment["khqr_md5"]

    assert payment["qr_image_url"] == f"/api/payments/{payment['id']}/qr"

    qr_res = await api_client.get(payment["qr_image_url"])

    assert qr_res.status_code == 200

    assert qr_res.headers["content-type"] == "image/png"

    assert qr_res.content.startswith(b"\x89PNG\r\n\x1a\n")

@pytest.mark.asyncio

@pytest.mark.parametrize("ui_mode", ["elements", "embedded_page", "form"])

async def test_create_stripe_payment_all_three_ui_modes(

    api_client: AsyncClient, ui_mode: str

) -> None:

    res = await api_client.post(

        "/api/payments",

        json={

            "order_id": f"ORD-{ui_mode}",

            "amount": "15.00",

            "currency": "USD",

            "method": "STRIPE",

            "ui_mode": ui_mode,

        },

    )

    assert res.status_code == 201

    body = res.json()

    assert body["status"] == "PENDING"

    assert body["method"] == "STRIPE"

    assert body["stripe_ui_mode"] == ui_mode

    assert body["stripe_client_secret"]

@pytest.mark.asyncio

async def test_stripe_webhook_marks_paid_and_blocks_double_pay(

    api_client: AsyncClient, fake_stripe

) -> None:

    create_res = await api_client.post(

        "/api/payments",

        json={

            "order_id": "ORD-DOUBLE-PAY",

            "amount": "10.00",

            "currency": "USD",

            "method": "STRIPE",

            "ui_mode": "elements",

        },

    )

    payment = create_res.json()

    fake_stripe.next_webhook_event = {

        "type": "checkout.session.completed",

        "data": {

            "object": {

                "id": payment["stripe_session_id"],

                "payment_intent": "pi_confirmed_123",

                "payment_status": "paid",

                "amount_total": 1000,

                "currency": "usd",

                "metadata": {"payment_id": payment["id"], "order_id": "ORD-DOUBLE-PAY"},

            }

        },

    }

    wh_res = await api_client.post(

        "/api/payments/webhooks/stripe",

        content=b"{}",

        headers={"Stripe-Signature": "sig_mock"},

    )

    assert wh_res.status_code == 200

    assert wh_res.json()["payment_status"] == "PAID"

    get_res = await api_client.get(f"/api/payments/{payment['id']}")

    assert get_res.json()["status"] == "PAID"

    assert get_res.json()["transaction_ref"] == "pi_confirmed_123"

    dup_res = await api_client.post(

        "/api/payments",

        json={

            "order_id": "ORD-DOUBLE-PAY",

            "amount": "10.00",

            "currency": "USD",

            "method": "BAKONG",

        },

    )

    assert dup_res.status_code == 409

@pytest.mark.asyncio

async def test_regenerate_bakong_qr_creates_fresh_pending_payment(

    api_client: AsyncClient,

) -> None:

    first = (

        await api_client.post(

            "/api/payments",

            json={

                "order_id": "ORD-REGEN",

                "amount": "2.50",

                "currency": "USD",

                "method": "BAKONG",

                "expiry_seconds": 60,

            },

        )

    ).json()

    second_res = await api_client.post(f"/api/payments/{first['id']}/regenerate-qr")

    assert second_res.status_code == 201

    second = second_res.json()

    assert second["id"] != first["id"]

    assert second["order_id"] == first["order_id"]

    assert second["status"] == "PENDING"

def test_verify_bakong_transaction_match_checks_all_three_fields() -> None:

    ok, _ = verify_bakong_transaction_match(

        tx_data={"toAccountId": "shop@aclb", "currency": "USD", "amount": 5.0},

        expected_account_id="shop@aclb",

        expected_currency="USD",

        expected_amount=Decimal("5.00"),

    )

    assert ok is True

    bad_acc, reason_acc = verify_bakong_transaction_match(

        tx_data={"toAccountId": "hacker@aclb", "currency": "USD", "amount": 5.0},

        expected_account_id="shop@aclb",

        expected_currency="USD",

        expected_amount=Decimal("5.00"),

    )

    assert bad_acc is False

    assert "account" in reason_acc.lower()

    bad_curr, reason_curr = verify_bakong_transaction_match(

        tx_data={"toAccountId": "shop@aclb", "currency": "KHR", "amount": 5.0},

        expected_account_id="shop@aclb",

        expected_currency="USD",

        expected_amount=Decimal("5.00"),

    )

    assert bad_curr is False

    assert "currency" in reason_curr.lower()

    bad_amt, reason_amt = verify_bakong_transaction_match(

        tx_data={"toAccountId": "shop@aclb", "currency": "USD", "amount": 1.0},

        expected_account_id="shop@aclb",

        expected_currency="USD",

        expected_amount=Decimal("5.00"),

    )

    assert bad_amt is False

    assert "amount" in reason_amt.lower()
