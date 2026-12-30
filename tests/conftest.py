"""Shared pytest fixtures for async database and FastAPI test client."""

from collections.abc import AsyncGenerator

import pytest_asyncio

from httpx import ASGITransport, AsyncClient

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.clients.bakong_client import BakongClient, DailyQuotaTracker, get_bakong_client

from app.clients.stripe_client import (

    StripeGatewayClient,

    StripeSessionResult,

    get_stripe_client,

)

from app.core.config import Settings

from app.core.database import Base, get_db

from app.main import create_app

from app.models.payment import StripeUIMode

class FakeStripeClient(StripeGatewayClient):

    """Deterministic Stripe client for API tests."""

    def __init__(self, settings: Settings) -> None:

        super().__init__(settings=settings)

        self.created_modes: list[str] = []

        self.next_webhook_event: dict | None = None

    def create_checkout_session(

        self,

        *,

        payment_id: str,

        order_id: str,

        amount,

        currency: str,

        ui_mode: StripeUIMode,

        description: str | None = None,

        return_url: str | None = None,

        customer_email: str | None = None,

    ) -> StripeSessionResult:

        self.created_modes.append(ui_mode.value)

        return StripeSessionResult(

            session_id=f"cs_test_{payment_id[:8]}",

            client_secret=f"cs_test_{payment_id[:8]}_secret_xyz",

            ui_mode=ui_mode.value,

            payment_intent_id=f"pi_test_{payment_id[:8]}",

            status="open",

        )

    def construct_webhook_event(self, *, payload: bytes, signature_header: str | None) -> dict:

        if self.next_webhook_event is not None:

            return self.next_webhook_event

        return super().construct_webhook_event(payload=payload, signature_header=signature_header)

@pytest_asyncio.fixture()

async def test_settings() -> Settings:

    return Settings(

        app_env="test",

        database_url="sqlite+aiosqlite:///:memory:",

        bakong_api_token="initial_bakong_token",

        bakong_registered_email="merchant@example.com",

        bakong_account_id="istad_shop@aclb",

        bakong_merchant_name="ISTAD Shop",

        bakong_merchant_city="Phnom Penh",

        bakong_min_check_interval_seconds=0,

        stripe_secret_key="sk_test_fake_secret_never_expose",

        stripe_publishable_key="pk_test_public_key",

        stripe_webhook_secret="whsec_test_secret",

        stripe_api_version="2026-03-25.dahlia",

    )

@pytest_asyncio.fixture()

async def db_session() -> AsyncGenerator[AsyncSession, None]:

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)

    async with engine.begin() as conn:

        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with session_factory() as session:

        yield session

    await engine.dispose()

@pytest_asyncio.fixture()

async def fake_stripe(test_settings: Settings) -> FakeStripeClient:

    return FakeStripeClient(settings=test_settings)

@pytest_asyncio.fixture()

async def api_client(

    db_session: AsyncSession,

    test_settings: Settings,

    fake_stripe: FakeStripeClient,

) -> AsyncGenerator[AsyncClient, None]:

    app = create_app()

    bakong = BakongClient(

        settings=test_settings,

        quota_tracker=DailyQuotaTracker(daily_limit=100),

    )

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:

        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    app.dependency_overrides[get_bakong_client] = lambda: bakong

    app.dependency_overrides[get_stripe_client] = lambda: fake_stripe

    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://test") as client:

        yield client
