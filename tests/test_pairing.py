"""Run the pairing and the app's page against a fake website."""

import json
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
import urllib.error
import urllib.parse
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "smarthomemechanic" / "app"))
import telemetry  # noqa: E402

HOMES = "/api/pairing/v1/homes"


class Website(BaseHTTPRequestHandler):
    """Tokens are "access-N" and "refresh-N". Only the newest refresh token works."""

    def log_message(self, *args):
        pass

    def reply(self, status, body=None):
        self.send_response(status)
        self.end_headers()
        self.wfile.write(json.dumps(body).encode() if body else b"")

    def tokens(self):
        site = self.server
        site.count += 1
        return self.reply(200, {
            "access_token": f"access-{site.count}", "refresh_token": f"refresh-{site.count}",
        })

    def handle_request(self):
        site = self.server
        body = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()
        site.requests.append((self.command, self.path))
        if site.down:
            return self.reply(503)
        if self.path == "/oauth/device_authorization":
            return self.reply(200, {
                "device_code": "secret-device", "user_code": "BCDF-GHJK", "interval": 0,
                "expires_in": site.expires_in, "verification_uri": site.link + "/connect",
                "verification_uri_complete": site.link + "/connect?user_code=BCDF-GHJK",
            })
        if self.path == "/oauth/token":
            form = dict(urllib.parse.parse_qsl(body))
            if form["grant_type"] != "refresh_token":
                if site.answer != "allow":
                    return self.reply(400, {"error": site.answer})
                return self.tokens()
            if form["refresh_token"] != f"refresh-{site.count}" or site.signed_out:
                return self.reply(400, {"error": "invalid_grant"})
            return self.tokens()
        if self.path == "/oauth/revoke":
            site.revoked.append(dict(urllib.parse.parse_qsl(body))["token"])
            return self.reply(200)
        if self.headers["Authorization"] != f"Bearer access-{site.count}" or site.blocked:
            return self.reply(401)
        if self.command == "POST":
            data = json.loads(body)["data"]
            if data["id"] in site.homes or data["id"] in site.taken:
                return self.reply(409)
            site.homes[data["id"]] = data["attributes"]
            return self.reply(201, {"data": data})
        home = self.path.removeprefix(HOMES + "/")
        if home in site.taken:
            return self.reply(403)
        if home not in site.homes:
            return self.reply(404)
        if self.command != "PATCH":
            return self.reply(403)
        site.homes[home] |= json.loads(body)["data"]["attributes"]
        return self.reply(200, {"data": {}})

    def do_GET(self):
        # The Supervisor, which has the same address here.
        if self.path != "/addons/self/info" or not self.server.info:
            return self.reply(400)
        return self.reply(200, {"result": "ok", "data": self.server.info})

    do_POST = do_PATCH = do_DELETE = handle_request


class PairingTest(unittest.TestCase):
    def setUp(self):
        site = self.site = ThreadingHTTPServer(("127.0.0.1", 0), Website)
        self.url = site.link = f"http://127.0.0.1:{site.server_port}"
        site.requests, site.revoked, site.homes, site.taken = [], [], {}, set()
        site.count, site.expires_in, site.answer = 0, 1800, "authorization_pending"
        site.info = {}
        site.down = site.signed_out = site.blocked = False
        self.serve(site)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.data = Path(directory.name)
        logs = self.assertLogs(level="INFO")
        self.logs = logs.__enter__()
        self.addCleanup(logs.__exit__, None, None, None)
        telemetry.log.info("start")

    def serve(self, server):
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

    def start(self, on=True, version="0.5.0", clients=("127.0.0.1",)):
        """Start the app, as after a restart."""
        options = {"telemetry": on, "endpoint": f"{self.url}/api/telemetry/v2"}
        (self.data / "options.json").write_text(json.dumps(options))
        app = telemetry.Telemetry(self.data, self.url, "token")
        self.pairing, page = telemetry.start_pairing(app, version, port=0, clients=clients)
        self.page_url = f"http://127.0.0.1:{page.server_port}/"
        self.home = page.home

        def stop():
            app.stop.set()
            self.pairing.close()
            page.shutdown()
            page.server_close()

        self.addCleanup(stop)

    def page(self, action=None):
        data = b"" if action else None
        with urllib.request.urlopen(self.page_url + (action or ""), data, timeout=5) as response:
            return response.read().decode()

    def until(self, condition):
        end = time.time() + 5
        while not condition():
            self.assertLess(time.time(), end, "\n".join(self.logs.output))
            time.sleep(0.01)
        # The status changes just before account.json does, both under this lock.
        with self.pairing.lock:
            pass

    def connected(self):
        self.start()
        self.site.answer = "allow"
        self.page("connect")
        self.until(lambda: self.pairing.status == "connected")

    def saved(self):
        return json.loads((self.data / "account.json").read_text())

    def test_connect(self):
        self.start()
        self.assertIn("including the ones it already sent", self.page())
        page = self.page("connect")
        self.assertIn("BCDF-GHJK", page)
        self.assertIn(f'href="{self.url}/connect?user_code=BCDF-GHJK"', page)
        self.site.answer = "allow"
        self.until(lambda: self.pairing.status == "connected")
        self.assertIn(f'href="{self.url}/my-homes"', self.page())
        self.assertEqual(self.site.homes, {self.home: {"name": "Home", "app_version": "0.5.0", "connected": True}})
        state = json.loads((self.data / "state.json").read_text())
        self.assertEqual(state["instance_id"], self.home)
        self.assertEqual((self.data / "account.json").stat().st_mode & 0o777, 0o600)

    def test_secrets_are_not_logged(self):
        self.connected()
        self.page("disconnect")
        self.until(lambda: self.pairing.status == "off")
        for secret in ("access-", "refresh-", "secret-device"):
            self.assertNotIn(secret, "\n".join(self.logs.output))

    def test_reports_off(self):
        self.start(on=False)
        # The Supervisor uses the app's full name as the host name, with dashes.
        with unittest.mock.patch("socket.gethostname", return_value="a1b2c3d4-smarthomemechanic"):
            page = self.page()
        self.assertIn("Turn on usage reports first", page)
        self.assertIn('href="/config/app/a1b2c3d4_smarthomemechanic/config" target="_top"', page)
        with self.assertRaises(urllib.error.HTTPError):
            self.page("connect")
        self.assertEqual(self.site.requests, [])

    def test_denied_and_expired(self):
        self.start()
        for answer, text in (("access_denied", "You denied"), ("expired_token", "no longer valid")):
            self.site.answer = answer
            self.page("connect")
            self.until(lambda: self.pairing.status == "off")
            self.assertIn(text, self.page())
        self.site.answer, self.site.expires_in = "authorization_pending", -1
        self.page("connect")
        self.until(lambda: self.pairing.status == "off")

    def test_cancel(self):
        self.start()
        self.page("connect")
        self.assertIn("Connect your account", self.page("cancel"))
        self.site.answer = "allow"
        time.sleep(0.1)
        self.assertEqual((self.pairing.status, self.site.homes), ("off", {}))

    def test_website_down(self):
        self.start()
        self.site.down = True
        self.assertIn("answer as expected", self.page("connect"))

    def test_link_to_another_website_is_refused(self):
        self.start()
        self.site.link = "https://example.com"
        self.assertNotIn("example.com", self.page("connect"))
        self.assertEqual(self.pairing.status, "off")

    def test_home_of_another_account(self):
        self.start()
        self.site.taken.add(self.home)
        self.site.answer = "allow"
        self.page("connect")
        self.until(lambda: self.pairing.status == "off")
        self.assertIn("already in another account", self.page())
        self.assertEqual(self.site.revoked, ["refresh-1"])

    def test_home_that_is_still_in_the_account(self):
        self.start()
        self.site.homes[self.home] = {"name": "Cottage", "app_version": "0.4.0"}
        self.site.answer = "allow"
        self.page("connect")
        self.until(lambda: self.pairing.status == "connected")
        self.assertEqual(self.site.homes[self.home], {"name": "Cottage", "app_version": "0.5.0", "connected": True})

    def test_update_after_restart(self):
        self.connected()
        self.start(version="0.6.0")
        self.until(lambda: self.site.homes[self.home]["app_version"] == "0.6.0")
        self.assertEqual(self.pairing.status, "connected")
        self.assertEqual(self.saved()["refresh_token"], f"refresh-{self.site.count}")

    def test_disconnect(self):
        self.connected()
        self.page("disconnect")
        self.until(lambda: self.pairing.status == "off")
        self.assertFalse(self.site.homes[self.home]["connected"])
        self.assertEqual(self.site.revoked, [f"refresh-{self.site.count}"])
        self.assertFalse((self.data / "account.json").exists())
        self.assertIn("no longer connected", self.page())

    def test_connect_the_same_home_again(self):
        self.connected()
        self.site.homes[self.home]["name"] = "Cottage"
        self.page("disconnect")
        self.until(lambda: self.pairing.status == "off")
        self.page("connect")
        self.until(lambda: self.pairing.status == "connected")
        self.assertEqual(
            self.site.homes,
            {self.home: {"name": "Cottage", "app_version": "0.5.0", "connected": True}},
        )

    def test_disconnect_waits_for_the_website(self):
        self.connected()
        home = self.site.homes[self.home]
        self.site.down = True
        self.page("disconnect")
        self.until(lambda: "Trying again" in self.logs.output[-1])
        self.assertIn("Disconnecting", self.page())
        self.assertTrue(self.saved()["leaving"])
        self.site.down = False
        self.start()
        self.until(lambda: self.pairing.status == "off")
        self.assertFalse(home["connected"])

    def test_turning_reports_off_disconnects(self):
        self.connected()
        home = self.site.homes[self.home]
        self.start(on=False)
        self.until(lambda: self.pairing.status == "off")
        self.assertFalse(home["connected"])
        self.assertFalse((self.data / "account.json").exists())

    def test_new_random_id_disconnects_the_old_home(self):
        self.connected()
        home = self.site.homes[self.home]
        (self.data / "state.json").write_text("damaged")
        self.start()
        self.until(lambda: self.pairing.status == "off")
        self.assertFalse(home["connected"])

    def test_removed_on_the_website(self):
        self.connected()
        self.site.homes.clear()
        self.start()
        self.until(lambda: self.pairing.status == "off")
        self.assertIn("was removed", self.page())
        self.assertEqual(self.site.revoked, [f"refresh-{self.site.count}"])

    def test_opening_the_page_notices_a_removed_home(self):
        self.connected()
        self.until(lambda: not self.pairing.checking)
        self.site.homes.clear()
        self.pairing.checked -= 60
        self.page()
        self.until(lambda: self.pairing.status == "off")
        self.assertIn("was removed", self.page())

    def test_settings_of_the_app(self):
        self.site.info = {"boot": "auto", "watchdog": True, "auto_update": False, "ingress_panel": True,
                          "update_available": True}
        self.connected()
        home = self.site.homes[self.home]
        self.assertIs(home["start_on_boot"], True)
        self.assertIs(home["watchdog"], True)
        self.assertIs(home["auto_update"], False)
        self.assertIs(home["show_in_sidebar"], True)
        self.assertIs(home["update_available"], True)
        self.site.info["boot"] = "manual"
        self.pairing.update()
        self.assertIs(home["start_on_boot"], False)

    def test_account_that_no_longer_exists(self):
        self.connected()
        self.site.signed_out = True
        self.start()
        self.until(lambda: self.pairing.status == "off")

    def test_blocked_account_still_gets_tokens_that_do_not_work(self):
        self.connected()
        self.site.blocked = True
        self.start()
        self.until(lambda: self.pairing.status == "off")

    def test_website_down_keeps_the_connection(self):
        self.connected()
        self.site.down = True
        self.start()
        self.until(lambda: "Trying again" in self.logs.output[-1])
        self.assertEqual(self.pairing.status, "connected")

    def test_damaged_file(self):
        (self.data / "account.json").write_text('{"home": 1}')
        self.start()
        self.assertEqual(self.pairing.status, "off")

    def test_only_home_assistant_gets_the_page(self):
        self.start(clients=("172.30.32.2",))
        for action in (None, "connect"):
            with self.assertRaises(urllib.error.HTTPError) as error:
                self.page(action)
            self.assertEqual(error.exception.code, 403)
        self.assertEqual(self.site.requests, [])


if __name__ == "__main__":
    unittest.main()
