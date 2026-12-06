from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator
from app.models.notification import NotificationType


class NotificationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: int = Field(..., ge=1, le=2_147_483_647)
    title: str = Field(..., min_length=2, max_length=150)
    message: str = Field(..., min_length=2, max_length=2000)
    notification_type: NotificationType = NotificationType.SYSTEM

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        clean = value.strip()
        if len(clean) < 2 or len(clean) > 150:
            raise ValueError("Notification title must be 2-150 non-whitespace characters.")
        return clean

    @field_validator("message")
    @classmethod
    def validate_message(cls, value: str) -> str:
        clean = value.strip()
        if len(clean) < 2 or len(clean) > 2000:
            raise ValueError("Notification message must be 2-2000 non-whitespace characters.")
        return clean


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    customer_id: int
    title: str
    message: str
    notification_type: str
    is_read: bool
    read_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class NotificationListResponse(BaseModel):
    customer_id: int
    items: list[NotificationResponse]
    total: int
    unread_count: int
    page: int
    page_size: int
    total_pages: int


class NotificationSummaryResponse(BaseModel):
    customer_id: int
    total_count: int
    unread_count: int
    read_count: int


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    database: str
