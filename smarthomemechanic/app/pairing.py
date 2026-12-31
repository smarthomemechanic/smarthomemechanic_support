"""Pair this Home Assistant with an account on the website. docs/pairing-api.md describes the requests."""

import http.client
import json
import logging
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from report import TIMEOUT, NoRedirect, ReportError

CLIENT = "home-assistant-app"
SCOPE = "home"
DEVICE_GRANT = "urn:ietf:params:oauth:grant-type:device_code"
HOMES = "/api/pairing/v1/homes"
JSON_API = "application/vnd.api+json"
DAY = 24 * 60 * 60
RETRY = 60 * 60
# Opening the page asks the website again, but not each time it reloads.
CHECK_AGAIN = 30

log = logging.getLogger("pairing")


class PairingError(Exception):
    """The website can't be reached or gave an answer that makes no sense."""


class SignedOut(Exception):
    """The website no longer accepts the saved sign-in."""


class Pairing:
    """The saved sign-in, and the requests that need it.

    "status" is what the page shows: "off", "waiting", "connected" or "disconnecting".
    Never log a token or a device code: people post their logs.
    """

    def __init__(self, data_dir, server, version, stop, home_assistant):
        self.file = Path(data_dir) / "account.json"
        self.server = server
        self.version = version
        self.stop = stop
        self.home_assistant = home_assistant
        self.lock = threading.RLock()
        self.wake = threading.Event()
        self.code = None
        self.message = None
        self.checking = False
        self.checked = -CHECK_AGAIN
        self.account = self.load()

    def load(self):
        try:
            saved = json.loads(self.file.read_text())
            return {
                "home": str(saved["home"]),
                "refresh_token": str(saved["refresh_token"]),
                "leaving": saved["leaving"] is True,
            }
        except FileNotFoundError:
            return None
        except (ValueError, KeyError, TypeError):
            log.warning("The saved connection to the account is damaged. Connect again.")
            return None

    def save(self, account):
        self.account = account
        if account is None:
            self.file.unlink(missing_ok=True)
            return
        temporary = self.file.with_suffix(".tmp")
        temporary.touch(mode=0o600)
        temporary.write_text(json.dumps(account))
        os.replace(temporary, self.file)

    @property
    def status(self):
        account, code = self.account, self.code
        if account:
            return "disconnecting" if account["leaving"] else "connected"
        return "waiting" if code else "off"

    # Requests

    def request(self, method, path, body=None, token=None):
        """Return the status and the decoded JSON of the answer."""
        headers = {"Accept": "application/json", "User-Agent": f"smarthomemechanic/{self.version}"}
        if token:
            headers |= {"Authorization": f"Bearer {token}", "Accept": JSON_API}
            headers |= {"Content-Type": JSON_API} if body else {}
            data = json.dumps(body).encode() if body else None
        else:
            data = urllib.parse.urlencode(body).encode()
        try:
            opener = urllib.request.build_opener(NoRedirect)
            req = urllib.request.Request(self.server + path, data, headers, method=method)
            try:
                with opener.open(req, timeout=TIMEOUT) as response:
                    status, text = response.status, response.read()
            except urllib.error.HTTPError as err:
                with err:
                    status, text = err.code, err.read(65536)
        except (OSError, http.client.HTTPException, ValueError) as err:
            raise PairingError(f"{self.server}{path}: {err}") from err
        try:
            answer = json.loads(text)
        except ValueError:
            answer = None
        if status >= 500 or status == 429:
            raise PairingError(f"{self.server}{path}: status {status}")
        return status, answer if isinstance(answer, dict) else {}

    def sign_in(self):
        """Return a new access token. The refresh token works once, so save the next one first."""
        status, answer = self.request("POST", "/oauth/token", {
            "grant_type": "refresh_token",
            "refresh_token": self.account["refresh_token"],
            "client_id": CLIENT,
        })
        if status in (400, 401) and answer.get("error") in ("invalid_grant", "invalid_request"):
            raise SignedOut
        try:
            token = answer["access_token"]
            self.save(self.account | {"refresh_token": answer["refresh_token"]})
        except KeyError as err:
            raise PairingError(f"Can't sign in to {self.server}: status {status}") from err
        return token

    def settings(self):
        """Return the app's switches on its page in Home Assistant, and whether it has an update."""
        try:
            return self.home_assistant.app_settings()
        except ReportError as err:
            log.warning("Can't read the app's settings: %s", err)
            return {}

    def save_home(self, home, token, create=False, connected=True):
        """Create or update the home. Return the status of the answer."""
        attributes = {"app_version": self.version, "connected": connected}
        if connected:
            attributes |= self.settings()
        data = {"type": "home", "id": home, "attributes": attributes}
        if create:
            data["attributes"]["name"] = "Home"
            return self.request("POST", HOMES, {"data": data}, token)[0]
        return self.request("PATCH", f"{HOMES}/{home}", {"data": data}, token)[0]

    def revoke(self, refresh_token):
        self.request("POST", "/oauth/revoke", {
            "token": refresh_token, "token_type_hint": "refresh_token", "client_id": CLIENT,
        })

    # Connecting

    def connect(self, home):
        """Ask for a code and wait for the user in the background."""
        with self.lock:
            if self.status != "off":
                return
            self.message = None
            try:
                status, answer = self.request(
                    "POST", "/oauth/device_authorization", {"client_id": CLIENT, "scope": SCOPE}
                )
                if status != 200:
                    raise PairingError(f"No code from {self.server}: status {status}")
                code = {
                    "user_code": str(answer["user_code"]),
                    "url": self.own_address(answer["verification_uri"]),
                    "url_complete": self.own_address(answer["verification_uri_complete"]),
                    "expires": time.time() + int(answer["expires_in"]),
                }
                device_code, interval = answer["device_code"], int(answer.get("interval", 5))
            except (PairingError, KeyError, ValueError, TypeError) as err:
                log.warning("Can't connect: %s", err)
                self.message = "unreachable"
                return
            self.code = code
        threading.Thread(
            target=self.wait_for_user, args=(home, code, device_code, interval), daemon=True
        ).start()

    def own_address(self, url):
        """The page links to this address, so it has to be on the website."""
        if not str(url).startswith(self.server + "/"):
            raise PairingError("The code leads to another website")
        return url

    def cancel(self):
        self.code = None

    def wait_for_user(self, home, code, device_code, interval):
        body = {"grant_type": DEVICE_GRANT, "device_code": device_code, "client_id": CLIENT}
        while not self.stop.wait(interval):
            if self.code is not code:
                return
            if time.time() > code["expires"]:
                return self.give_up(code, "expired")
            try:
                status, answer = self.request("POST", "/oauth/token", body)
            except PairingError as err:
                log.warning("Still waiting for the code to be confirmed: %s", err)
                continue
            error = answer.get("error")
            if status == 200:
                return self.finish(home, code, answer)
            if error == "slow_down":
                interval += 5
            elif error != "authorization_pending":
                log.warning("Not connected: %s", error or f"status {status}")
                return self.give_up(code, "denied" if error == "access_denied" else "expired")

    def give_up(self, code, message):
        with self.lock:
            if self.code is code:
                self.message, self.code = message, None

    def finish(self, home, code, answer):
        with self.lock:
            cancelled = self.code is not code
            try:
                refresh_token, token = answer["refresh_token"], answer["access_token"]
                status = None
                if not cancelled:
                    status = self.save_home(home, token, create=True)
                    # It was connected before. Changing it works only when it is in this account.
                    if status == 409:
                        status = self.save_home(home, token)
                if status in (200, 201):
                    self.save({"home": home, "refresh_token": refresh_token, "leaving": False})
                    self.code = None
                    log.info("Connected to an account on %s", self.server)
                    return
                self.revoke(refresh_token)
                log.warning("Not connected: status %s", status)
                self.give_up(code, "taken" if status in (403, 404) else "unreachable")
            except (PairingError, KeyError) as err:
                log.warning("Not connected: %s", err)
                self.give_up(code, "unreachable")

    # Staying connected, and disconnecting

    def disconnect(self):
        """Mark the home as not connected on the website. If that fails, try again later."""
        with self.lock:
            self.code = None
            if self.account:
                self.save(self.account | {"leaving": True})
        self.wake.set()

    def check(self):
        """Ask the website whether the home is still there. The page shows the answer."""
        if self.status == "connected" and time.monotonic() - self.checked > CHECK_AGAIN:
            self.checked = time.monotonic()
            self.checking = True
            self.wake.set()

    def update(self):
        """Tell the website the app's version and settings, or leave. Return whether that worked."""
        with self.lock:
            if not self.account:
                return True
            home, leaving = self.account["home"], self.account["leaving"]
            try:
                token = self.sign_in()
                status = self.save_home(home, token, connected=not leaving)
                if status == 200 and not leaving:
                    return True
                if status == 401:
                    # A new token that doesn't work: the account is blocked or deleted.
                    raise SignedOut
                # 404: the user removed the home on the website.
                if status not in (200, 404):
                    raise PairingError(f"Can't update the home: status {status}")
                self.revoke(self.account["refresh_token"])
            except SignedOut:
                log.warning("The website ended the connection to the account.")
            except PairingError as err:
                log.warning("Trying again in an hour. %s", err)
                return False
            self.message = "left" if leaving else "removed"
            self.save(None)
            log.info("This Home Assistant is no longer connected to an account.")
            return True

    def run(self):
        while not self.stop.is_set():
            self.wake.clear()
            done = self.update()
            self.checking = False
            self.wake.wait(DAY if done else RETRY)

    def close(self):
        self.wake.set()
