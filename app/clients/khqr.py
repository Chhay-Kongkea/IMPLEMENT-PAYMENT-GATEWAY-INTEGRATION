"""Pure-Python Bakong KHQR generator (TLV, CRC-16/CCITT-FALSE, MD5).

Built from scratch according to the EMVCo Merchant-Presented Mode and
NBC Bakong KHQR specifications — no third-party KHQR library is used.
"""

from __future__ import annotations

import hashlib

import time

from dataclasses import dataclass

from datetime import datetime, timedelta, timezone

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from app.core.exceptions import KHQRValidationError

CURRENCY_CODES: dict[str, str] = {

    "USD": "840",

    "KHR": "116",

}

TAG_PAYLOAD_FORMAT = "00"

TAG_POINT_OF_INITIATION = "01"

TAG_INDIVIDUAL_ACCOUNT = "29"

TAG_MERCHANT_ACCOUNT = "30"

TAG_MERCHANT_CATEGORY = "52"

TAG_TRANSACTION_CURRENCY = "53"

TAG_TRANSACTION_AMOUNT = "54"

TAG_COUNTRY_CODE = "58"

TAG_MERCHANT_NAME = "59"

TAG_MERCHANT_CITY = "60"

TAG_ADDITIONAL_DATA = "62"

TAG_CRC = "63"

TAG_TIMESTAMP = "99"

@dataclass(frozen=True, slots=True)

class KHQRPayload:

    """Result of generating a dynamic or static KHQR string."""

    qr_string: str

    md5: str

    crc: str

    account_id: str

    amount: Decimal

    currency: str

    bill_number: str | None

    created_at: datetime

    expires_at: datetime

def encode_tlv(tag: str, value: str) -> str:

    """Encode a single EMVCo TLV element: 2-char tag + 2-digit length + value."""

    if len(tag) != 2:

        raise KHQRValidationError(f"TLV tag must be exactly 2 characters, got '{tag}'.")

    byte_length = len(value.encode("utf-8"))

    if byte_length > 99:

        raise KHQRValidationError(

            f"TLV value for tag '{tag}' exceeds 99 bytes (got {byte_length})."

        )

    return f"{tag}{byte_length:02d}{value}"

def parse_tlv(payload: str) -> dict[str, str]:

    """Parse a TLV-encoded KHQR string into a dict mapping tag -> value.

    Uses character length matching EMVCo ASCII strings (with safe bounds checks).
    """

    result: dict[str, str] = {}

    index = 0

    total = len(payload)

    while index < total:

        if index + 4 > total:

            raise KHQRValidationError("Malformed TLV payload: truncated header.")

        tag = payload[index : index + 2]

        length_str = payload[index + 2 : index + 4]

        if not length_str.isdigit():

            raise KHQRValidationError(

                f"Malformed TLV payload: invalid length '{length_str}' for tag '{tag}'."

            )

        length = int(length_str)

        start = index + 4

        end = start + length

        if end > total:

            raise KHQRValidationError(

                f"Malformed TLV payload: truncated value for tag '{tag}'."

            )

        result[tag] = payload[start:end]

        index = end

    return result

def compute_crc16(data: str) -> str:

    """Compute CRC-16/CCITT-FALSE (poly=0x1021, init=0xFFFF) as 4 uppercase hex chars."""

    crc = 0xFFFF

    for byte in data.encode("utf-8"):

        crc ^= byte << 8

        for _ in range(8):

            if crc & 0x8000:

                crc = ((crc << 1) ^ 0x1021) & 0xFFFF

            else:

                crc = (crc << 1) & 0xFFFF

    return f"{crc:04X}"

def compute_md5(qr_string: str) -> str:

    """Compute lowercase MD5 hex digest of the full KHQR string."""

    return hashlib.md5(qr_string.encode("utf-8")).hexdigest()

def verify_crc16(qr_string: str) -> bool:

    """Verify the trailing Tag 63 CRC-16 checksum of a KHQR string."""

    if len(qr_string) < 8 or qr_string[-8:-4] != "6304":

        return False

    expected = qr_string[-4:].upper()

    body = qr_string[:-4]

    return compute_crc16(body) == expected

def _format_amount(amount: Decimal | str | int | float, currency: str) -> tuple[Decimal, str]:

    try:

        dec = Decimal(str(amount))

    except (InvalidOperation, ValueError) as exc:

        raise KHQRValidationError(f"Invalid amount '{amount}'.") from exc

    if dec <= 0:

        raise KHQRValidationError("KHQR amount must be greater than zero.")

    if currency == "USD":

        quantized = dec.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        if quantized != dec and dec.as_tuple().exponent < -2:

            raise KHQRValidationError("USD amount supports at most 2 decimal places.")

        formatted = f"{quantized:.2f}".rstrip("0").rstrip(".")

        return quantized, formatted

    if currency == "KHR":

        if dec != dec.to_integral_value():

            raise KHQRValidationError("KHR amount must be a whole integer.")

        quantized = dec.quantize(Decimal("1"), rounding=ROUND_HALF_UP)

        if quantized < 1:

            raise KHQRValidationError("KHR amount must be at least 1.")

        return quantized, str(int(quantized))

    raise KHQRValidationError(f"Unsupported KHQR currency '{currency}'. Use USD or KHR.")

def generate_dynamic_khqr(

    *,

    bakong_account_id: str,

    merchant_name: str,

    merchant_city: str,

    amount: Decimal | str | int | float,

    currency: str,

    bill_number: str | None = None,

    expiry_seconds: int = 300,

    merchant_id: str | None = None,

    acquiring_bank: str | None = None,

    store_label: str | None = None,

    terminal_label: str | None = None,

    phone_number: str | None = None,

    purpose_of_transaction: str | None = None,

    now_ms: int | None = None,

) -> KHQRPayload:

    """Build a valid, payable dynamic Bakong KHQR payload from scratch.

    Includes:
    - Tag 00: Payload Format Indicator (01)
    - Tag 01: Point of Initiation Method (12 = Dynamic)
    - Tag 29 (Individual) or Tag 30 (Merchant) account template
    - Tag 52: Merchant Category Code (5999)
    - Tag 53: Transaction Currency (840 = USD, 116 = KHR)
    - Tag 54: Transaction Amount
    - Tag 58: Country Code (KH)
    - Tag 59: Merchant Name
    - Tag 60: Merchant City
    - Tag 62: Additional Data Field Template (bill number, store, phone, terminal, purpose)
    - Tag 99: Timestamp & Expiry Template (epoch ms)
    - Tag 63: CRC-16/CCITT-FALSE
    """

    account_id = bakong_account_id.strip()

    if not account_id or "@" not in account_id:

        raise KHQRValidationError(

            "Invalid Bakong account ID. Expected format like 'username@bank'."

        )

    if len(account_id) > 32:

        raise KHQRValidationError("Bakong account ID must be at most 32 characters.")

    currency_upper = currency.strip().upper()

    if currency_upper not in CURRENCY_CODES:

        raise KHQRValidationError(

            f"Unsupported currency '{currency}'. Allowed values: USD, KHR."

        )

    name = merchant_name.strip()[:25]

    if not name:

        raise KHQRValidationError("Merchant name is required.")

    city = merchant_city.strip()[:15]

    if not city:

        raise KHQRValidationError("Merchant city is required.")

    if expiry_seconds < 30 or expiry_seconds > 86400:

        raise KHQRValidationError("Expiry duration must be between 30 and 86400 seconds.")

    normalized_amount, amount_str = _format_amount(amount, currency_upper)

    if merchant_id:

        account_parts = [

            encode_tlv("00", account_id),

            encode_tlv("01", merchant_id.strip()[:32]),

        ]

        if acquiring_bank:

            account_parts.append(encode_tlv("02", acquiring_bank.strip()[:32]))

        account_tag = encode_tlv(TAG_MERCHANT_ACCOUNT, "".join(account_parts))

    else:

        account_parts = [encode_tlv("00", account_id)]

        if acquiring_bank:

            account_parts.append(encode_tlv("02", acquiring_bank.strip()[:32]))

        account_tag = encode_tlv(TAG_INDIVIDUAL_ACCOUNT, "".join(account_parts))

    segments = [

        encode_tlv(TAG_PAYLOAD_FORMAT, "01"),

        encode_tlv(TAG_POINT_OF_INITIATION, "12"),

        account_tag,

        encode_tlv(TAG_MERCHANT_CATEGORY, "5999"),

        encode_tlv(TAG_TRANSACTION_CURRENCY, CURRENCY_CODES[currency_upper]),

        encode_tlv(TAG_TRANSACTION_AMOUNT, amount_str),

        encode_tlv(TAG_COUNTRY_CODE, "KH"),

        encode_tlv(TAG_MERCHANT_NAME, name),

        encode_tlv(TAG_MERCHANT_CITY, city),

    ]

    additional_parts: list[str] = []

    clean_bill = bill_number.strip()[:25] if bill_number else None

    if clean_bill:

        additional_parts.append(encode_tlv("01", clean_bill))

    if phone_number:

        additional_parts.append(encode_tlv("02", phone_number.strip()[:25]))

    if store_label:

        additional_parts.append(encode_tlv("03", store_label.strip()[:25]))

    if terminal_label:

        additional_parts.append(encode_tlv("07", terminal_label.strip()[:25]))

    if purpose_of_transaction:

        additional_parts.append(encode_tlv("08", purpose_of_transaction.strip()[:25]))

    if additional_parts:

        segments.append(encode_tlv(TAG_ADDITIONAL_DATA, "".join(additional_parts)))

    creation_ms = now_ms if now_ms is not None else int(time.time() * 1000)

    expiration_ms = creation_ms + (expiry_seconds * 1000)

    timestamp_value = encode_tlv("00", str(creation_ms)) + encode_tlv("01", str(expiration_ms))

    segments.append(encode_tlv(TAG_TIMESTAMP, timestamp_value))

    payload_without_crc = "".join(segments) + f"{TAG_CRC}04"

    crc = compute_crc16(payload_without_crc)

    qr_string = f"{payload_without_crc}{crc}"

    md5 = compute_md5(qr_string)

    created_at = datetime.fromtimestamp(creation_ms / 1000, tz=timezone.utc)

    expires_at = created_at + timedelta(seconds=expiry_seconds)

    return KHQRPayload(

        qr_string=qr_string,

        md5=md5,

        crc=crc,

        account_id=account_id,

        amount=normalized_amount,

        currency=currency_upper,

        bill_number=clean_bill,

        created_at=created_at,

        expires_at=expires_at,

    )
