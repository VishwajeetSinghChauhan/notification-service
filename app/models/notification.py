import enum
from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Identity,
    Index,
    Integer,
    String,
    Text,
    false,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class NotificationType(str, enum.Enum):
    ORDER_CONFIRMATION = "ORDER_CONFIRMATION"
    SHIPPING_UPDATE = "SHIPPING_UPDATE"
    PAYMENT_RECEIPT = "PAYMENT_RECEIPT"
    ACCOUNT_ALERT = "ACCOUNT_ALERT"
    PROMOTION = "PROMOTION"
    SYSTEM = "SYSTEM"


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint("customer_id >= 1", name="ck_notifications_customer_id_positive"),
        Index("ix_notifications_customer_read_created", "customer_id", "is_read", "created_at"),
    )

    id: Mapped[int] = mapped_column(
        Integer, Identity(always=False), primary_key=True
    )
    customer_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    notification_type: Mapped[str] = mapped_column(
        String(32),
        default=NotificationType.SYSTEM.value,
        server_default=NotificationType.SYSTEM.value,
        nullable=False,
    )
    is_read: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )
    read_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        nullable=False,
    )
