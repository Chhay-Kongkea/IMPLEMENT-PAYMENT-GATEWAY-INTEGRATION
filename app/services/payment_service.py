"""Core Payment Service business logic for Bakong KHQR and Stripe."""

from __future__ import annotations

import logging

from datetime import datetime, timezone

from decimal import Decimal, InvalidOperation

from typing import Any

from sqlalchemy import select

from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.bakong_client import BakongClient, MAX_BATCH_SIZE

from app.clients.khqr import generate_dynamic_khqr

from app.clients.stripe_client import StripeGatewayClient, to_stripe_unit_amount

from app.core.config import Settings, get_settings

from app.core.exceptions import (

    ConflictError,

    ExternalGatewayError,

    NotFoundError,

    PaymentServiceError,

)

from app.models.payment import Payment, PaymentMethod, PaymentStatus

from app.schemas.payment import (

    BatchCheckItemResult,

    BatchCheckResponse,

    CreatePaymentRequest,

    PaymentResponse,

)

from app.utils.qr_image import render_khqr_png

logger = logging.getLogger(__name__)

def _utcnow() -> datetime:

    return datetime.now(timezone.utc)

def _ensure_utc(dt: datetime | None) -> datetime | None:

    if dt is None:

        return None

    if dt.tzinfo is None:

        return dt.replace(tzinfo=timezone.utc)

    return dt.astimezone(timezone.utc)

def to_payment_response(payment: Payment, *, api_prefix: str = "/api") -> PaymentResponse:

    qr_image_url = (

        f"{api_prefix}/payments/{payment.id}/qr"

        if payment.method == PaymentMethod.BAKONG and payment.khqr_string

        else None

    )

    return PaymentResponse(

        id=payment.id,

        order_id=payment.order_id,

        amount=payment.amount,

        currency=payment.currency,

        method=payment.method,

        status=payment.status,

        transaction_ref=payment.transaction_ref,

        description=payment.description,

        bakong_account_id=payment.bakong_account_id,

        khqr_string=payment.khqr_string,

        khqr_md5=payment.khqr_md5,

        bakong_hash=payment.bakong_hash,

        bill_number=payment.bill_number,

        deeplink=payment.deeplink,

        qr_image_url=qr_image_url,

        stripe_session_id=payment.stripe_session_id,

        stripe_payment_intent_id=payment.stripe_payment_intent_id,

        stripe_client_secret=payment.stripe_client_secret,

        stripe_ui_mode=payment.stripe_ui_mode,

        failure_reason=payment.failure_reason,

        expires_at=_ensure_utc(payment.expires_at),

        paid_at=_ensure_utc(payment.paid_at),

        created_at=_ensure_utc(payment.created_at) or _utcnow(),

        updated_at=_ensure_utc(payment.updated_at) or _utcnow(),

    )

def verify_bakong_transaction_match(

    *,

    tx_data: dict[str, Any],

    expected_account_id: str,

    expected_currency: str,

    expected_amount: Decimal,

) -> tuple[bool, str]:

    """Compare receiver account, currency, and amount from Bakong API response.

    A payment MUST only be marked PAID when all three match exactly.
    """

    actual_account = str(tx_data.get("toAccountId") or "").strip().lower()

    expected_acc_norm = expected_account_id.strip().lower()

    if actual_account != expected_acc_norm:

        return (

            False,

            f"Receiver account mismatch (expected '{expected_acc_norm}', got '{actual_account}').",

        )

    actual_currency = str(tx_data.get("currency") or "").strip().upper()

    expected_curr_norm = expected_currency.strip().upper()

    if actual_currency != expected_curr_norm:

        return (

            False,

            f"Currency mismatch (expected '{expected_curr_norm}', got '{actual_currency}').",

        )

    raw_amount = tx_data.get("amount")

    try:

        actual_amount = Decimal(str(raw_amount))

    except (InvalidOperation, ValueError, TypeError):

        return False, f"Invalid transaction amount returned by Bakong: '{raw_amount}'."

    if actual_amount != Decimal(str(expected_amount)):

        return (

            False,

            f"Amount mismatch (expected '{expected_amount}', got '{actual_amount}').",

        )

    return True, "Matched receiver account, currency, and amount."

class PaymentService:

    """Orchestrates Bakong KHQR and Stripe payments with PostgreSQL persistence."""

    def __init__(

        self,

        db: AsyncSession,

        bakong_client: BakongClient,

        stripe_client: StripeGatewayClient,

        settings: Settings | None = None,

    ) -> None:

        self.db = db

        self.bakong_client = bakong_client

        self.stripe_client = stripe_client

        self.settings = settings or get_settings()

    async def _ensure_order_not_already_paid(self, order_id: str) -> None:

        stmt = select(Payment).where(

            Payment.order_id == order_id,

            Payment.status == PaymentStatus.PAID,

        )

        result = await self.db.execute(stmt)

        existing_paid = result.scalars().first()

        if existing_paid is not None:

            raise ConflictError(

                f"Order '{order_id}' has already been paid (payment {existing_paid.id})."

            )

    def _mark_expired_if_past(self, payment: Payment) -> bool:

        expires_at = _ensure_utc(payment.expires_at)

        if (

            payment.status == PaymentStatus.PENDING

            and expires_at is not None

            and _utcnow() >= expires_at

        ):

            payment.status = PaymentStatus.EXPIRED

            payment.updated_at = _utcnow()

            return True

        return False

    async def create_payment(self, payload: CreatePaymentRequest) -> Payment:

        await self._ensure_order_not_already_paid(payload.order_id)

        if payload.method == PaymentMethod.BAKONG:

            return await self._create_bakong_payment(payload)

        return await self._create_stripe_payment(payload)

    async def _create_bakong_payment(self, payload: CreatePaymentRequest) -> Payment:

        expiry_seconds = payload.expiry_seconds or self.settings.bakong_qr_expiry_seconds

        bill_number = payload.bill_number or payload.order_id[:25]

        khqr = generate_dynamic_khqr(

            bakong_account_id=self.settings.bakong_account_id,

            merchant_name=self.settings.bakong_merchant_name,

            merchant_city=self.settings.bakong_merchant_city,

            amount=payload.amount,

            currency=payload.currency,

            bill_number=bill_number,

            expiry_seconds=expiry_seconds,

            merchant_id=self.settings.bakong_merchant_id,

            acquiring_bank=self.settings.bakong_acquiring_bank,

            store_label=self.settings.bakong_store_label,

            terminal_label=self.settings.bakong_terminal_label,

            phone_number=self.settings.bakong_phone_number,

            purpose_of_transaction=(payload.description or f"Order {payload.order_id}")[:25],

        )

        deeplink: str | None = None

        if payload.generate_deeplink:

            try:

                dl_res = await self.bakong_client.generate_deeplink_by_qr(

                    qr=khqr.qr_string,

                    app_name=self.settings.app_name,

                )

                data = dl_res.get("data")

                if isinstance(data, dict):

                    deeplink = data.get("shortLink")

            except PaymentServiceError as exc:

                logger.warning("Deeplink generation skipped for %s: %s", payload.order_id, exc.message)

        payment = Payment(

            order_id=payload.order_id,

            amount=khqr.amount,

            currency=khqr.currency,

            method=PaymentMethod.BAKONG,

            status=PaymentStatus.PENDING,

            transaction_ref=khqr.md5,

            description=payload.description or f"Order {payload.order_id}",

            bakong_account_id=khqr.account_id,

            khqr_string=khqr.qr_string,

            khqr_md5=khqr.md5,

            bill_number=khqr.bill_number,

            deeplink=deeplink,

            expires_at=khqr.expires_at,

        )

        self.db.add(payment)

        await self.db.commit()

        await self.db.refresh(payment)

        return payment

    async def _create_stripe_payment(self, payload: CreatePaymentRequest) -> Payment:

        payment = Payment(

            order_id=payload.order_id,

            amount=payload.amount,

            currency=payload.currency,

            method=PaymentMethod.STRIPE,

            status=PaymentStatus.PENDING,

            description=payload.description or f"Order {payload.order_id}",

            stripe_ui_mode=payload.ui_mode.value,

        )

        self.db.add(payment)

        await self.db.flush()

        session_result = self.stripe_client.create_checkout_session(

            payment_id=payment.id,

            order_id=payment.order_id,

            amount=payment.amount,

            currency=payment.currency,

            ui_mode=payload.ui_mode,

            description=payment.description,

            return_url=payload.return_url,

            customer_email=payload.customer_email,

        )

        payment.stripe_session_id = session_result.session_id

        payment.stripe_payment_intent_id = session_result.payment_intent_id

        payment.stripe_client_secret = session_result.client_secret

        payment.stripe_ui_mode = session_result.ui_mode

        payment.transaction_ref = session_result.payment_intent_id or session_result.session_id

        await self.db.commit()

        await self.db.refresh(payment)

        return payment

    async def get_payment(self, payment_id: str) -> Payment:

        payment = await self.db.get(Payment, payment_id)

        if payment is None:

            raise NotFoundError(f"Payment '{payment_id}' not found.")

        if self._mark_expired_if_past(payment):

            await self.db.commit()

            await self.db.refresh(payment)

        return payment

    async def get_payment_qr_png(self, payment_id: str) -> bytes:

        payment = await self.get_payment(payment_id)

        if payment.method != PaymentMethod.BAKONG or not payment.khqr_string:

            raise PaymentServiceError(

                "QR image is only available for Bakong KHQR payments.",

                status_code=400,

                error_code="qr_not_available",

            )

        return render_khqr_png(payment.khqr_string)

    async def regenerate_bakong_qr(

        self,

        payment_id: str,

        *,

        expiry_seconds: int | None = None,

    ) -> Payment:

        payment = await self.get_payment(payment_id)

        if payment.method != PaymentMethod.BAKONG:

            raise PaymentServiceError(

                "QR regeneration is only supported for Bakong payments.",

                status_code=400,

                error_code="invalid_payment_method",

            )

        if payment.status == PaymentStatus.PAID:

            raise ConflictError("Cannot regenerate QR for an already PAID payment.")

        await self._ensure_order_not_already_paid(payment.order_id)

        duration = expiry_seconds or self.settings.bakong_qr_expiry_seconds

        khqr = generate_dynamic_khqr(

            bakong_account_id=self.settings.bakong_account_id,

            merchant_name=self.settings.bakong_merchant_name,

            merchant_city=self.settings.bakong_merchant_city,

            amount=payment.amount,

            currency=payment.currency,

            bill_number=payment.bill_number or payment.order_id[:25],

            expiry_seconds=duration,

            merchant_id=self.settings.bakong_merchant_id,

            acquiring_bank=self.settings.bakong_acquiring_bank,

            store_label=self.settings.bakong_store_label,

            terminal_label=self.settings.bakong_terminal_label,

            phone_number=self.settings.bakong_phone_number,

            purpose_of_transaction=(payment.description or f"Order {payment.order_id}")[:25],

        )

        new_payment = Payment(

            order_id=payment.order_id,

            amount=khqr.amount,

            currency=khqr.currency,

            method=PaymentMethod.BAKONG,

            status=PaymentStatus.PENDING,

            transaction_ref=khqr.md5,

            description=payment.description,

            bakong_account_id=khqr.account_id,

            khqr_string=khqr.qr_string,

            khqr_md5=khqr.md5,

            bill_number=khqr.bill_number,

            expires_at=khqr.expires_at,

        )

        self.db.add(new_payment)

        await self.db.commit()

        await self.db.refresh(new_payment)

        return new_payment

    async def check_bakong_payment(self, payment_id: str, *, force: bool = False) -> Payment:

        payment = await self.get_payment(payment_id)

        if payment.method != PaymentMethod.BAKONG:

            raise PaymentServiceError(

                "Manual Bakong status check only applies to BAKONG payments.",

                status_code=400,

                error_code="invalid_payment_method",

            )

        if payment.status == PaymentStatus.PAID:

            return payment

        if not payment.khqr_md5:

            raise PaymentServiceError(

                "Payment is missing KHQR MD5 reference.",

                status_code=400,

                error_code="missing_md5",

            )

        now = _utcnow()

        last_checked = _ensure_utc(payment.last_checked_at)

        min_interval = self.settings.bakong_min_check_interval_seconds

        if not force and last_checked is not None and min_interval > 0:

            elapsed = (now - last_checked).total_seconds()

            if elapsed < min_interval:

                return payment

        response = await self.bakong_client.check_transaction_by_md5(payment.khqr_md5)

        payment.last_checked_at = now

        if response.get("responseCode") == 0 and isinstance(response.get("data"), dict):

            tx_data = response["data"]

            matched, reason = verify_bakong_transaction_match(

                tx_data=tx_data,

                expected_account_id=payment.bakong_account_id or self.settings.bakong_account_id,

                expected_currency=payment.currency,

                expected_amount=payment.amount,

            )

            if matched:

                await self._ensure_order_not_already_paid(payment.order_id)

                payment.status = PaymentStatus.PAID

                payment.bakong_hash = str(tx_data.get("hash") or "") or None

                payment.transaction_ref = payment.bakong_hash or payment.khqr_md5

                payment.paid_at = now

                payment.failure_reason = None

            else:

                logger.warning("Bakong verification mismatch for %s: %s", payment.id, reason)

                payment.status = PaymentStatus.FAILED

                payment.failure_reason = reason

        else:

            self._mark_expired_if_past(payment)

        payment.updated_at = now

        await self.db.commit()

        await self.db.refresh(payment)

        return payment

    async def batch_check_bakong_payments(

        self, payment_ids: list[str] | None = None

    ) -> BatchCheckResponse:

        stmt = select(Payment).where(

            Payment.method == PaymentMethod.BAKONG,

            Payment.status == PaymentStatus.PENDING,

            Payment.khqr_md5.is_not(None),

        )

        if payment_ids:

            stmt = stmt.where(Payment.id.in_(payment_ids))

        stmt = stmt.limit(MAX_BATCH_SIZE)

        result = await self.db.execute(stmt)

        payments = list(result.scalars().all())

        if not payments:

            return BatchCheckResponse(

                checked_count=0,

                paid_count=0,

                expired_count=0,

                results=[],

            )

        md5_list = [p.khqr_md5 for p in payments if p.khqr_md5]

        api_res = await self.bakong_client.check_transaction_by_md5_list(md5_list)

        raw_items = api_res.get("data") if isinstance(api_res.get("data"), list) else []

        by_md5: dict[str, dict[str, Any]] = {}

        for item in raw_items:

            if isinstance(item, dict) and item.get("md5"):

                by_md5[str(item["md5"]).lower()] = item

        now = _utcnow()

        paid_count = 0

        expired_count = 0

        item_results: list[BatchCheckItemResult] = []

        for payment in payments:

            payment.last_checked_at = now

            md5 = (payment.khqr_md5 or "").lower()

            entry = by_md5.get(md5)

            tx_data = entry.get("data") if isinstance(entry, dict) else None

            if isinstance(tx_data, dict) and entry and entry.get("status") == "SUCCESS":

                matched, reason = verify_bakong_transaction_match(

                    tx_data=tx_data,

                    expected_account_id=payment.bakong_account_id or self.settings.bakong_account_id,

                    expected_currency=payment.currency,

                    expected_amount=payment.amount,

                )

                if matched:

                    payment.status = PaymentStatus.PAID

                    payment.bakong_hash = str(tx_data.get("hash") or "") or None

                    payment.transaction_ref = payment.bakong_hash or payment.khqr_md5

                    payment.paid_at = now

                    payment.failure_reason = None

                    paid_count += 1

                    item_results.append(

                        BatchCheckItemResult(

                            payment_id=payment.id,

                            order_id=payment.order_id,

                            md5=md5,

                            status=payment.status,

                            verified=True,

                            message=reason,

                        )

                    )

                else:

                    payment.status = PaymentStatus.FAILED

                    payment.failure_reason = reason

                    item_results.append(

                        BatchCheckItemResult(

                            payment_id=payment.id,

                            order_id=payment.order_id,

                            md5=md5,

                            status=payment.status,

                            verified=False,

                            message=reason,

                        )

                    )

            else:

                was_expired = self._mark_expired_if_past(payment)

                if was_expired:

                    expired_count += 1

                item_results.append(

                    BatchCheckItemResult(

                        payment_id=payment.id,

                        order_id=payment.order_id,

                        md5=md5,

                        status=payment.status,

                        verified=False,

                        message="Expired" if was_expired else "Still pending",

                    )

                )

            payment.updated_at = now

        await self.db.commit()

        return BatchCheckResponse(

            checked_count=len(payments),

            paid_count=paid_count,

            expired_count=expired_count,

            results=item_results,

        )

    async def handle_stripe_webhook(

        self,

        *,

        payload: bytes,

        signature_header: str | None,

    ) -> dict[str, Any]:

        """Verify signature and transition payment status strictly from Stripe events."""

        event = self.stripe_client.construct_webhook_event(

            payload=payload,

            signature_header=signature_header,

        )

        event_type = str(event.get("type") or "")

        obj = event.get("data", {}).get("object", {}) if isinstance(event.get("data"), dict) else {}

        payment = await self._find_payment_for_stripe_event(obj)

        if payment is None:

            logger.info("Ignoring Stripe webhook %s: no matching payment found.", event_type)

            return {

                "received": True,

                "event_type": event_type,

                "payment_id": None,

                "payment_status": None,

            }

        now = _utcnow()

        if event_type in {

            "checkout.session.completed",

            "checkout.session.async_payment_succeeded",

        }:

            stripe_pay_status = str(obj.get("payment_status") or "").lower()

            amount_total = obj.get("amount_total")

            currency = str(obj.get("currency") or "").upper()

            expected_units = to_stripe_unit_amount(payment.amount, payment.currency)

            if stripe_pay_status != "paid":

                logger.info(

                    "Stripe event %s for payment %s has payment_status=%s (awaiting settlement).",

                    event_type,

                    payment.id,

                    stripe_pay_status,

                )

            elif amount_total is not None and int(amount_total) != expected_units:

                payment.status = PaymentStatus.FAILED

                payment.failure_reason = (

                    f"Stripe amount mismatch (expected {expected_units}, got {amount_total})."

                )

            elif currency and currency != payment.currency.upper():

                payment.status = PaymentStatus.FAILED

                payment.failure_reason = (

                    f"Stripe currency mismatch (expected {payment.currency}, got {currency})."

                )

            elif payment.status != PaymentStatus.PAID:

                payment.status = PaymentStatus.PAID

                payment.paid_at = now

                payment.failure_reason = None

                pi_id = obj.get("payment_intent")

                if isinstance(pi_id, str):

                    payment.stripe_payment_intent_id = pi_id

                    payment.transaction_ref = pi_id

        elif event_type == "checkout.session.expired":

            if payment.status == PaymentStatus.PENDING:

                payment.status = PaymentStatus.EXPIRED

                payment.failure_reason = "Stripe Checkout Session expired."

        elif event_type in {

            "checkout.session.async_payment_failed",

            "payment_intent.payment_failed",

        }:

            if payment.status != PaymentStatus.PAID:

                last_error = obj.get("last_payment_error")

                message = (

                    last_error.get("message")

                    if isinstance(last_error, dict) and last_error.get("message")

                    else "Stripe payment failed."

                )

                payment.status = PaymentStatus.FAILED

                payment.failure_reason = str(message)[:500]

        payment.updated_at = now

        await self.db.commit()

        await self.db.refresh(payment)

        return {

            "received": True,

            "event_type": event_type,

            "payment_id": payment.id,

            "payment_status": payment.status.value,

        }

    async def _find_payment_for_stripe_event(self, obj: dict[str, Any]) -> Payment | None:

        metadata = obj.get("metadata") if isinstance(obj.get("metadata"), dict) else {}

        payment_id = metadata.get("payment_id")

        if payment_id:

            payment = await self.db.get(Payment, str(payment_id))

            if payment is not None:

                return payment

        obj_id = obj.get("id")

        if obj_id:

            stmt = select(Payment).where(

                (Payment.stripe_session_id == str(obj_id))

                | (Payment.stripe_payment_intent_id == str(obj_id))

            )

            result = await self.db.execute(stmt)

            payment = result.scalars().first()

            if payment is not None:

                return payment

        pi_id = obj.get("payment_intent")

        if isinstance(pi_id, str):

            stmt = select(Payment).where(Payment.stripe_payment_intent_id == pi_id)

            result = await self.db.execute(stmt)

            return result.scalars().first()

        return None
