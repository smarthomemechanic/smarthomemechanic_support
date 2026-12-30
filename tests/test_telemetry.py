"""Run the app's code against a fake Supervisor and a fake report server."""

import json
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "smarthomemechanic" / "app"))
import telemetry  # noqa: E402

SECRETS = ["My Home", "50.08", "Europe/Prague", "my-hostname", "machine-123", "mqtt"]


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, body=None, **headers):
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def do_GET(self):
        if self.headers["Authorization"] != "Bearer token":
            return self.reply(401)
        return self.reply(200, self.server.answers[self.path])

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self.server.received.append((self.path, dict(self.headers), json.loads(body)))
        status = self.server.statuses.pop(0) if self.server.statuses else 204
        if status == 302:
            return self.reply(302, Location="/elsewhere")
        return self.reply(status)


class TelemetryTest(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        self.server.received = []
        self.server.statuses = []
        self.config = {
            "state": "RUNNING",
            "location_name": "My Home",
            "latitude": 50.08,
            "time_zone": "Europe/Prague",
            "components": ["mqtt", "sensor", "sensor.mqtt", "http"],
        }
        self.server.answers = {
            "/addons/self/info": {"data": {"version": "0.1.0"}},
            "/info": {
                "data": {
                    "homeassistant": "2026.12.3",
                    "hostname": "my-hostname",
                    "machine_id": "machine-123",
                }
            },
            "/core/api/config": self.config,
        }
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.data = Path(directory.name)
        self.waits = []

    def run_app(self, rounds=1, **options):
        """Run the app and stop it after the given number of waits."""
        (self.data / "options.json").write_text(json.dumps(options))
        app = telemetry.Telemetry(self.data, self.url, "token")

        def wait(seconds=None):
            self.waits.append(seconds)
            return len(self.waits) > rounds

        self.waits = []
        app.stop.wait = wait
        with self.assertLogs("telemetry") as logs:
            app.run()
            telemetry.log.info("end")
        return "\n".join(logs.output)

    def on(self, rounds=1):
        return self.run_app(rounds, telemetry=True, endpoint=f"{self.url}/v1")

    def state(self):
        return json.loads((self.data / "state.json").read_text())

    def test_off_sends_nothing_and_shows_the_report(self):
        output = self.run_app(telemetry=False, endpoint=f"{self.url}/v1")
        self.assertEqual(self.server.received, [])
        self.assertIn('"integration_count": 3', output)
        self.assertFalse((self.data / "state.json").exists())

    def test_off_keeps_running(self):
        self.run_app(telemetry=False)
        self.assertEqual(self.waits, [None])

    def test_off_shows_the_report_once_home_assistant_has_started(self):
        self.config["state"] = "STARTING"
        output = self.run_app(rounds=2, telemetry=False)
        self.assertEqual(self.waits[:2], [60, 60])
        self.assertNotIn("would be sent", output)

    def test_missing_option_counts_as_off(self):
        self.run_app(endpoint=f"{self.url}/v1")
        self.assertEqual(self.server.received, [])

    def test_default_server(self):
        self.assertEqual(
            telemetry.ENDPOINT, "https://smarthomemechanic.com/api/telemetry/v1"
        )
        default = f"{self.url}/default"
        with unittest.mock.patch.object(telemetry, "ENDPOINT", default):
            self.run_app(telemetry=True)
            (self.data / "state.json").unlink()
            self.run_app(telemetry=True, endpoint="")
        self.assertEqual([r[0] for r in self.server.received], ["/default"] * 2)

    def test_report_holds_only_the_documented_fields(self):
        self.on()
        [(path, headers, report)] = self.server.received
        self.assertEqual(path, "/v1")
        instance_id = self.state()["instance_id"]
        self.assertEqual(
            report,
            {
                "schema": 1,
                "instance_id": instance_id,
                "app_version": "0.1.0",
                "homeassistant_version": "2026.12.3",
                "integration_count": 3,
            },
        )
        self.assertNotIn("Authorization", headers)
        for secret in SECRETS:
            self.assertNotIn(secret, json.dumps([headers, report]))

    def test_restart_keeps_the_id_and_does_not_send_again(self):
        self.on()
        instance_id = self.state()["instance_id"]
        self.on(rounds=0)
        self.assertEqual(len(self.server.received), 1)
        self.assertAlmostEqual(self.waits[0], telemetry.DAY, delta=60)
        self.assertEqual(self.state()["instance_id"], instance_id)

    def test_sends_every_day(self):
        self.on(rounds=3)
        self.assertEqual(len(self.server.received), 3)
        self.assertEqual(self.waits[1:], [telemetry.DAY] * 3)

    def test_turning_off_forgets_the_id(self):
        self.on()
        old = self.state()["instance_id"]
        self.run_app(telemetry=False)
        self.on()
        self.assertNotEqual(self.state()["instance_id"], old)

    def test_failures_back_off_and_recover(self):
        self.server.statuses = [500] * 8
        self.on(rounds=9)
        self.assertEqual(
            self.waits[1:], [60, 120, 240, 480, 960, 1920, 3600, 3600, telemetry.DAY]
        )

    def test_redirect_is_not_followed(self):
        self.server.statuses = [302]
        output = self.on()
        self.assertEqual([path for path, _, _ in self.server.received], ["/v1"])
        self.assertIn("Not sent", output)

    def test_waits_until_home_assistant_has_started(self):
        self.config["state"] = "STARTING"
        output = self.on()
        self.assertEqual(self.server.received, [])
        self.assertIn("still starting", output)

    def test_damaged_state_gets_a_new_id(self):
        for damaged in ("", "[]", '{"instance_id": 5, "last_sent": 0}'):
            with self.subTest(damaged):
                self.server.received.clear()
                (self.data / "state.json").write_text(damaged)
                self.on()
                self.assertEqual(len(self.server.received), 1)

    def test_clock_set_back_waits_at_most_a_day(self):
        self.on()
        state = self.state() | {"last_sent": time.time() + 10 * 365 * telemetry.DAY}
        (self.data / "state.json").write_text(json.dumps(state))
        self.on(rounds=0)
        self.assertLessEqual(self.waits[0], telemetry.DAY)


if __name__ == "__main__":
    unittest.main()
