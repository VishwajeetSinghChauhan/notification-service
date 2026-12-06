# Notification Service

Independent FastAPI Customer Notification & Read-State Microservice (`v0.1.1`) for the KubeDeploy platform. Designed for generic one-click container deployment to Kubernetes (`kind`) with tunnel-free GitHub Actions CI checks (`test` and `docker-build`), PostgreSQL persistence in production, strict internal token + customer scope enforcement, and Prometheus HTTP metrics.

---

## 1. Architecture & Isolation

- **Autonomous Service:** Listens on `HOST:PORT` (default `0.0.0.0:8000`) with zero dependencies on `user-service`, `product-service`, or the KubeDeploy control-plane database.
- **Database Isolation (`DATABASE_URL`):**
  - `APP_ENV=production` **requires** a PostgreSQL `DATABASE_URL` (`postgresql+psycopg://...`) and a strong `INTERNAL_SERVICE_TOKEN`, failing closed on startup if either is missing or if SQLite is specified.
  - `APP_ENV=development` / `test` allows isolated SQLite (`sqlite:///./data/notification_service.db`) or disposable pytest databases.
- **Non-Root Security:** Multi-stage `python:3.12-slim` image runs as non-root UID/GID `1000` (`appuser:appgroup`), matching Kubernetes `runAsNonRoot: true`, `allowPrivilegeEscalation: false`, and `capabilities.drop: ["ALL"]`.

---

## 2. API Endpoints & Access Policies

| Method | Path | Access | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | Public | Executes `SELECT 1`; returns `200 healthy` or `503 unhealthy`. |
| `GET` | `/metrics` | Public | Prometheus scrape endpoint (`http_requests_total`, `http_request_duration_seconds`, `notifications_*`). |
| `GET` | `/docs` / `/openapi.json` | Public | Interactive Swagger UI and OpenAPI 3.x specification. |
| `POST` | `/api/v1/notifications` | `X-Internal-Service-Token` | Creates a persistent notification (`201`, `401`, `422`). |
| `GET` | `/api/v1/notifications` | `X-Internal-Service-Token` | Lists paginated notifications scoped by required `customer_id` (`unread_only`, `notification_type` filters). |
| `GET` | `/api/v1/customers/{customer_id}/notifications` | `X-Internal-Service-Token` | Path-scoped customer notification listing. |
| `GET` | `/api/v1/customers/{customer_id}/notifications/summary` | `X-Internal-Service-Token` | Returns `total_count`, `unread_count`, and `read_count` summary for a customer. |
| `GET` | `/api/v1/notifications/{notification_id}` | `X-Internal-Service-Token` (+ optional customer scope check) | Retrieves a single notification (`200`, `401`, `403`, `404`). |
| `PATCH` | `/api/v1/notifications/{notification_id}/read` | `X-Internal-Service-Token` (+ optional customer scope check) | Idempotently marks a notification as read (`200`, `401`, `403`, `404`). |

---

## 3. Notification Schema (`notifications`)

- `id` (`Integer`, Identity PK)
- `customer_id` (`Integer`, indexed, `>= 1`)
- `title` (`String(150)`, non-empty)
- `message` (`Text`, non-empty)
- `notification_type` (`ORDER_CONFIRMATION`, `SHIPPING_UPDATE`, `PAYMENT_RECEIPT`, `ACCOUNT_ALERT`, `PROMOTION`, `SYSTEM`)
- `is_read` (`Boolean`, default `false`)
- `read_at` (`TIMESTAMPTZ`, nullable)
- `created_at`, `updated_at` (`TIMESTAMPTZ`)

---

## 4. Environment Configuration

Copy `.env.example` to `.env` for local runs (never commit `.env`):

```env
APP_ENV=development
HOST=0.0.0.0
PORT=8000
DATABASE_URL=sqlite:///./data/notification_service.db
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
INTERNAL_SERVICE_TOKEN=<generate-a-strong-random-token>
```

---

## 5. Local Testing & Docker Build

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest -v -p no:anyio

docker build -t notification-service:0.1.1 .
```
