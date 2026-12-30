"""Router exposing KHQR generation, quota status, and all 10 Bakong Open APIs."""

from fastapi import APIRouter, Depends

from app.clients.bakong_client import BakongClient, get_bakong_client

from app.clients.khqr import generate_dynamic_khqr, verify_crc16

from app.core.config import get_settings

from app.schemas.bakong import (

    BakongAPIResponse,

    BakongAccountRequest,

    BakongDeeplinkRequest,

    BakongExternalRefRequest,

    BakongHashListRequest,

    BakongHashRequest,

    BakongInstructionRefRequest,

    BakongMD5ListRequest,

    BakongMD5Request,

    BakongQuotaResponse,

    BakongRenewTokenRequest,

    BakongShortHashRequest,

    KHQRGenerateRequest,

    KHQRGenerateResponse,

)

router = APIRouter(prefix="/bakong", tags=["Bakong Open API"])

@router.post(

    "/khqr/generate",

    response_model=KHQRGenerateResponse,

    summary="Generate a dynamic KHQR string from scratch (TLV, CRC-16, MD5)",

)

async def generate_khqr_preview(payload: KHQRGenerateRequest) -> KHQRGenerateResponse:

    settings = get_settings()

    result = generate_dynamic_khqr(

        bakong_account_id=payload.bakong_account_id or settings.bakong_account_id,

        merchant_name=payload.merchant_name or settings.bakong_merchant_name,

        merchant_city=payload.merchant_city or settings.bakong_merchant_city,

        amount=payload.amount,

        currency=payload.currency,

        bill_number=payload.bill_number,

        expiry_seconds=payload.expiry_seconds,

        merchant_id=settings.bakong_merchant_id,

        acquiring_bank=settings.bakong_acquiring_bank,

        store_label=settings.bakong_store_label,

        terminal_label=settings.bakong_terminal_label,

        phone_number=settings.bakong_phone_number,

        purpose_of_transaction=payload.purpose_of_transaction,

    )

    return KHQRGenerateResponse(

        qr_string=result.qr_string,

        md5=result.md5,

        crc=result.crc,

        account_id=result.account_id,

        amount=result.amount,

        currency=result.currency,

        bill_number=result.bill_number,

        created_at=result.created_at,

        expires_at=result.expires_at,

        crc_valid=verify_crc16(result.qr_string),

    )

@router.get(

    "/quota",

    response_model=BakongQuotaResponse,

    summary="View daily Bakong Open API request quota usage (100/day limit)",

)

async def get_bakong_quota(

    client: BakongClient = Depends(get_bakong_client),

) -> BakongQuotaResponse:

    status = await client.quota.status()

    return BakongQuotaResponse(**status)

@router.post("/renew_token", response_model=BakongAPIResponse)

async def renew_token(

    payload: BakongRenewTokenRequest,

    client: BakongClient = Depends(get_bakong_client),

) -> BakongAPIResponse:

    data = await client.renew_token(payload.email)

    return BakongAPIResponse(endpoint="/v1/renew_token", data=data)

@router.post("/generate_deeplink_by_qr", response_model=BakongAPIResponse)

async def generate_deeplink_by_qr(

    payload: BakongDeeplinkRequest,

    client: BakongClient = Depends(get_bakong_client),

) -> BakongAPIResponse:

    data = await client.generate_deeplink_by_qr(

        qr=payload.qr,

        app_name=payload.app_name,

        app_icon_url=payload.app_icon_url,

        app_deeplink_callback=payload.app_deeplink_callback,

    )

    return BakongAPIResponse(endpoint="/v1/generate_deeplink_by_qr", data=data)

@router.post("/check_transaction_by_md5", response_model=BakongAPIResponse)

async def check_transaction_by_md5(

    payload: BakongMD5Request,

    client: BakongClient = Depends(get_bakong_client),

) -> BakongAPIResponse:

    data = await client.check_transaction_by_md5(payload.md5)

    return BakongAPIResponse(endpoint="/v1/check_transaction_by_md5", data=data)

@router.post("/check_transaction_by_hash", response_model=BakongAPIResponse)

async def check_transaction_by_hash(

    payload: BakongHashRequest,

    client: BakongClient = Depends(get_bakong_client),

) -> BakongAPIResponse:

    data = await client.check_transaction_by_hash(payload.hash)

    return BakongAPIResponse(endpoint="/v1/check_transaction_by_hash", data=data)

@router.post("/check_transaction_by_short_hash", response_model=BakongAPIResponse)

async def check_transaction_by_short_hash(

    payload: BakongShortHashRequest,

    client: BakongClient = Depends(get_bakong_client),

) -> BakongAPIResponse:

    data = await client.check_transaction_by_short_hash(

        short_hash=payload.hash,

        amount=payload.amount,

        currency=payload.currency,

    )

    return BakongAPIResponse(endpoint="/v1/check_transaction_by_short_hash", data=data)

@router.post("/check_bakong_account", response_model=BakongAPIResponse)

async def check_bakong_account(

    payload: BakongAccountRequest,

    client: BakongClient = Depends(get_bakong_client),

) -> BakongAPIResponse:

    data = await client.check_bakong_account(payload.account_id)

    return BakongAPIResponse(endpoint="/v1/check_bakong_account", data=data)

@router.post("/check_transaction_by_instruction_ref", response_model=BakongAPIResponse)

async def check_transaction_by_instruction_ref(

    payload: BakongInstructionRefRequest,

    client: BakongClient = Depends(get_bakong_client),

) -> BakongAPIResponse:

    data = await client.check_transaction_by_instruction_ref(payload.instruction_ref)

    return BakongAPIResponse(endpoint="/v1/check_transaction_by_instruction_ref", data=data)

@router.post("/check_transaction_by_external_ref", response_model=BakongAPIResponse)

async def check_transaction_by_external_ref(

    payload: BakongExternalRefRequest,

    client: BakongClient = Depends(get_bakong_client),

) -> BakongAPIResponse:

    data = await client.check_transaction_by_external_ref(payload.external_ref)

    return BakongAPIResponse(endpoint="/v1/check_transaction_by_external_ref", data=data)

@router.post("/check_transaction_by_md5_list", response_model=BakongAPIResponse)

async def check_transaction_by_md5_list(

    payload: BakongMD5ListRequest,

    client: BakongClient = Depends(get_bakong_client),

) -> BakongAPIResponse:

    data = await client.check_transaction_by_md5_list(payload.md5_list)

    return BakongAPIResponse(endpoint="/v1/check_transaction_by_md5_list", data=data)

@router.post("/check_transaction_by_hash_list", response_model=BakongAPIResponse)

async def check_transaction_by_hash_list(

    payload: BakongHashListRequest,

    client: BakongClient = Depends(get_bakong_client),

) -> BakongAPIResponse:

    data = await client.check_transaction_by_hash_list(payload.hash_list)

    return BakongAPIResponse(endpoint="/v1/check_transaction_by_hash_list", data=data)
