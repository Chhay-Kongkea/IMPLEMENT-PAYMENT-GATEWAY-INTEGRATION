"""Unit tests for pure-Python KHQR generation (TLV, CRC-16, MD5, QR PNG)."""

from decimal import Decimal

import pytest

from app.clients.khqr import (

    compute_crc16,

    compute_md5,

    encode_tlv,

    generate_dynamic_khqr,

    parse_tlv,

    verify_crc16,

)

from app.core.exceptions import KHQRValidationError

from app.utils.qr_image import render_khqr_png

def test_crc16_known_vector() -> None:

    assert compute_crc16("123456789") == "29B1"

def test_tlv_encode_and_parse_roundtrip() -> None:

    encoded = encode_tlv("00", "01") + encode_tlv("58", "KH") + encode_tlv("59", "ISTAD")

    parsed = parse_tlv(encoded)

    assert parsed == {"00": "01", "58": "KH", "59": "ISTAD"}

def test_generate_dynamic_khqr_usd_individual() -> None:

    payload = generate_dynamic_khqr(

        bakong_account_id="john_doe@aclb",

        merchant_name="ISTAD Store",

        merchant_city="Phnom Penh",

        amount=Decimal("1.50"),

        currency="USD",

        bill_number="INV-001",

        expiry_seconds=300,

        now_ms=1700000000000,

    )

    assert verify_crc16(payload.qr_string) is True

    assert payload.md5 == compute_md5(payload.qr_string)

    assert len(payload.md5) == 32

    tags = parse_tlv(payload.qr_string)

    assert tags["00"] == "01"

    assert tags["01"] == "12"

    assert "29" in tags

    assert tags["52"] == "5999"

    assert tags["53"] == "840"

    assert tags["54"] == "1.5"

    assert tags["58"] == "KH"

    assert tags["59"] == "ISTAD Store"

    assert tags["60"] == "Phnom Penh"

    assert tags["63"] == payload.crc

    account_sub = parse_tlv(tags["29"])

    assert account_sub["00"] == "john_doe@aclb"

    additional_sub = parse_tlv(tags["62"])

    assert additional_sub["01"] == "INV-001"

    timestamp_sub = parse_tlv(tags["99"])

    assert timestamp_sub["00"] == "1700000000000"

    assert timestamp_sub["01"] == str(1700000000000 + 300_000)

def test_generate_dynamic_khqr_khr_merchant() -> None:

    payload = generate_dynamic_khqr(

        bakong_account_id="shop@aba",

        merchant_name="Coffee House",

        merchant_city="Siem Reap",

        amount=Decimal("4000"),

        currency="KHR",

        bill_number="BILL-42",

        merchant_id="MID-123",

        acquiring_bank="ABA Bank",

    )

    assert verify_crc16(payload.qr_string) is True

    tags = parse_tlv(payload.qr_string)

    assert "30" in tags

    assert tags["53"] == "116"

    assert tags["54"] == "4000"

    sub30 = parse_tlv(tags["30"])

    assert sub30["00"] == "shop@aba"

    assert sub30["01"] == "MID-123"

    assert sub30["02"] == "ABA Bank"

def test_verify_crc16_detects_tampering() -> None:

    payload = generate_dynamic_khqr(

        bakong_account_id="john@aclb",

        merchant_name="Shop",

        merchant_city="Phnom Penh",

        amount=Decimal("2.00"),

        currency="USD",

    )

    tampered = payload.qr_string.replace("Phnom Penh", "Battambang")

    assert verify_crc16(tampered) is False

def test_invalid_inputs_raise_validation_error() -> None:

    with pytest.raises(KHQRValidationError):

        generate_dynamic_khqr(

            bakong_account_id="missing_at_sign",

            merchant_name="Shop",

            merchant_city="Phnom Penh",

            amount=Decimal("1.00"),

            currency="USD",

        )

    with pytest.raises(KHQRValidationError):

        generate_dynamic_khqr(

            bakong_account_id="shop@aclb",

            merchant_name="Shop",

            merchant_city="Phnom Penh",

            amount=Decimal("100.50"),

            currency="KHR",

        )

def test_render_khqr_png() -> None:

    payload = generate_dynamic_khqr(

        bakong_account_id="john@aclb",

        merchant_name="Shop",

        merchant_city="Phnom Penh",

        amount=Decimal("1.00"),

        currency="USD",

    )

    png_bytes = render_khqr_png(payload.qr_string)

    assert png_bytes.startswith(b"\x89PNG\r\n\x1a\n")

    assert len(png_bytes) > 500
