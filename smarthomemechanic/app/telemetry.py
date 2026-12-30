"""Send a daily usage report, unless the user turned it off. DOCS.md describes the report to users."""

import http.client
import json
import logging
import os
import signal
import threading
import time
import urllib.request
import uuid
from pathlib import Path

# docs/telemetry-api.md describes the request to the server.
ENDPOINT = "https://smarthomemechanic.com/api/telemetry/v1"
SCHEMA = 1
DAY = 24 * 60 * 60
RETRY_FIRST = 60
RETRY_MAX = 60 * 60
TIMEOUT = 30

log = logging.getLogger("telemetry")


class ReportError(Exception):
    """The report could not be built or sent."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse redirects, so a report only goes to the configured server."""

    def redirect_request(self, *args, **kwargs):
        return None


def request(url, headers, data=None):
    """Return the response body, or raise ReportError."""
    try:
        opener = urllib.request.build_opener(NoRedirect)
        req = urllib.request.Request(url, data=data, headers=headers)
        with opener.open(req, timeout=TIMEOUT) as response:
            return response.read()
    except (OSError, http.client.HTTPException, ValueError) as err:
        raise ReportError(f"{url}: {err}") from err


class Telemetry:
    def __init__(self, data_dir, supervisor_url, token):
        self.options_file = Path(data_dir) / "options.json"
        self.state_file = Path(data_dir) / "state.json"
        self.supervisor_url = supervisor_url
        self.token = token
        self.stop = threading.Event()

    def _get(self, path):
        body = request(
            f"{self.supervisor_url}{path}", {"Authorization": f"Bearer {self.token}"}
        )
        try:
            return json.loads(body)
        except ValueError as err:
            raise ReportError(f"{path}: the answer is not JSON") from err

    def build_report(self, instance_id):
        """Pick the reported fields one by one. Never pass an API answer through."""
        try:
            info = self._get("/addons/self/info")["data"]
            versions = self._get("/info")["data"]
            config = self._get("/core/api/config")
            if config["state"] != "RUNNING":
                raise ReportError("Home Assistant is still starting")
            # "sensor.mqtt" is a platform of the integration "mqtt", listed separately.
            integrations = {c for c in config["components"] if "." not in c}
            return {
                "schema": SCHEMA,
                "instance_id": instance_id,
                "app_version": info["version"],
                "homeassistant_version": versions["homeassistant"],
                "integration_count": len(integrations),
            }
        except (KeyError, TypeError) as err:
            raise ReportError(f"Unexpected answer from Home Assistant: {err!r}") from err

    def load_state(self):
        """Return the saved state, or a new one if there is none that can be used."""
        try:
            state = json.loads(self.state_file.read_text())
            return {
                "instance_id": str(uuid.UUID(state["instance_id"])),
                "last_sent": float(state["last_sent"]),
            }
        except FileNotFoundError:
            pass
        except (ValueError, KeyError, TypeError, AttributeError):
            log.warning("The saved state is damaged, creating a new random ID")
        state = {"instance_id": str(uuid.uuid4()), "last_sent": 0.0}
        self.save_state(state)
        return state

    def save_state(self, state):
        temporary = self.state_file.with_suffix(".tmp")
        temporary.write_text(json.dumps(state))
        temporary.replace(self.state_file)

    def preview(self):
        """Log the report without sending it. Return whether that worked."""
        try:
            report = self.build_report("(created when you turn reports on)")
        except ReportError as err:
            log.warning("Can't show the report now: %s", err)
            return False
        log.info("This is what would be sent:\n%s", json.dumps(report, indent=2))
        return True

    def send(self, endpoint, state):
        report = self.build_report(state["instance_id"])
        log.info("Sending to %s:\n%s", endpoint, json.dumps(report, indent=2))
        headers = {
            "Content-Type": "application/json",
            "User-Agent": f"smarthomemechanic/{report['app_version']}",
        }
        request(endpoint, headers, json.dumps(report).encode())
        state["last_sent"] = time.time()
        self.save_state(state)
        log.info("Sent. The next report is due in 24 hours.")

    def run(self):
        options = json.loads(self.options_file.read_text())
        if options.get("telemetry") is not True:
            self.state_file.unlink(missing_ok=True)
            log.info("Usage reports are off. Nothing is sent.")
            # Home Assistant may still be starting, so try until the report shows.
            while not self.preview() and not self.stop.wait(RETRY_FIRST):
                pass
            # Stay up: the Supervisor's watchdog restarts an app that exits.
            self.stop.wait()
            return
        endpoint = options.get("endpoint") or ENDPOINT

        state = self.load_state()
        retry = RETRY_FIRST
        # min(): a clock that was once wrong must not postpone the report for years.
        wait = min(state["last_sent"] + DAY - time.time(), DAY)
        while not self.stop.wait(max(wait, 0)):
            try:
                self.send(endpoint, state)
                wait, retry = DAY, RETRY_FIRST
            except ReportError as err:
                log.warning("Not sent, trying again in %d minutes. %s", retry // 60, err)
                wait, retry = retry, min(retry * 2, RETRY_MAX)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    telemetry = Telemetry("/data", "http://supervisor", os.environ["SUPERVISOR_TOKEN"])
    for number in (signal.SIGTERM, signal.SIGINT):
        signal.signal(number, lambda *_: telemetry.stop.set())
    telemetry.run()


if __name__ == "__main__":
    main()
