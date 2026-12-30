"""Payment Service API router (Section C + helper endpoints)."""

from fastapi import APIRouter, Depends, Header, Query, Request, Response, status

from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.bakong_client import BakongClient, get_bakong_client

from app.clients.stripe_client import StripeGatewayClient, get_stripe_client

from app.core.config import get_settings

from app.core.database import get_db

from app.models.payment import StripeUIMode

from app.schemas.payment import (

    BatchCheckRequest,

    BatchCheckResponse,

    CreatePaymentRequest,

    PaymentResponse,

)

from app.schemas.stripe import StripeConfigResponse, StripeWebhookResponse

from app.services.payment_service import PaymentService, to_payment_response

router = APIRouter(prefix="/payments", tags=["Payments"])

def _build_service(

    db: AsyncSession = Depends(get_db),

    bakong_client: BakongClient = Depends(get_bakong_client),

    stripe_client: StripeGatewayClient = Depends(get_stripe_client),

) -> PaymentService:

    return PaymentService(

        db=db,

        bakong_client=bakong_client,

        stripe_client=stripe_client,

        settings=get_settings(),

    )

@router.get(

    "/stripe/config",

    response_model=StripeConfigResponse,

    summary="Get public Stripe configuration (publishable key only)",

)

async def get_stripe_public_config() -> StripeConfigResponse:

    settings = get_settings()

    return StripeConfigResponse(

        publishable_key=settings.stripe_publishable_key,

        api_version=settings.stripe_api_version,

        default_ui_mode=StripeUIMode(settings.stripe_default_ui_mode),

    )

@router.post(

    "",

    response_model=PaymentResponse,

    status_code=status.HTTP_201_CREATED,

    summary="Create a payment for an order with BAKONG or STRIPE",

)

async def create_payment(

    payload: CreatePaymentRequest,

    service: PaymentService = Depends(_build_service),

) -> PaymentResponse:

    settings = get_settings()

    payment = await service.create_payment(payload)

    return to_payment_response(payment, api_prefix=settings.api_prefix)

@router.post(

    "/bakong/check-batch",

    response_model=BatchCheckResponse,

    summary="Batch check pending Bakong payments via /v1/check_transaction_by_md5_list",

)

async def batch_check_bakong_payments(

    payload: BatchCheckRequest,

    service: PaymentService = Depends(_build_service),

) -> BatchCheckResponse:

    return await service.batch_check_bakong_payments(payload.payment_ids)

@router.post(

    "/webhooks/stripe",

    response_model=StripeWebhookResponse,

    summary="Receive Stripe webhook events (signature verified, no JWT)",

)

async def stripe_webhook(

    request: Request,

    stripe_signature: str | None = Header(default=None, alias="Stripe-Signature"),

    service: PaymentService = Depends(_build_service),

) -> StripeWebhookResponse:

    raw_body = await request.body()

    result = await service.handle_stripe_webhook(

        payload=raw_body,

        signature_header=stripe_signature,

    )

    return StripeWebhookResponse(**result)

@router.get(

    "/{payment_id}",

    response_model=PaymentResponse,

    summary="Return the payment status",

)

async def get_payment(

    payment_id: str,

    service: PaymentService = Depends(_build_service),

) -> PaymentResponse:

    settings = get_settings()

    payment = await service.get_payment(payment_id)

    return to_payment_response(payment, api_prefix=settings.api_prefix)

@router.get(

    "/{payment_id}/qr",

    response_class=Response,

    responses={200: {"content": {"image/png": {}}}},

    summary="Return the KHQR image (PNG)",

)

async def get_payment_qr(

    payment_id: str,

    service: PaymentService = Depends(_build_service),

) -> Response:

    png_bytes = await service.get_payment_qr_png(payment_id)

    return Response(

        content=png_bytes,

        media_type="image/png",

        headers={"Cache-Control": "no-store"},

    )

@router.post(

    "/{payment_id}/check",

    response_model=PaymentResponse,

    summary="Check a Bakong payment by MD5 and verify account, currency, and amount",

)

async def check_bakong_payment(

    payment_id: str,

    force: bool = Query(default=False, description="Bypass cooldown interval if needed."),

    service: PaymentService = Depends(_build_service),

) -> PaymentResponse:

    settings = get_settings()

    payment = await service.check_bakong_payment(payment_id, force=force)

    return to_payment_response(payment, api_prefix=settings.api_prefix)

@router.post(

    "/{payment_id}/regenerate-qr",

    response_model=PaymentResponse,

    status_code=status.HTTP_201_CREATED,

    summary="Generate a fresh dynamic KHQR for an expired or failed Bakong payment",

)

async def regenerate_bakong_qr(

    payment_id: str,

    expiry_seconds: int | None = Query(default=None, ge=30, le=3600),

    service: PaymentService = Depends(_build_service),

) -> PaymentResponse:

    settings = get_settings()

    payment = await service.regenerate_bakong_qr(payment_id, expiry_seconds=expiry_seconds)

    return to_payment_response(payment, api_prefix=settings.api_prefix)
