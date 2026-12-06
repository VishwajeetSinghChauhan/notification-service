import pytest
from fastapi.testclient import TestClient

from app.config import Settings, settings
from app.database import get_db
from app.main import app


def test_health_openapi_and_prometheus_metrics(test_db_engine):
    client = TestClient(app)

    r_health = client.get("/health")
    assert r_health.status_code == 200
    assert r_health.json() == {
        "status": "healthy",
        "service": "notification-service",
        "version": "0.1.1",
        "database": "connected",
    }

    r_openapi = client.get("/openapi.json")
    assert r_openapi.status_code == 200
    spec = r_openapi.json()
    assert spec["info"]["title"] == "notification-service"
    assert spec["info"]["version"] == "0.1.1"
    assert "/api/v1/notifications" in spec["paths"]
    assert "/api/v1/customers/{customer_id}/notifications/summary" in spec["paths"]

    r_metrics = client.get("/metrics")
    assert r_metrics.status_code == 200
    body = r_metrics.text
    assert "http_requests_total" in body
    assert "http_request_duration_seconds" in body


def test_health_returns_503_when_database_unavailable():
    def _broken_db():
        class BrokenSession:
            def execute(self, *_args, **_kwargs):
                raise RuntimeError("db down")

        yield BrokenSession()

    prev = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = _broken_db
    try:
        client = TestClient(app)
        res = client.get("/health")
        assert res.status_code == 503
        assert res.json()["status"] == "unhealthy"
        assert res.json()["database"] == "unavailable"
    finally:
        if prev is not None:
            app.dependency_overrides[get_db] = prev
        else:
            app.dependency_overrides.pop(get_db, None)


def test_access_controls_fail_closed_and_reject_unauthorized(test_db_engine, monkeypatch):
    client = TestClient(app)

    # Missing header -> 401
    assert (
        client.post(
            "/api/v1/notifications",
            json={
                "customer_id": 10,
                "title": "Order Confirmed",
                "message": "Your order #101 is confirmed.",
                "notification_type": "ORDER_CONFIRMATION",
            },
        ).status_code
        == 401
    )
    assert client.get("/api/v1/notifications?customer_id=10").status_code == 401
    assert client.get("/api/v1/notifications/1").status_code == 401
    assert client.patch("/api/v1/notifications/1/read").status_code == 401

    # Wrong token -> 401
    assert (
        client.get(
            "/api/v1/notifications?customer_id=10",
            headers={"X-Internal-Service-Token": "wrong-token"},
        ).status_code
        == 401
    )

    # Placeholder / missing server secret -> 500 fail-closed
    monkeypatch.setattr(settings, "INTERNAL_SERVICE_TOKEN", "replace_with_strong_internal_service_token")
    assert (
        client.get(
            "/api/v1/notifications?customer_id=10",
            headers={"X-Internal-Service-Token": "replace_with_strong_internal_service_token"},
        ).status_code
        == 500
    )


def test_notification_crud_customer_listing_read_idempotency_and_persistence(
    test_db_engine, auth_headers
):
    client = TestClient(app)

    # 1. Create two notifications for customer 42 and one for customer 99
    r1 = client.post(
        "/api/v1/notifications",
        headers=auth_headers,
        json={
            "customer_id": 42,
            "title": "  Order #1001 Confirmed  ",
            "message": "  Thank you for placing order #1001.  ",
            "notification_type": "ORDER_CONFIRMATION",
        },
    )
    assert r1.status_code == 201
    n1 = r1.json()
    assert n1["customer_id"] == 42
    assert n1["title"] == "Order #1001 Confirmed"
    assert n1["message"] == "Thank you for placing order #1001."
    assert n1["notification_type"] == "ORDER_CONFIRMATION"
    assert n1["is_read"] is False
    assert n1["read_at"] is None
    assert n1["created_at"]

    r2 = client.post(
        "/api/v1/notifications",
        headers=auth_headers,
        json={
            "customer_id": 42,
            "title": "Package Shipped",
            "message": "Tracking ID TRK-8829 is in transit.",
            "notification_type": "SHIPPING_UPDATE",
        },
    )
    assert r2.status_code == 201
    n2 = r2.json()

    r3 = client.post(
        "/api/v1/notifications",
        headers=auth_headers,
        json={
            "customer_id": 99,
            "title": "Payment Receipt",
            "message": "Payment of INR 499.00 received.",
            "notification_type": "PAYMENT_RECEIPT",
        },
    )
    assert r3.status_code == 201
    n3 = r3.json()

    # 2. List notifications for customer 42 (isolated from customer 99)
    r_list = client.get("/api/v1/notifications?customer_id=42", headers=auth_headers)
    assert r_list.status_code == 200
    lst = r_list.json()
    assert lst["customer_id"] == 42
    assert lst["total"] == 2
    assert lst["unread_count"] == 2
    assert {item["id"] for item in lst["items"]} == {n1["id"], n2["id"]}

    # Customer-scoped path endpoint works identically and supports type filter
    r_cust = client.get(
        "/api/v1/customers/42/notifications?notification_type=SHIPPING_UPDATE",
        headers=auth_headers,
    )
    assert r_cust.status_code == 200
    assert r_cust.json()["total"] == 1
    assert r_cust.json()["items"][0]["id"] == n2["id"]

    # 3. Retrieve individual notification + cross-customer access guard
    assert (
        client.get(f"/api/v1/notifications/{n1['id']}", headers=auth_headers).status_code
        == 200
    )
    assert (
        client.get(
            f"/api/v1/notifications/{n1['id']}",
            headers={**auth_headers, "X-Customer-Id": "99"},
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/notifications/{n1['id']}/read?customer_id=99",
            headers=auth_headers,
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/v1/notifications/{n1['id']}?customer_id=42",
            headers={**auth_headers, "X-Customer-Id": "99"},
        ).status_code
        == 400
    )

    # 4. Mark n1 as read and verify idempotency preserves initial read_at
    r_read1 = client.patch(
        f"/api/v1/notifications/{n1['id']}/read?customer_id=42",
        headers=auth_headers,
    )
    assert r_read1.status_code == 200
    read1_body = r_read1.json()
    assert read1_body["is_read"] is True
    assert read1_body["read_at"] is not None

    r_read2 = client.patch(
        f"/api/v1/notifications/{n1['id']}/read",
        headers=auth_headers,
    )
    assert r_read2.status_code == 200
    assert r_read2.json()["read_at"] == read1_body["read_at"]

    # 5. Unread filter + persistence across a fresh TestClient/DB query
    r_unread = client.get(
        "/api/v1/notifications?customer_id=42&unread_only=true",
        headers=auth_headers,
    )
    assert r_unread.status_code == 200
    assert r_unread.json()["total"] == 1
    assert r_unread.json()["unread_count"] == 1
    assert r_unread.json()["items"][0]["id"] == n2["id"]

    # Verify counters surfaced in /metrics
    metrics_text = client.get("/metrics").text
    assert "notifications_created_total" in metrics_text
    assert "notifications_marked_read_total" in metrics_text

    # Not found returns 404
    assert client.get("/api/v1/notifications/99999", headers=auth_headers).status_code == 404
    assert n3["customer_id"] == 99


def test_input_validation_and_production_guardrails(test_db_engine, auth_headers):
    client = TestClient(app)

    # Missing customer_id on /api/v1/notifications rejected (prevents unscoped dump)
    assert client.get("/api/v1/notifications", headers=auth_headers).status_code == 422

    # Invalid customer_id, whitespace-only title/message, bad enum, extra field -> 422
    assert (
        client.post(
            "/api/v1/notifications",
            headers=auth_headers,
            json={
                "customer_id": 0,
                "title": "Valid Title",
                "message": "Valid Message",
                "notification_type": "SYSTEM",
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/notifications",
            headers=auth_headers,
            json={
                "customer_id": 1,
                "title": "   ",
                "message": "Valid Message",
                "notification_type": "SYSTEM",
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/notifications",
            headers=auth_headers,
            json={
                "customer_id": 1,
                "title": "Valid Title",
                "message": "Valid Message",
                "notification_type": "UNKNOWN_TYPE",
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/notifications",
            headers=auth_headers,
            json={
                "customer_id": 1,
                "title": "Valid Title",
                "message": "Valid Message",
                "notification_type": "SYSTEM",
                "unexpected": "field",
            },
        ).status_code
        == 422
    )

    # Production settings enforce PostgreSQL DATABASE_URL + non-placeholder token
    with pytest.raises(RuntimeError, match="DATABASE_URL is required"):
        Settings(APP_ENV="production", DATABASE_URL=None, INTERNAL_SERVICE_TOKEN="ok_secret").validate_production_requirements()

    with pytest.raises(RuntimeError, match="SQLite is disallowed"):
        Settings(
            APP_ENV="production",
            DATABASE_URL="sqlite:///./data/notification_service.db",
            INTERNAL_SERVICE_TOKEN="ok_secret",
        ).validate_production_requirements()

    with pytest.raises(RuntimeError, match="INTERNAL_SERVICE_TOKEN is required"):
        Settings(
            APP_ENV="production",
            DATABASE_URL="postgresql+psycopg://u:p@db:5432/notification_service_db",
            INTERNAL_SERVICE_TOKEN="replace_with_strong_internal_service_token",
        ).validate_production_requirements()

    prod_ok = Settings(
        APP_ENV="production",
        DATABASE_URL="postgres://u:p@db:5432/notification_service_db",
        INTERNAL_SERVICE_TOKEN="strong_prod_token_value",
    )
    prod_ok.validate_production_requirements()
    assert prod_ok.resolved_database_url.startswith("postgresql+psycopg://")


def test_customer_notification_summary_endpoint(test_db_engine, auth_headers):
    client = TestClient(app)

    # Requires valid internal token and valid customer_id
    assert client.get("/api/v1/customers/1001/notifications/summary").status_code == 401
    assert (
        client.get(
            "/api/v1/customers/1001/notifications/summary",
            headers={"X-Internal-Service-Token": "wrong-token"},
        ).status_code
        == 401
    )
    assert (
        client.get(
            "/api/v1/customers/0/notifications/summary",
            headers=auth_headers,
        ).status_code
        == 422
    )

    # Empty customer returns zero counts cleanly
    empty_res = client.get(
        "/api/v1/customers/1001/notifications/summary",
        headers=auth_headers,
    )
    assert empty_res.status_code == 200
    assert empty_res.json() == {
        "customer_id": 1001,
        "total_count": 0,
        "unread_count": 0,
        "read_count": 0,
    }

    # Create two notifications for customer 1001 and one for customer 2002
    r1 = client.post(
        "/api/v1/notifications",
        headers=auth_headers,
        json={
            "customer_id": 1001,
            "title": "Order Confirmed",
            "message": "Your order #101 is confirmed.",
            "notification_type": "ORDER_CONFIRMATION",
        },
    )
    r2 = client.post(
        "/api/v1/notifications",
        headers=auth_headers,
        json={
            "customer_id": 1001,
            "title": "Shipping Update",
            "message": "Your order #101 shipped.",
            "notification_type": "SHIPPING_UPDATE",
        },
    )
    r_other = client.post(
        "/api/v1/notifications",
        headers=auth_headers,
        json={
            "customer_id": 2002,
            "title": "Other Customer",
            "message": "Isolated notification.",
            "notification_type": "SYSTEM",
        },
    )
    assert r1.status_code == 201 and r2.status_code == 201 and r_other.status_code == 201
    id1 = r1.json()["id"]

    before_read = client.get(
        "/api/v1/customers/1001/notifications/summary",
        headers=auth_headers,
    )
    assert before_read.status_code == 200
    assert before_read.json() == {
        "customer_id": 1001,
        "total_count": 2,
        "unread_count": 2,
        "read_count": 0,
    }

    # Mark first notification read (and verify idempotency)
    assert (
        client.patch(f"/api/v1/notifications/{id1}/read", headers=auth_headers).status_code
        == 200
    )
    assert (
        client.patch(f"/api/v1/notifications/{id1}/read", headers=auth_headers).status_code
        == 200
    )

    after_read = client.get(
        "/api/v1/customers/1001/notifications/summary",
        headers=auth_headers,
    )
    assert after_read.status_code == 200
    assert after_read.json() == {
        "customer_id": 1001,
        "total_count": 2,
        "unread_count": 1,
        "read_count": 1,
    }

    # Customer 2002 counts stay strictly isolated
    other_res = client.get(
        "/api/v1/customers/2002/notifications/summary",
        headers=auth_headers,
    )
    assert other_res.status_code == 200
    assert other_res.json() == {
        "customer_id": 2002,
        "total_count": 1,
        "unread_count": 1,
        "read_count": 0,
    }
