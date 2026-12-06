from typing import Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Path, Query, status
from sqlalchemy.orm import Session

from app.core.security import require_internal_service
from app.database import get_db
from app.models.notification import NotificationType
from app.schemas.notification import (
    NotificationCreate,
    NotificationListResponse,
    NotificationResponse,
    NotificationSummaryResponse,
)
from app.services import notification_service

router = APIRouter(tags=["Notifications"])


def _resolve_customer_scope(
    customer_id_query: Optional[int],
    x_customer_id: Optional[int],
) -> Optional[int]:
    if (
        customer_id_query is not None
        and x_customer_id is not None
        and customer_id_query != x_customer_id
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Conflicting customer_id query parameter and X-Customer-Id header.",
        )
    return customer_id_query if customer_id_query is not None else x_customer_id


@router.post(
    "/api/v1/notifications",
    response_model=NotificationResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_internal_service)],
    summary="Create notification for a customer (internal token required)",
)
def create_notification(
    payload: NotificationCreate,
    db: Session = Depends(get_db),
) -> NotificationResponse:
    record = notification_service.create_notification(db, payload)
    return NotificationResponse.model_validate(record)


@router.get(
    "/api/v1/notifications",
    response_model=NotificationListResponse,
    dependencies=[Depends(require_internal_service)],
    summary="List notifications for a specific customer (internal token required)",
)
def list_notifications(
    customer_id: int = Query(..., ge=1, le=2_147_483_647),
    page: int = Query(default=1, ge=1, le=10_000),
    page_size: int = Query(default=20, ge=1, le=100),
    unread_only: Optional[bool] = Query(default=None),
    notification_type: Optional[NotificationType] = Query(default=None),
    db: Session = Depends(get_db),
) -> NotificationListResponse:
    items, total, unread_count, total_pages = notification_service.list_customer_notifications(
        db=db,
        customer_id=customer_id,
        page=page,
        page_size=page_size,
        unread_only=unread_only,
        notification_type=notification_type,
    )
    return NotificationListResponse(
        customer_id=customer_id,
        items=[NotificationResponse.model_validate(item) for item in items],
        total=total,
        unread_count=unread_count,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get(
    "/api/v1/customers/{customer_id}/notifications",
    response_model=NotificationListResponse,
    dependencies=[Depends(require_internal_service)],
    summary="List notifications scoped by customer path parameter (internal token required)",
)
def list_notifications_by_customer(
    customer_id: int = Path(..., ge=1, le=2_147_483_647),
    page: int = Query(default=1, ge=1, le=10_000),
    page_size: int = Query(default=20, ge=1, le=100),
    unread_only: Optional[bool] = Query(default=None),
    notification_type: Optional[NotificationType] = Query(default=None),
    db: Session = Depends(get_db),
) -> NotificationListResponse:
    items, total, unread_count, total_pages = notification_service.list_customer_notifications(
        db=db,
        customer_id=customer_id,
        page=page,
        page_size=page_size,
        unread_only=unread_only,
        notification_type=notification_type,
    )
    return NotificationListResponse(
        customer_id=customer_id,
        items=[NotificationResponse.model_validate(item) for item in items],
        total=total,
        unread_count=unread_count,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get(
    "/api/v1/customers/{customer_id}/notifications/summary",
    response_model=NotificationSummaryResponse,
    dependencies=[Depends(require_internal_service)],
    summary="Get notification counts summary for a customer (internal token required)",
)
def get_customer_notifications_summary(
    customer_id: int = Path(..., ge=1, le=2_147_483_647),
    db: Session = Depends(get_db),
) -> NotificationSummaryResponse:
    total_count, unread_count, read_count = notification_service.get_customer_notification_summary(
        db=db,
        customer_id=customer_id,
    )
    return NotificationSummaryResponse(
        customer_id=customer_id,
        total_count=total_count,
        unread_count=unread_count,
        read_count=read_count,
    )


@router.get(
    "/api/v1/notifications/{notification_id}",
    response_model=NotificationResponse,
    dependencies=[Depends(require_internal_service)],
    summary="Retrieve single notification (internal token + optional customer scope check)",
)
def get_notification(
    notification_id: int = Path(..., ge=1),
    customer_id: Optional[int] = Query(default=None, ge=1, le=2_147_483_647),
    x_customer_id: Optional[int] = Header(default=None, ge=1, le=2_147_483_647),
    db: Session = Depends(get_db),
) -> NotificationResponse:
    scoped_customer = _resolve_customer_scope(customer_id, x_customer_id)
    record = notification_service.get_notification_by_id(
        db=db,
        notification_id=notification_id,
        expected_customer_id=scoped_customer,
    )
    return NotificationResponse.model_validate(record)


@router.patch(
    "/api/v1/notifications/{notification_id}/read",
    response_model=NotificationResponse,
    dependencies=[Depends(require_internal_service)],
    summary="Mark notification as read idempotently (internal token + optional customer scope check)",
)
def mark_notification_read(
    notification_id: int = Path(..., ge=1),
    customer_id: Optional[int] = Query(default=None, ge=1, le=2_147_483_647),
    x_customer_id: Optional[int] = Header(default=None, ge=1, le=2_147_483_647),
    db: Session = Depends(get_db),
) -> NotificationResponse:
    scoped_customer = _resolve_customer_scope(customer_id, x_customer_id)
    record = notification_service.mark_notification_read(
        db=db,
        notification_id=notification_id,
        expected_customer_id=scoped_customer,
    )
    return NotificationResponse.model_validate(record)
