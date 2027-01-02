"""Run the app's code against a fake Supervisor and a fake report server."""

import base64
import hashlib
import json
import struct
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "smarthomemechanic" / "app"))
import report  # noqa: E402
import telemetry  # noqa: E402

# "secret" marks everything in the fake answers that must never be sent.
SECRETS = ["secret", "50.08"]


def update(domain, state="on", **values):
    empty = {"title": None, "device": [], "repository": None}
    versions = {"installed": "1.0", "latest": "1.1"}
    return {"domain": domain, "available": state == "on"} | empty | versions | values


def repository(name, **values):
    return {
        "full_name": name,
        "category": "integration",
        "domain": name.split("/")[1],
        "custom": False,
        "installed": True,
        "installed_version": "1.0",
        "available_version": "1.0",
        "pending_upgrade": False,
        "local_path": "/config/secret",
    } | values


def logged(name, path, exception="", level="ERROR", count=1):
    return {
        "name": name,
        "message": ["secret message"],
        "level": level,
        "source": [path, 12],
        "exception": exception,
        "count": count,
    }


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, body=None, **headers):
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def do_HEAD(self):
        self.send_response(self.server.github.get(self.path, 404))
        self.end_headers()

    def frame(self, message):
        data = json.dumps(message).encode()
        self.wfile.write(b"\x81\x7f" + struct.pack(">Q", len(data)) + data)

    def read_frame(self):
        """Return the message in a short, masked client frame. None when it closes."""
        first, size = self.rfile.read(2)
        size &= 127
        if size == 126:
            [size] = struct.unpack(">H", self.rfile.read(2))
        mask = self.rfile.read(4)
        data = bytes(b ^ mask[i % 4] for i, b in enumerate(self.rfile.read(size)))
        return json.loads(data) if first == 0x81 else None

    def websocket(self):
        key = self.headers["Sec-WebSocket-Key"] + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
        self.send_response(101)
        self.send_header("Upgrade", "websocket")
        self.send_header("Connection", "Upgrade")
        accept = base64.b64encode(hashlib.sha1(key.encode()).digest()).decode()
        self.send_header("Sec-WebSocket-Accept", accept)
        self.end_headers()
        self.close_connection = True
        self.frame({"type": "auth_required"})
        if self.read_frame() != {"type": "auth", "access_token": "token"}:
            return self.frame({"type": "auth_invalid"})
        self.frame({"type": "auth_ok"})
        while command := self.read_frame():
            answer = self.server.commands.get(command["type"])
            result = {"id": command["id"], "type": "result", "success": answer is not None}
            if command["type"] == "system_health/info":
                self.frame(result | {"result": None})
                self.frame({"id": command["id"], "type": "event", "event": answer})
            else:
                self.frame(result | {"result": answer})

    def do_GET(self):
        if self.path == "/core/websocket":
            return self.websocket()
        if self.headers["Authorization"] != "Bearer token":
            return self.reply(401)
        return self.reply(200, self.server.answers[self.path])

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        if self.path == "/core/api/template":
            return self.do_GET()
        if self.path.startswith("/core/api/services/"):
            self.server.services.append((self.path[19:], json.loads(body)))
            return self.reply(self.server.services_status, [])
        self.server.received.append((self.path, dict(self.headers), json.loads(body)))
        status = self.server.statuses.pop(0) if self.server.statuses else 204
        if status == 302:
            return self.reply(302, Location="/elsewhere")
        if status == 410:
            return self.reply(410, self.server.gone)
        return self.reply(status)


class TelemetryTest(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        self.server.received = []
        self.server.statuses = []
        self.server.github = {}
        self.server.gone = {"error": "version_retired", "message": "secret"}
        self.server.services = []
        self.server.services_status = 200
        self.config = {
            "state": "RUNNING",
            "location_name": "secret home",
            "latitude": 50.08,
            "time_zone": "secret/zone",
            "components": ["mqtt", "sensor", "sensor.mqtt", "http"],
        }
        self.server.answers = {
            "/addons/self/info": {"data": {"version": "0.1.0"}},
            "/info": {
                "data": {
                    "homeassistant": "2026.12.3",
                    "hassos": "17.0",
                    "supported": True,
                    "machine": "green",
                    "arch": "aarch64",
                    "hostname": "secret-host",
                    "machine_id": "secret-id",
                }
            },
            "/core/api/config": self.config,
            "/core/api/config/config_entries/entry": [
                {"domain": "mqtt", "state": "loaded", "title": "secret title"}
            ],
            "/core/api/template": {"domains": [], "updates": []},
        }
        self.server.commands = {
            "manifest/list": [
                {"domain": d, "is_built_in": True}
                for d in ("hassio", "http", "marketplace", "mqtt", "sensor")
            ],
            "system_health/info": {
                "type": "initial",
                "data": {
                    "recorder": {"info": {"database_engine": "sqlite"}},
                    "hassio": {"info": {"healthy": True}},
                },
            },
            "system_log/list": [],
        }
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        github = unittest.mock.patch.object(report, "GITHUB", self.url)
        github.start()
        self.addCleanup(github.stop)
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
        return self.run_app(rounds, telemetry=True, endpoint=f"{self.url}/v2")

    def state(self):
        return json.loads((self.data / "state.json").read_text())

    def test_off_sends_nothing_and_shows_the_report(self):
        output = self.run_app(telemetry=False, endpoint=f"{self.url}/v2")
        self.assertEqual(self.server.received, [])
        self.assertIn('"database": "sqlite"', output)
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
        self.run_app(endpoint=f"{self.url}/v2")
        self.assertEqual(self.server.received, [])

    def test_default_server(self):
        self.assertEqual(
            telemetry.ENDPOINT, "https://smarthomemechanic.com/api/telemetry/v2"
        )
        default = f"{self.url}/default"
        with unittest.mock.patch.object(telemetry, "ENDPOINT", default):
            self.run_app(telemetry=True)
            (self.data / "state.json").unlink()
            self.run_app(telemetry=True, endpoint="")
        self.assertEqual([r[0] for r in self.server.received], ["/default"] * 2)

    def test_report_holds_only_the_documented_fields(self):
        self.on()
        [(path, headers, sent)] = self.server.received
        self.assertEqual(path, "/v2")
        instance_id = self.state()["instance_id"]
        self.assertEqual(
            sent,
            {
                "schema": 2,
                "instance_id": instance_id,
                "app_version": "0.1.0",
                "homeassistant_version": "2026.12.3",
                "install_type": "os",
                "os_version": "17.0",
                "supported": True,
                "healthy": True,
                "machine": "green",
                "arch": "aarch64",
                "database": "sqlite",
                "integrations": ["http", "mqtt", "sensor"],
                "failed_integrations": [],
                "entity_counts": {},
                "addons": [],
                "marketplace": None,
                "updates": [],
                "problems": [],
            },
        )
        self.assertNotIn("Authorization", headers)
        self.assertNotIn("secret", json.dumps(headers))

    def sent(self):
        """Send a report and return it. It must not have anything secret in it."""
        self.on()
        [(_, _, sent)] = self.server.received
        for secret in SECRETS:
            self.assertNotIn(secret, json.dumps(sent))
        return sent

    def entities(self, *updates, domains=()):
        self.server.answers["/core/api/template"] = {
            "domains": list(domains),
            "updates": list(updates),
        }

    def test_private_integrations_are_not_named(self):
        self.config["components"] += ["secret_one", "secret_one.light"]
        self.server.commands["manifest/list"].append(
            {"domain": "secret_one", "is_built_in": False}
        )
        self.server.answers["/core/api/config/config_entries/entry"] += [
            {"domain": "secret_one", "state": "setup_error", "title": "secret"},
            {"domain": "secret_gone", "state": "setup_error", "title": "secret"},
            {"domain": "mqtt", "state": "setup_retry", "title": "secret"},
        ]
        self.entities(update("secret_one"), domains=["sensor", "secret_one", "sensor"])
        sent = self.sent()
        self.assertEqual(sent["integrations"], ["http", "mqtt", "sensor"])
        self.assertEqual(
            sent["failed_integrations"], [{"integration": "mqtt", "state": "setup_retry"}]
        )
        self.assertEqual(sent["entity_counts"], {"sensor": 2})
        self.assertEqual(sent["updates"], [])

    def test_addons_and_updates(self):
        def app(slug, title, repository, **values):
            device = [["hassio", slug]]
            return update(
                "hassio", title=title, device=device, repository=repository, **values
            )

        self.entities(
            app("core", "Home Assistant Core", "Home Assistant"),
            app("core_mosquitto", "Mosquitto broker", "Official apps", state="off"),
            app("a0d7b954_x", "X\n\x1b" + "x" * 200, "https://secret:pw@host/x"),
            app("local_secret", "secret", "Local apps"),
            update("mqtt", title="secret", installed=None),
            update(None),
        )
        sent = self.sent()
        name = "X" + "x" * 99
        self.assertEqual(
            sent["addons"],
            [
                {
                    "slug": "a0d7b954_x",
                    "name": name,
                    "version": "1.0",
                    "repository": None,
                },
                {
                    "slug": "core_mosquitto",
                    "name": "Mosquitto broker",
                    "version": "1.0",
                    "repository": "Official apps",
                },
            ],
        )
        self.assertEqual(
            [tuple(u.values()) for u in sent["updates"]],
            [
                ("hassio", "Home Assistant Core", "1.0", "1.1"),
                ("hassio", name, "1.0", "1.1"),
                ("mqtt", None, None, "1.1"),
            ],
        )

    def test_describes_itself_without_home_assistant(self):
        def again():
            self.server.received.clear()
            (self.data / "state.json").unlink(missing_ok=True)
            return self.sent()

        itself = {"slug": "b8ab9886_smarthomemechanic", "name": "Smart Home Mechanic", "version": "0.5.5"}
        info = itself | {"repository": "b8ab9886", "version_latest": "0.5.5", "update_available": False}
        listed = itself | {"repository": "Smart Home Mechanic"}
        self.server.answers["/addons/self/info"] = {"data": info}
        self.assertEqual(again()["addons"], [listed])

        # Home Assistant hasn't noticed the update to this version yet.
        self.entities(update(
            "hassio", title=itself["name"], device=[["hassio", itself["slug"]]],
            repository="Smart Home Mechanic", installed="0.5.4", latest="0.5.5",
        ))
        sent = again()
        self.assertEqual((sent["addons"], sent["updates"]), ([listed], []))

        info |= {"version_latest": "0.5.6", "update_available": True}
        self.server.answers["/addons/self/info"] = {"data": info}
        sent = again()
        self.assertEqual(sent["addons"], [listed])
        self.assertEqual(
            [tuple(u.values()) for u in sent["updates"]],
            [("hassio", "Smart Home Mechanic", "0.5.5", "0.5.6")],
        )

        # Installed from the user's own folder.
        self.server.answers["/addons/self/info"] = {"data": info | {"slug": "local_smarthomemechanic"}}
        self.entities()
        sent = again()
        self.assertEqual((sent["addons"], sent["updates"]), ([], []))

    def test_marketplace_and_hacs(self):
        self.server.github = {"/me/public": 200, "/me/renamed": 301}
        repositories = [
            repository("shop/card", category="plugin", pending_upgrade=True),
            repository("shop/not_installed", installed=False),
            repository("me/public", custom=True),
            repository("me/renamed", custom=True, installed=False),
            repository("me/secret", custom=True, pending_upgrade=True),
        ]
        self.server.commands["manifest/list"] += [
            {"domain": domain, "is_built_in": False} for domain in ("public", "secret")
        ]
        self.config["components"] += ["public", "secret"]
        for store in ("marketplace", "hacs"):
            with self.subTest(store):
                self.server.received.clear()
                self.server.commands[f"{store}/repositories/list"] = repositories
                self.config["components"].append(store)
                if (self.data / "state.json").exists():
                    (self.data / "state.json").unlink()
                sent = self.sent()
                self.assertEqual(
                    [tuple(r.values()) for r in sent["marketplace"]],
                    [
                        ("me/public", "integration", True, "1.0"),
                        ("me/renamed", "integration", True, None),
                        ("shop/card", "plugin", False, "1.0"),
                    ],
                )
                self.assertIn("public", sent["integrations"])
                self.assertEqual(
                    [tuple(u.values()) for u in sent["updates"]],
                    [(store, "shop/card", "1.0", "1.0")],
                )
                self.config["components"].remove(store)

    def test_supervised_and_unhealthy(self):
        self.server.answers["/info"]["data"] |= {"hassos": None, "supported": False}
        health = self.server.commands["system_health/info"]["data"]
        health["hassio"]["info"]["healthy"] = {"type": "failed", "error": "Unhealthy"}
        del health["recorder"]
        sent = self.sent()
        self.assertEqual(sent["install_type"], "supervised")
        self.assertIsNone(sent["os_version"])
        self.assertIs(sent["supported"], False)
        self.assertIs(sent["healthy"], False)
        self.assertIsNone(sent["database"])

    def test_marketplace_that_is_not_set_up(self):
        self.config["components"].append("marketplace")
        self.assertIsNone(self.sent()["marketplace"])

    def test_problems_have_no_text(self):
        trace = 'Traceback (most recent call last):\n  File "x.py", line 1\n    secret()\n'
        ha = "homeassistant.components"
        self.server.commands["system_log/list"] = [
            logged(
                f"{ha}.mqtt.secret_logger",
                "components/mqtt/client.py",
                f"{trace}aiomqtt.exceptions.MqttError: secret\nsecret: secret",
                count=3,
            ),
            logged(f"{ha}.mqtt", "components/mqtt/client.py", f"{trace}MqttError"),
            logged(f"{ha}.sensor", "/usr/lib/secret.py", "secret text", "WARNING"),
            logged("homeassistant", "core.py", "TimeoutError"),
            # Left out: the user's own code, or nothing that could be sent.
            logged("custom_components.secret", "core.py"),
            logged(f"{ha}.sensor", "custom_components/secret/x.py"),
            logged(f"{ha}.sensor", "custom_components/Secret-1/x.py"),
            logged(f"{ha}.sensor", "core.py", "custom_components.secret.api.Error: x"),
            logged("secret_library", "python_scripts/secret.py"),
        ]
        self.assertEqual(
            sorted((tuple(p.values()) for p in self.sent()["problems"]), key=str),
            [
                ("mqtt", "error", "MqttError", "components/mqtt/client.py:12", 4),
                ("sensor", "warning", None, None, 1),
                (None, "error", "TimeoutError", "core.py:12", 1),
            ],
        )

    def test_log_that_cannot_be_read(self):
        del self.server.commands["system_log/list"]
        self.assertIsNone(self.sent()["problems"])

    def test_refused_websocket_is_retried(self):
        with unittest.mock.patch.object(Fake, "read_frame", return_value=None):
            output = self.on()
        self.assertEqual(self.server.received, [])
        self.assertIn("refused the connection", output)

    def test_retired_version_stops_and_asks_for_an_update(self):
        self.server.statuses = [410]
        output = self.on(rounds=3)
        self.assertEqual(len(self.server.received), 1)
        self.assertEqual(self.waits[1:], [telemetry.DAY] * 3)
        self.assertIn("ERROR:telemetry:This version of the app is too old", output)
        paths = [path for path, _ in self.server.services]
        self.assertEqual(paths, ["persistent_notification/create"] * 3)
        self.assertIn("update the app", self.server.services[0][1]["message"])
        self.assertNotIn("secret", json.dumps(self.server.services))

        # After an update the server accepts the report again.
        self.server.services.clear()
        self.on()
        self.assertEqual(len(self.server.received), 2)
        [(path, data)] = self.server.services
        self.assertEqual(path, "persistent_notification/dismiss")
        self.assertEqual(data, {"notification_id": "smarthomemechanic"})

    def test_failed_notification_is_tried_again_sooner(self):
        self.server.statuses = [410]
        self.server.services_status = 500
        self.on(rounds=2)
        self.assertEqual(self.waits[1:], [telemetry.RETRY_MAX] * 2)
        self.assertEqual(len(self.server.received), 1)

    def test_other_410_answers_are_ordinary_failures(self):
        for body in (None, [], {}, {"error": "gone"}):
            with self.subTest(body):
                self.server.gone = body
                self.server.statuses = [410]
                self.on(rounds=1)
                self.assertEqual(self.waits[1:], [telemetry.RETRY_FIRST])
        self.assertEqual(self.server.services, [])

    def test_restart_keeps_the_id_and_sends_after_a_few_minutes(self):
        self.on()
        instance_id = self.state()["instance_id"]
        self.on(rounds=0)
        self.assertEqual(len(self.server.received), 1)
        self.assertAlmostEqual(self.waits[0], telemetry.MIN_INTERVAL, delta=60)
        self.assertEqual(self.state()["instance_id"], instance_id)

    def test_restart_later_sends_right_away(self):
        self.on()
        state = self.state() | {"last_sent": time.time() - telemetry.MIN_INTERVAL}
        (self.data / "state.json").write_text(json.dumps(state))
        self.on(rounds=0)
        self.assertEqual(self.waits[0], 0)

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
        self.assertEqual([path for path, _, _ in self.server.received], ["/v2"])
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

    def test_clock_set_back_waits_a_few_minutes(self):
        self.on()
        state = self.state() | {"last_sent": time.time() + 10 * 365 * telemetry.DAY}
        (self.data / "state.json").write_text(json.dumps(state))
        self.on(rounds=0)
        self.assertLessEqual(self.waits[0], telemetry.MIN_INTERVAL)


if __name__ == "__main__":
    unittest.main()
