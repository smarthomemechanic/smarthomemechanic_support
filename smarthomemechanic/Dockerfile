FROM ghcr.io/home-assistant/base-python:3.14-alpine3.23

RUN pip install --no-cache-dir websocket-client==1.9.2

COPY app /app

ENV PYTHONUNBUFFERED=1
# The base image hides environment variables, SUPERVISOR_TOKEN too, without with-contenv.
CMD ["/usr/bin/with-contenv", "python3", "/app/telemetry.py"]

ARG BUILD_VERSION
ARG BUILD_ARCH
LABEL \
    io.hass.type="app" \
    io.hass.version="${BUILD_VERSION}" \
    io.hass.arch="${BUILD_ARCH}"
