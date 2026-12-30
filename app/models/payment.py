import enum

import uuid

from datetime import datetime, timezone

from decimal import Decimal

from sqlalchemy import (

    DateTime,

    Enum as SAEnum,

    Index,

    Numeric,

    String,

    Text,

)

from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

def _utcnow() -> datetime:

    return datetime.now(timezone.utc)

class PaymentMethod(str, enum.Enum):

    BAKONG = "BAKONG"

    STRIPE = "STRIPE"

class PaymentStatus(str, enum.Enum):

    PENDING = "PENDING"

    PAID = "PAID"

    FAILED = "FAILED"

    EXPIRED = "EXPIRED"

class StripeUIMode(str, enum.Enum):

    ELEMENTS = "elements"

    EMBEDDED_PAGE = "embedded_page"

    FORM = "form"

class Payment(Base):

    """Stores every Bakong KHQR and Stripe payment attempt."""

    __tablename__ = "payments"

    __table_args__ = (

        Index("ix_payments_order_id", "order_id"),

        Index("ix_payments_status", "status"),

        Index("ix_payments_transaction_ref", "transaction_ref"),

        Index("ix_payments_khqr_md5", "khqr_md5"),

    )

    id: Mapped[str] = mapped_column(

        String(36),

        primary_key=True,

        default=lambda: str(uuid.uuid4()),

    )

    order_id: Mapped[str] = mapped_column(String(64), nullable=False)

    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)

    currency: Mapped[str] = mapped_column(String(3), nullable=False)

    method: Mapped[PaymentMethod] = mapped_column(

        SAEnum(PaymentMethod, name="payment_method", native_enum=False),

        nullable=False,

    )

    status: Mapped[PaymentStatus] = mapped_column(

        SAEnum(PaymentStatus, name="payment_status", native_enum=False),

        nullable=False,

        default=PaymentStatus.PENDING,

    )

    transaction_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)

    description: Mapped[str | None] = mapped_column(String(255), nullable=True)

    bakong_account_id: Mapped[str | None] = mapped_column(String(100), nullable=True)

    khqr_string: Mapped[str | None] = mapped_column(Text, nullable=True)

    khqr_md5: Mapped[str | None] = mapped_column(String(32), nullable=True)

    bakong_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)

    bill_number: Mapped[str | None] = mapped_column(String(64), nullable=True)

    deeplink: Mapped[str | None] = mapped_column(Text, nullable=True)

    last_checked_at: Mapped[datetime | None] = mapped_column(

        DateTime(timezone=True), nullable=True

    )

    stripe_session_id: Mapped[str | None] = mapped_column(String(255), nullable=True)

    stripe_payment_intent_id: Mapped[str | None] = mapped_column(

        String(255), nullable=True

    )

    stripe_client_secret: Mapped[str | None] = mapped_column(Text, nullable=True)

    stripe_ui_mode: Mapped[str | None] = mapped_column(String(32), nullable=True)

    failure_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)

    expires_at: Mapped[datetime | None] = mapped_column(

        DateTime(timezone=True), nullable=True

    )

    paid_at: Mapped[datetime | None] = mapped_column(

        DateTime(timezone=True), nullable=True

    )

    created_at: Mapped[datetime] = mapped_column(

        DateTime(timezone=True), nullable=False, default=_utcnow

    )

    updated_at: Mapped[datetime] = mapped_column(

        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow

    )
