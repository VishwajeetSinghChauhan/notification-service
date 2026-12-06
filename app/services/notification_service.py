import math
from datetime import datetime, timezone
from typing import Optional
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.metrics import NOTIFICATIONS_CREATED_TOTAL, NOTIFICATIONS_READ_TOTAL
from app.models.notification import Notification, NotificationType
from app.schemas.notification import NotificationCreate


def create_notification(db: Session, payload: NotificationCreate) -> Notification:
    record = Notification(
        customer_id=payload.customer_id,
        title=payload.title,
        message=payload.message,
        notification_type=payload.notification_type.value,
        is_read=False,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    NOTIFICATIONS_CREATED_TOTAL.labels(notification_type=record.notification_type).inc()
    return record


def list_customer_notifications(
    db: Session,
    *,
    customer_id: int,
    page: int = 1,
    page_size: int = 20,
    unread_only: Optional[bool] = None,
    notification_type: Optional[NotificationType] = None,
) -> tuple[list[Notification], int, int, int]:
    base_query = db.query(Notification).filter(Notification.customer_id == customer_id)
    unread_count = base_query.filter(Notification.is_read.is_(False)).count()

    filtered = base_query
    if unread_only is True:
        filtered = filtered.filter(Notification.is_read.is_(False))
    elif unread_only is False:
        filtered = filtered.filter(Notification.is_read.is_(True))
    if notification_type is not None:
        filtered = filtered.filter(Notification.notification_type == notification_type.value)

    total = filtered.count()
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 0
    items = (
        filtered.order_by(Notification.created_at.desc(), Notification.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return items, total, unread_count, total_pages


def get_customer_notification_summary(
    db: Session,
    *,
    customer_id: int,
) -> tuple[int, int, int]:
    base_query = db.query(Notification).filter(Notification.customer_id == customer_id)
    total_count = base_query.count()
    unread_count = base_query.filter(Notification.is_read.is_(False)).count()
    read_count = total_count - unread_count
    return total_count, unread_count, read_count


def get_notification_by_id(
    db: Session,
    notification_id: int,
    *,
    expected_customer_id: Optional[int] = None,
) -> Notification:
    record = db.query(Notification).filter(Notification.id == notification_id).first()
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Notification with id={notification_id} was not found.",
        )
    if expected_customer_id is not None and record.customer_id != expected_customer_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: notification belongs to a different customer.",
        )
    return record


def mark_notification_read(
    db: Session,
    notification_id: int,
    *,
    expected_customer_id: Optional[int] = None,
) -> Notification:
    record = get_notification_by_id(
        db, notification_id, expected_customer_id=expected_customer_id
    )
    if not record.is_read:
        now = datetime.now(timezone.utc)
        record.is_read = True
        record.read_at = now
        record.updated_at = now
        db.commit()
        db.refresh(record)
        NOTIFICATIONS_READ_TOTAL.inc()
    return record
