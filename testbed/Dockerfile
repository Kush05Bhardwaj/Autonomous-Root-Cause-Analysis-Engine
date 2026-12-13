FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml .
COPY testbed/ testbed/
RUN pip install --no-cache-dir fastapi uvicorn httpx prometheus-client \
    opentelemetry-api opentelemetry-sdk opentelemetry-exporter-otlp \
    opentelemetry-instrumentation-fastapi opentelemetry-instrumentation-httpx

EXPOSE 8000
CMD ["uvicorn", "testbed.services.service_app:app", "--host", "0.0.0.0", "--port", "8000"]
