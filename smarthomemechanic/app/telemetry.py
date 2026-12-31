"""Send a daily usage report if the user turned it on. DOCS.md describes the report to users."""

import json
import logging
import os
import signal
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit

from page import PageServer
from pairing import Pairing
from report import HomeAssistant, ReportError, VersionRetired, build_report, request

# docs/telemetry-api.md describes the request to the server.
ENDPOINT = "https://smarthomemechanic.com/api/telemetry/v2"
DAY = 24 * 60 * 60
RETRY_FIRST = 60
RETRY_MAX = 60 * 60
# A restart sends a new report, but a restart loop must not flood the server.
MIN_INTERVAL = 5 * 60

UPDATE_NOTICE = (
    "This version of the Smart Home Mechanic app is too old, and "
    "smarthomemechanic.com no longer accepts its reports. Please update the app: "
    "open **Settings** and select its update."
)

log = logging.getLogger("telemetry")


class Telemetry:
    def __init__(self, data_dir, supervisor_url, token):
        self.options_file = Path(data_dir) / "options.json"
        self.state_file = Path(data_dir) / "state.json"
        self.home_assistant = HomeAssistant(supervisor_url, token)
        self.stop = threading.Event()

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
            report = build_report(
                self.home_assistant, "(created when you turn reports on)"
            )
        except ReportError as err:
            log.warning("Can't show the report now: %s", err)
            return False
        log.info("This is what would be sent:\n%s", json.dumps(report, indent=2))
        return True

    def send(self, endpoint, state):
        report = build_report(self.home_assistant, state["instance_id"])
        log.info("Sending to %s:\n%s", endpoint, json.dumps(report, indent=2))
        headers = {
            "Content-Type": "application/json",
            "User-Agent": f"smarthomemechanic/{report['app_version']}",
        }
        request(endpoint, headers, json.dumps(report).encode())
        state["last_sent"] = time.time()
        self.save_state(state)
        log.info("Sent. The next report is due in 24 hours.")

    def notify(self, message):
        """Show or remove the notification. Return whether that worked."""
        try:
            self.home_assistant.notify(message)
        except ReportError as err:
            log.warning("Can't change the notification in Home Assistant: %s", err)
            return False
        return True

    def wait_for_update(self):
        """Send nothing more. Remind the user every day until the app is updated.

        Home Assistant forgets notifications when it restarts.
        """
        log.error(
            "This version of the app is too old. The server no longer accepts its "
            "reports, so nothing more is sent. Update the app."
        )
        while not self.stop.wait(DAY if self.notify(UPDATE_NOTICE) else RETRY_MAX):
            log.error("This version of the app is too old. Update the app.")

    def run(self):
        options = json.loads(self.options_file.read_text())
        if options.get("telemetry") is not True:
            self.state_file.unlink(missing_ok=True)
            log.info(
                "Usage reports are off. Nothing is sent. To turn them on, open the "
                "Configuration tab, turn on Send usage reports, save and restart."
            )
            self.notify(None)
            # Home Assistant may still be starting, so try until the report shows.
            while not self.preview() and not self.stop.wait(RETRY_FIRST):
                pass
            # Stay up: the Supervisor's watchdog restarts an app that exits.
            self.stop.wait()
            return
        endpoint = options.get("endpoint") or ENDPOINT

        state = self.load_state()
        retry = RETRY_FIRST
        # min(): a clock that was once wrong must not postpone the report.
        wait = min(state["last_sent"] + MIN_INTERVAL - time.time(), MIN_INTERVAL)
        while not self.stop.wait(max(wait, 0)):
            try:
                self.send(endpoint, state)
                self.notify(None)
                wait, retry = DAY, RETRY_FIRST
            except VersionRetired:
                self.wait_for_update()
                return
            except ReportError as err:
                log.warning("Not sent, trying again in %d minutes. %s", retry // 60, err)
                wait, retry = retry, min(retry * 2, RETRY_MAX)


def start_pairing(telemetry, version, **page):
    """Serve the app's page and keep the connection to the account. Return both."""
    options = json.loads(telemetry.options_file.read_text())
    reports_on = options.get("telemetry") is True
    server = urlsplit(options.get("endpoint") or ENDPOINT)
    pairing = Pairing(
        telemetry.state_file.parent, f"{server.scheme}://{server.netloc}", version, telemetry.stop,
        telemetry.home_assistant,
    )
    # The random ID is also the ID of the home in the account.
    home = telemetry.load_state()["instance_id"] if reports_on else None
    if pairing.account and pairing.account["home"] != home:
        log.info("Disconnecting from the account: the usage reports it needs have stopped.")
        pairing.disconnect()
    server = PageServer(pairing, home, **page)
    for target in (server.serve_forever, pairing.run):
        threading.Thread(target=target, daemon=True).start()
    return pairing, server


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    telemetry = Telemetry("/data", "http://supervisor", os.environ["SUPERVISOR_TOKEN"])
    for number in (signal.SIGTERM, signal.SIGINT):
        signal.signal(number, lambda *_: telemetry.stop.set())
    start_pairing(telemetry, os.environ.get("APP_VERSION", "unknown"))
    telemetry.run()


if __name__ == "__main__":
    main()
