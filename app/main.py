import asyncio
import logging
import time
from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.api.notifications import router as notifications_router
from app.config import settings
from app.core.metrics import register_metrics
from app.database import Base, engine, get_db
from app.models.notification import Notification  # noqa: F401 - register model metadata
from app.schemas.notification import HealthResponse

logger = logging.getLogger("notification_service")


def _init_db_with_retry(max_attempts: int = 5, delay_seconds: float = 2.0) -> None:
    """Initializes schema with bounded retries for container PostgreSQL startup ordering."""
    for attempt in range(1, max_attempts + 1):
        try:
            Base.metadata.create_all(bind=engine)
            return
        except OperationalError as exc:
            if attempt == max_attempts:
                logger.error("Database initialization failed after %d attempts.", max_attempts)
                raise
            logger.warning(
                "Database not ready (attempt %d/%d): %s. Retrying in %.1fs...",
                attempt,
                max_attempts,
                exc,
                delay_seconds,
            )
            time.sleep(delay_seconds)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.validate_production_requirements()
    await asyncio.to_thread(_init_db_with_retry)
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Independent Customer Notification & Read-State Microservice",
    lifespan=lifespan,
)

if settings.parsed_cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.parsed_cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH"],
        allow_headers=["Content-Type", "X-Internal-Service-Token", "X-Customer-Id"],
    )

app.include_router(notifications_router)
register_metrics(app)


@app.get(
    "/health",
    response_model=HealthResponse,
    tags=["Health"],
    summary="Database-backed readiness and liveness probe",
)
def health_check(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        return HealthResponse(
            status="healthy",
            service=settings.APP_NAME,
            version=settings.APP_VERSION,
            database="connected",
        )
    except Exception:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "unhealthy",
                "service": settings.APP_NAME,
                "version": settings.APP_VERSION,
                "database": "unavailable",
            },
        )
