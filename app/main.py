"""FastAPI application entrypoint and factory."""

from collections.abc import AsyncGenerator

from contextlib import asynccontextmanager

from fastapi import FastAPI

from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings

from app.core.database import init_db

from app.core.exceptions import register_exception_handlers

from app.core.logging import configure_logging

from app.routers import bakong, health, payments

@asynccontextmanager

async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:

    settings = get_settings()

    configure_logging(debug=settings.debug)

    await init_db()

    yield

def create_app() -> FastAPI:

    settings = get_settings()

    application = FastAPI(

        title=settings.app_name,

        version="1.0.0",

        description=(

            "FastAPI Payment Service supporting Bakong KHQR (pure-Python TLV/CRC-16/MD5 "

            "+ all 10 Open APIs) and Stripe Checkout (embedded_page, form, elements + webhooks)."

        ),

        lifespan=lifespan,

    )

    application.add_middleware(

        CORSMiddleware,

        allow_origins=settings.cors_origins,

        allow_credentials=True,

        allow_methods=["*"],

        allow_headers=["*"],

    )

    register_exception_handlers(application)

    application.include_router(health.router)

    application.include_router(payments.router, prefix=settings.api_prefix)

    application.include_router(bakong.router, prefix=settings.api_prefix)

    @application.get("/", tags=["Root"])

    async def root() -> dict[str, str]:

        return {

            "service": settings.app_name,

            "docs": "/docs",

            "health": "/health",

        }

    return application

app = create_app()
