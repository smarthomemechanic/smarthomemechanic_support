FROM ghcr.io/home-assistant/base-python:3.14-alpine3.23

COPY requirements.txt /tmp/
RUN pip install --no-cache-dir -r /tmp/requirements.txt

COPY app /app

ENV PYTHONUNBUFFERED=1
# The base image hides environment variables, SUPERVISOR_TOKEN too, without with-contenv.
CMD ["/usr/bin/with-contenv", "python3", "/app/telemetry.py"]

ARG BUILD_VERSION
ARG BUILD_ARCH
ENV APP_VERSION=${BUILD_VERSION}
LABEL \
    io.hass.type="app" \
    io.hass.version="${BUILD_VERSION}" \
    io.hass.arch="${BUILD_ARCH}"
