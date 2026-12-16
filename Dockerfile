FROM redis:7-bookworm AS cache
FROM python:3.12-slim
WORKDIR /app
COPY requirements*.txt .
RUN --mount=type=secret,id=ca_bundle \
    if [ -f /run/secrets/ca_bundle ]; then export PIP_CERT=/run/secrets/ca_bundle; fi; \
    pip install --no-cache-dir -r requirements-dev.txt
COPY --from=cache /usr/local/bin/redis-server /usr/local/bin/redis-server
COPY --chown=10001:10001 . .
USER 10001
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
CMD ["sh","-c","exec python -m uvicorn api:app --host 0.0.0.0 --port ${PORT:-3000} --no-access-log"]
