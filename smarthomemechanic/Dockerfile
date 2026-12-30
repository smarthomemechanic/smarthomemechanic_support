FROM ghcr.io/home-assistant/base-python:3.14-alpine3.23

COPY app /app

ENV PYTHONUNBUFFERED=1
CMD ["python3", "/app/telemetry.py"]

ARG BUILD_VERSION
ARG BUILD_ARCH
LABEL \
    io.hass.type="app" \
    io.hass.version="${BUILD_VERSION}" \
    io.hass.arch="${BUILD_ARCH}"
