from __future__ import annotations

import asyncio

import logging

from datetime import date, datetime, timezone

from typing import Any

import httpx

from app.core.config import Settings, get_settings

from app.core.exceptions import ExternalGatewayError, RateLimitExceededError

logger = logging.getLogger(__name__)

MAX_BATCH_SIZE = 50

class DailyQuotaTracker:

    def __init__(self, daily_limit: int = 100) -> None:

        self.daily_limit = daily_limit

        self._current_day: date = datetime.now(timezone.utc).date()

        self._count: int = 0

        self._lock = asyncio.Lock()

    def _roll_day_if_needed(self) -> None:

        today = datetime.now(timezone.utc).date()

        if today != self._current_day:

            self._current_day = today

            self._count = 0

    async def consume(self) -> int:

        async with self._lock:

            self._roll_day_if_needed()

            if self._count >= self.daily_limit:

                raise RateLimitExceededError(

                    f"Bakong daily request limit reached ({self.daily_limit}/day).",

                    details={

                        "limit": self.daily_limit,

                        "used": self._count,

                        "date_utc": self._current_day.isoformat(),

                    },

                )

            self._count += 1

            return self._count

    async def status(self) -> dict[str, Any]:

        async with self._lock:

            self._roll_day_if_needed()

            return {

                "date_utc": self._current_day.isoformat(),

                "used": self._count,

                "limit": self.daily_limit,

                "remaining": max(0, self.daily_limit - self._count),

            }

class BakongClient:

    """Async client wrapping all 10 Bakong Open API endpoints."""

    def __init__(

        self,

        settings: Settings | None = None,

        *,

        http_client: httpx.AsyncClient | None = None,

        quota_tracker: DailyQuotaTracker | None = None,

    ) -> None:

        self.settings = settings or get_settings()

        self._base_url = self.settings.bakong_base_url.rstrip("/")

        self._token = self.settings.bakong_api_token

        self._timeout = httpx.Timeout(self.settings.bakong_timeout_seconds)

        self._external_client = http_client

        self._token_lock = asyncio.Lock()

        self.quota = quota_tracker or DailyQuotaTracker(

            daily_limit=self.settings.bakong_daily_request_limit

        )

    @property

    def current_token(self) -> str:

        return self._token

    async def _post(

        self,

        endpoint: str,

        payload: dict[str, Any] | list[str],

        *,

        requires_auth: bool = True,

        _retried: bool = False,

    ) -> dict[str, Any]:

        await self.quota.consume()

        url = f"{self._base_url}{endpoint}"

        headers: dict[str, str] = {"Content-Type": "application/json"}

        if requires_auth and self._token:

            headers["Authorization"] = f"Bearer {self._token}"

        try:

            if self._external_client is not None:

                response = await self._external_client.post(

                    url,

                    json=payload,

                    headers=headers,

                    timeout=self._timeout,

                )

            else:

                async with httpx.AsyncClient(timeout=self._timeout) as client:

                    response = await client.post(url, json=payload, headers=headers)

        except httpx.TimeoutException as exc:

            logger.warning("Bakong API timeout on %s: %s", endpoint, exc)

            raise ExternalGatewayError(

                f"Bakong API timed out calling {endpoint}.",

                status_code=504,

                error_code="bakong_timeout",

            ) from exc

        except httpx.RequestError as exc:

            logger.error("Bakong API network error on %s: %s", endpoint, exc)

            raise ExternalGatewayError(

                f"Could not reach Bakong API at {endpoint}.",

                status_code=502,

                error_code="bakong_unreachable",

            ) from exc

        if response.status_code == 401 and requires_auth and not _retried:

            logger.info("Bakong returned 401 on %s — attempting token renewal.", endpoint)

            renewed = await self._try_renew_token()

            if renewed:

                return await self._post(

                    endpoint,

                    payload,

                    requires_auth=True,

                    _retried=True,

                )

            raise ExternalGatewayError(

                "Bakong authentication failed (401) and token renewal did not succeed.",

                status_code=401,

                error_code="bakong_unauthorized",

            )

        if response.status_code == 401:

            raise ExternalGatewayError(

                "Bakong authentication failed (401).",

                status_code=401,

                error_code="bakong_unauthorized",

            )

        if response.status_code == 429:

            raise RateLimitExceededError("Bakong API rate limit exceeded upstream.")

        if response.status_code >= 400:

            body = _safe_json(response)

            raise ExternalGatewayError(

                f"Bakong API returned HTTP {response.status_code} for {endpoint}.",

                status_code=502,

                error_code="bakong_api_error",

                details=body if isinstance(body, dict) else {"raw": response.text[:300]},

            )

        data = _safe_json(response)

        if not isinstance(data, dict):

            raise ExternalGatewayError(

                f"Unexpected non-JSON response from Bakong endpoint {endpoint}.",

                error_code="bakong_invalid_response",

            )

        return data

    async def _try_renew_token(self) -> bool:

        email = self.settings.bakong_registered_email.strip()

        if not email:

            logger.warning("Cannot renew Bakong token: BAKONG_REGISTERED_EMAIL is not set.")

            return False

        async with self._token_lock:

            try:

                result = await self.renew_token(email)

            except (ExternalGatewayError, RateLimitExceededError) as exc:

                logger.error("Bakong token renewal failed: %s", exc.message)

                return False

            data = result.get("data")

            new_token = data.get("token") if isinstance(data, dict) else None

            if new_token:

                self._token = str(new_token)

                logger.info("Bakong API token successfully renewed in memory.")

                return True

            logger.error("Bakong renew_token response did not contain data.token.")

            return False

    async def renew_token(self, email: str | None = None) -> dict[str, Any]:

        target_email = (email or self.settings.bakong_registered_email).strip()

        if not target_email:

            raise ExternalGatewayError(

                "Registered Bakong email is required to renew token.",

                status_code=400,

                error_code="missing_bakong_email",

            )

        return await self._post(

            "/v1/renew_token",

            {"email": target_email},

            requires_auth=False,

        )

    async def generate_deeplink_by_qr(

        self,

        *,

        qr: str,

        app_name: str = "Payment Service",

        app_icon_url: str | None = None,

        app_deeplink_callback: str | None = None,

    ) -> dict[str, Any]:

        source_info: dict[str, str] = {"appName": app_name}

        if app_icon_url:

            source_info["appIconUrl"] = app_icon_url

        if app_deeplink_callback:

            source_info["appDeepLinkCallback"] = app_deeplink_callback

        return await self._post(

            "/v1/generate_deeplink_by_qr",

            {"qr": qr, "sourceInfo": source_info},

        )

    async def check_transaction_by_md5(self, md5: str) -> dict[str, Any]:

        return await self._post("/v1/check_transaction_by_md5", {"md5": md5.strip().lower()})

    async def check_transaction_by_hash(self, tx_hash: str) -> dict[str, Any]:

        return await self._post("/v1/check_transaction_by_hash", {"hash": tx_hash.strip()})

    async def check_transaction_by_short_hash(

        self,

        *,

        short_hash: str,

        amount: float,

        currency: str,

    ) -> dict[str, Any]:

        return await self._post(

            "/v1/check_transaction_by_short_hash",

            {

                "hash": short_hash.strip(),

                "amount": amount,

                "currency": currency.strip().upper(),

            },

        )

    async def check_bakong_account(self, account_id: str) -> dict[str, Any]:

        return await self._post(

            "/v1/check_bakong_account",

            {"accountId": account_id.strip()},

        )

    async def check_transaction_by_instruction_ref(

        self, instruction_ref: str

    ) -> dict[str, Any]:

        return await self._post(

            "/v1/check_transaction_by_instruction_ref",

            {"instructionRef": instruction_ref.strip()},

        )

    async def check_transaction_by_external_ref(self, external_ref: str) -> dict[str, Any]:

        return await self._post(

            "/v1/check_transaction_by_external_ref",

            {"externalRef": external_ref.strip()},

        )

    async def check_transaction_by_md5_list(self, md5_list: list[str]) -> dict[str, Any]:

        cleaned = [item.strip().lower() for item in md5_list if item.strip()]

        if not cleaned:

            raise ExternalGatewayError(

                "md5_list must contain at least 1 MD5 hash.",

                status_code=422,

                error_code="invalid_batch_size",

            )

        if len(cleaned) > MAX_BATCH_SIZE:

            raise ExternalGatewayError(

                f"Bakong check_transaction_by_md5_list accepts at most {MAX_BATCH_SIZE} items.",

                status_code=422,

                error_code="invalid_batch_size",

            )

        return await self._post("/v1/check_transaction_by_md5_list", cleaned)

    async def check_transaction_by_hash_list(self, hash_list: list[str]) -> dict[str, Any]:

        cleaned = [item.strip() for item in hash_list if item.strip()]

        if not cleaned:

            raise ExternalGatewayError(

                "hash_list must contain at least 1 transaction hash.",

                status_code=422,

                error_code="invalid_batch_size",

            )

        if len(cleaned) > MAX_BATCH_SIZE:

            raise ExternalGatewayError(

                f"Bakong check_transaction_by_hash_list accepts at most {MAX_BATCH_SIZE} items.",

                status_code=422,

                error_code="invalid_batch_size",

            )

        return await self._post("/v1/check_transaction_by_hash_list", cleaned)

def _safe_json(response: httpx.Response) -> Any:

    try:

        return response.json()

    except ValueError:

        return None

_shared_quota_tracker: DailyQuotaTracker | None = None

def get_bakong_client() -> BakongClient:

    """FastAPI dependency returning a BakongClient sharing the process quota tracker."""

    global _shared_quota_tracker

    settings = get_settings()

    if _shared_quota_tracker is None:

        _shared_quota_tracker = DailyQuotaTracker(

            daily_limit=settings.bakong_daily_request_limit

        )

    return BakongClient(settings=settings, quota_tracker=_shared_quota_tracker)
