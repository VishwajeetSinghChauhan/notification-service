import os
from collections.abc import Generator
from pathlib import Path
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

# Configure isolated test environment BEFORE importing app modules
os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("INTERNAL_SERVICE_TOKEN", "test_only_internal_notification_token_12345")

from app.database import Base, get_db
from app.main import app


@pytest.fixture()
def test_db_engine(tmp_path: Path):
    """Creates a disposable temporary SQLite database engine with WAL and FK pragmas."""
    db_file = tmp_path / "test_notification_service.db"
    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False, "timeout": 15.0},
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragmas(dbapi_conn, _conn_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def override_get_db() -> Generator[Session, None, None]:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield engine, TestingSessionLocal
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def test_db_session(test_db_engine) -> Generator[Session, None, None]:
    _engine, TestingSessionLocal = test_db_engine
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def auth_headers() -> dict[str, str]:
    return {"X-Internal-Service-Token": os.environ["INTERNAL_SERVICE_TOKEN"]}
