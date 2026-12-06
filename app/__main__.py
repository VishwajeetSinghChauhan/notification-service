import sys
import uvicorn
from app.config import settings

if __name__ == "__main__":
    # Temporary simulated production startup failure for Phase 7G-2 automatic rollback verification.
    if settings.APP_ENV == "production":
        print(
            "SIMULATED_FAILURE: production startup aborted for Phase 7G-2 rollback test",
            file=sys.stderr,
            flush=True,
        )
        raise SystemExit(1)
    uvicorn.run(
        "app.main:app",
        host=settings.HOST,
        port=settings.PORT,
        log_level="info",
    )
