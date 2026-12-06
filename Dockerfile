# Stage 1: Build isolated virtual environment with dependencies
FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /build

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Stage 2: Minimal non-root runtime image compatible with Kubernetes runAsUser=1000
FROM python:3.12-slim AS runtime

ENV APP_ENV=production \
    HOST=0.0.0.0 \
    PORT=8000 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH"

WORKDIR /app

# Create dedicated non-root user & group matching Kubernetes pod securityContext (UID/GID 1000)
RUN addgroup --gid 1000 appgroup && \
    adduser --uid 1000 --gid 1000 --disabled-password --gecos "" --no-create-home appuser

# Copy pre-built virtualenv and application source
COPY --from=builder /opt/venv /opt/venv
COPY --chown=1000:1000 app ./app

USER 1000:1000

EXPOSE 8000

STOPSIGNAL SIGTERM

# Execute Python directly as PID 1 for clean SIGTERM propagation
CMD ["python", "-m", "app"]
