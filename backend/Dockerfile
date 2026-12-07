FROM python:3.12-slim-bookworm

RUN apt-get update \
    && apt-get install -y --no-install-recommends libglib2.0-0 libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 --shell /usr/sbin/nologin appuser

WORKDIR /opt/virtual-try-on/backend
COPY backend/pyproject.toml ./
COPY backend/app ./app
RUN pip install --no-cache-dir . \
    && mkdir -p /opt/virtual-try-on/storage /opt/virtual-try-on/assets \
    && chown -R appuser:appuser /opt/virtual-try-on

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    ALLOW_PAID_INFERENCE=false \
    TRYON_BUDGET_USD=0 \
    TRYON_PROVIDER=none \
    STORAGE_DIR=/opt/virtual-try-on/storage \
    ASSETS_DIR=/opt/virtual-try-on/assets

USER appuser
EXPOSE 8765
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8765"]
