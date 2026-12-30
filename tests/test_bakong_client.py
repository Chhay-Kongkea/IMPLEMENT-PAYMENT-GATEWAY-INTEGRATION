"""Unit tests for all 10 Bakong Open API endpoints, 401 auto-renew, and quota limit."""

import json

import httpx

import pytest

from app.clients.bakong_client import BakongClient, DailyQuotaTracker

from app.core.config import Settings

from app.core.exceptions import ExternalGatewayError, RateLimitExceededError

def _make_settings(limit: int = 100) -> Settings:

    return Settings(

        app_env="test",

        bakong_base_url="https://api-bakong.nbc.gov.kh",

        bakong_api_token="old_token",

        bakong_registered_email="dev@istad.co",

        bakong_daily_request_limit=limit,

    )

@pytest.mark.asyncio

async def test_all_10_bakong_endpoints_use_post_and_bearer() -> None:

    called_paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:

        called_paths.append(request.url.path)

        assert request.method == "POST"

        if request.url.path != "/v1/renew_token":

            assert request.headers.get("Authorization") == "Bearer old_token"

        return httpx.Response(200, json={"responseCode": 0, "data": {}})

    transport = httpx.MockTransport(handler)

    async with httpx.AsyncClient(transport=transport) as http_client:

        client = BakongClient(settings=_make_settings(), http_client=http_client)

        await client.renew_token("dev@istad.co")

        await client.generate_deeplink_by_qr(qr="000201...", app_name="ISTAD")

        await client.check_transaction_by_md5("a" * 32)

        await client.check_transaction_by_hash("txhash123")

        await client.check_transaction_by_short_hash(

            short_hash="tx1234", amount=1.0, currency="USD"

        )

        await client.check_bakong_account("john@aclb")

        await client.check_transaction_by_instruction_ref("INST-1")

        await client.check_transaction_by_external_ref("EXT-1")

        await client.check_transaction_by_md5_list(["a" * 32, "b" * 32])

        await client.check_transaction_by_hash_list(["h1", "h2"])

    assert called_paths == [

        "/v1/renew_token",

        "/v1/generate_deeplink_by_qr",

        "/v1/check_transaction_by_md5",

        "/v1/check_transaction_by_hash",

        "/v1/check_transaction_by_short_hash",

        "/v1/check_bakong_account",

        "/v1/check_transaction_by_instruction_ref",

        "/v1/check_transaction_by_external_ref",

        "/v1/check_transaction_by_md5_list",

        "/v1/check_transaction_by_hash_list",

    ]

@pytest.mark.asyncio

async def test_401_renews_token_and_retries_once() -> None:

    attempts: list[tuple[str, str | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:

        auth = request.headers.get("Authorization")

        attempts.append((request.url.path, auth))

        if request.url.path == "/v1/check_transaction_by_md5":

            if auth == "Bearer old_token":

                return httpx.Response(401, json={"responseCode": 1, "responseMessage": "Unauthorized"})

            assert auth == "Bearer fresh_token"

            return httpx.Response(200, json={"responseCode": 0, "data": {"hash": "abc"}})

        if request.url.path == "/v1/renew_token":

            body = json.loads(request.content.decode("utf-8"))

            assert body == {"email": "dev@istad.co"}

            return httpx.Response(200, json={"responseCode": 0, "data": {"token": "fresh_token"}})

        return httpx.Response(404)

    transport = httpx.MockTransport(handler)

    async with httpx.AsyncClient(transport=transport) as http_client:

        client = BakongClient(settings=_make_settings(), http_client=http_client)

        result = await client.check_transaction_by_md5("a" * 32)

    assert result["responseCode"] == 0

    assert client.current_token == "fresh_token"

    assert attempts == [

        ("/v1/check_transaction_by_md5", "Bearer old_token"),

        ("/v1/renew_token", None),

        ("/v1/check_transaction_by_md5", "Bearer fresh_token"),

    ]

@pytest.mark.asyncio

async def test_401_does_not_retry_more_than_once() -> None:

    def handler(request: httpx.Request) -> httpx.Response:

        if request.url.path == "/v1/renew_token":

            return httpx.Response(200, json={"responseCode": 0, "data": {"token": "still_bad"}})

        return httpx.Response(401, json={"responseCode": 1})

    transport = httpx.MockTransport(handler)

    async with httpx.AsyncClient(transport=transport) as http_client:

        client = BakongClient(settings=_make_settings(), http_client=http_client)

        with pytest.raises(ExternalGatewayError) as exc_info:

            await client.check_bakong_account("john@aclb")

        assert exc_info.value.status_code == 401

@pytest.mark.asyncio

async def test_daily_quota_limit_enforced() -> None:

    def handler(_request: httpx.Request) -> httpx.Response:

        return httpx.Response(200, json={"responseCode": 0, "data": {}})

    transport = httpx.MockTransport(handler)

    async with httpx.AsyncClient(transport=transport) as http_client:

        client = BakongClient(

            settings=_make_settings(limit=2),

            http_client=http_client,

            quota_tracker=DailyQuotaTracker(daily_limit=2),

        )

        await client.check_bakong_account("a@aclb")

        await client.check_bakong_account("b@aclb")

        with pytest.raises(RateLimitExceededError):

            await client.check_bakong_account("c@aclb")

@pytest.mark.asyncio

async def test_batch_list_rejects_over_50_items() -> None:

    client = BakongClient(settings=_make_settings())

    with pytest.raises(ExternalGatewayError) as exc_md5:

        await client.check_transaction_by_md5_list(["a" * 32] * 51)

    assert exc_md5.value.status_code == 422

    with pytest.raises(ExternalGatewayError) as exc_hash:

        await client.check_transaction_by_hash_list(["h"] * 51)

    assert exc_hash.value.status_code == 422
