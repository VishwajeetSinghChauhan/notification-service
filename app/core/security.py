import hmac
from typing import Optional
from fastapi import Header, HTTPException, status
from app.config import settings


def require_internal_service(
    x_internal_service_token: Optional[str] = Header(default=None),
) -> None:
    """Enforces constant-time server-side authorization for internal microservice endpoints.

    Fails closed when INTERNAL_SERVICE_TOKEN is missing or left as a placeholder.
    """
    configured = (settings.INTERNAL_SERVICE_TOKEN or "").strip()
    if not configured or "replace_with_" in configured:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal service authorization is not configured.",
        )

    if not x_internal_service_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing internal service credentials.",
        )

    if not hmac.compare_digest(x_internal_service_token.strip(), configured):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid internal service credentials.",
        )
