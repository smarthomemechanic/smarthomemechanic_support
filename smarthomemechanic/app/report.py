"""Build the usage report. docs/telemetry-api.md describes it, DOCS.md explains it to users."""

import http.client
import json
import logging
import re
import urllib.error
import urllib.request
from collections import Counter

import websocket

SCHEMA = 2
TIMEOUT = 30
GITHUB = "https://github.com"

FAILED_STATES = {"setup_error", "setup_retry", "migration_error", "failed_unload"}
DATABASES = {"sqlite", "mysql", "postgresql"}
# The name in repository.yaml.
OWN_REPOSITORY = "Smart Home Mechanic"
# Devices of the hassio integration that have updates but aren't apps.
SYSTEM_DEVICES = {"core", "OS", "supervisor"}

DOMAIN = re.compile(r"[a-z0-9_]{1,64}")
SLUG = re.compile(r"[A-Za-z0-9_.-]{1,64}")
REPOSITORY = re.compile(r"(?!.{141})[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")

LEVELS = {"WARNING": "warning", "ERROR": "error", "CRITICAL": "critical"}
LOGGER = re.compile(r"(?:homeassistant\.components|custom_components)\.([^.]+)(?:\..*)?")
# A place in Home Assistant's own code or in an integration. Other files, such as
# the user's Python scripts, can have private names.
SOURCE = re.compile(
    r"(?:(?:custom_)?components/(?P<integration>[a-z0-9_]+)/|(?:auth|helpers|util)/)"
    r"(?:[a-z0-9_]+/){0,5}[a-z0-9_]+\.py"
    r"|(?:bootstrap|config|config_entries|core|data_entry_flow|loader|requirements|setup)\.py"
)
EXCEPTION = re.compile(r"(?:(?P<module>[A-Za-z0-9_.]+)\.)?(?P<name>[A-Za-z_][A-Za-z0-9_]{0,63})(?::.*)?")

# Home Assistant evaluates this, so the app doesn't receive anything else about the
# entities, such as their names.
ENTITIES_TEMPLATE = """
{%- set ns = namespace(updates=[]) -%}
{%- for s in states.update -%}
  {%- set domain = config_entry_attr(config_entry_id(s.entity_id) or '', 'domain') -%}
  {%- set hassio = domain == 'hassio' -%}
  {%- if hassio or s.state == 'on' -%}
    {%- set ns.updates = ns.updates + [{
      'domain': domain,
      'available': s.state == 'on',
      'installed': s.attributes.installed_version,
      'latest': s.attributes.latest_version,
      'title': s.attributes.title if hassio else none,
      'device': (device_attr(s.entity_id, 'identifiers') or []) | list if hassio else [],
      'repository': device_attr(s.entity_id, 'manufacturer') if hassio else none,
    }] -%}
  {%- endif -%}
{%- endfor -%}
{{ {'domains': states | map(attribute='domain') | list, 'updates': ns.updates} | to_json }}
"""

log = logging.getLogger("telemetry")


class ReportError(Exception):
    """The report could not be built or sent."""


class VersionRetired(ReportError):
    """The server no longer accepts reports from this version of the app."""


def is_retired(err):
    """Tell the server's answer for a retired version from any other error.

    The body is checked too, because something between the app and the server, such
    as a proxy, could also answer with status 410.
    """
    if not isinstance(err, urllib.error.HTTPError) or err.code != 410:
        return False
    try:
        return json.loads(err.read(4096))["error"] == "version_retired"
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError):
        return False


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
        kind = VersionRetired if is_retired(err) else ReportError
        raise kind(f"{url}: {err}") from err


def is_public(repository):
    """Ask GitHub, without a login, whether everyone can see the repository."""
    try:
        opener = urllib.request.build_opener(NoRedirect)
        req = urllib.request.Request(f"{GITHUB}/{repository}", method="HEAD")
        with opener.open(req, timeout=TIMEOUT) as response:
            return response.status == 200
    except urllib.error.HTTPError as err:
        # A renamed repository redirects. A private one is "not found".
        return err.code == 301
    except (OSError, http.client.HTTPException, ValueError):
        return False


def text(value, limit):
    """Return the value as short text without control characters, or None."""
    if value is None:
        return None
    value = "".join(c for c in str(value) if c.isprintable()).strip()
    return value[:limit].strip() or None


def version(value):
    return text(value, 64)


def matching(pattern, value):
    return value if isinstance(value, str) and pattern.fullmatch(value) else None


class HomeAssistant:
    """Access through the Supervisor. It only reads, except for one notification."""

    def __init__(self, supervisor_url, token):
        self.url = supervisor_url
        self.token = token

    def rest(self, path, data=None):
        headers = {"Authorization": f"Bearer {self.token}"}
        if data is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(data).encode()
        body = request(f"{self.url}{path}", headers, data)
        try:
            return json.loads(body)
        except ValueError as err:
            raise ReportError(f"{path}: the answer is not JSON") from err

    def notify(self, message):
        """Show the app's notification, or remove it if there is no message."""
        path = "/core/api/services/persistent_notification"
        notification = {"notification_id": "smarthomemechanic"}
        if message is None:
            self.rest(f"{path}/dismiss", notification)
        else:
            notification |= {"title": "Smart Home Mechanic", "message": message}
            self.rest(f"{path}/create", notification)

    def app_settings(self):
        """Return the switches on this app's own page, and whether it has an update."""
        info = self.rest("/addons/self/info")
        try:
            info = info["data"]
            return {
                "start_on_boot": info["boot"] == "auto",
                "watchdog": info["watchdog"] is True,
                "auto_update": info["auto_update"] is True,
                "show_in_sidebar": info["ingress_panel"] is True,
                "update_available": info["update_available"] is True,
            }
        except (KeyError, TypeError) as err:
            raise ReportError(f"/addons/self/info: unexpected answer, {err!r}") from err

    def commands(self, *types):
        """Run WebSocket commands. Return each answer, or None for a failed command."""
        url = f"{self.url.replace('http', 'ws', 1)}/core/websocket"
        try:
            connection = websocket.create_connection(url, timeout=TIMEOUT)
            try:
                return self._commands(connection, types)
            finally:
                connection.close()
        except (OSError, websocket.WebSocketException, ValueError) as err:
            raise ReportError(f"{url}: {err}") from err

    def _commands(self, connection, types):
        connection.recv()  # auth_required
        connection.send(json.dumps({"type": "auth", "access_token": self.token}))
        if json.loads(connection.recv())["type"] != "auth_ok":
            raise ReportError("Home Assistant refused the connection")
        answers = []
        for number, command in enumerate(types, 1):
            connection.send(json.dumps({"id": number, "type": command}))
            while True:
                message = json.loads(connection.recv())
                if message.get("id") != number:
                    continue
                if message["type"] == "event":
                    answers.append(message["event"])
                elif not message["success"]:
                    answers.append(None)
                elif message["result"] is not None:
                    answers.append(message["result"])
                else:
                    continue  # A subscription. Its first event is the answer.
                break
        return answers


def database(health):
    """Return the database engine. The other system health details are ignored."""
    try:
        engine = health["data"]["recorder"]["info"]["database_engine"]
    except (KeyError, TypeError):
        return None
    return engine if engine in DATABASES else None


def healthy(health):
    """Return the Supervisor's own verdict, or None when it is unknown."""
    try:
        value = health["data"]["hassio"]["info"]["healthy"]
    except (KeyError, TypeError):
        return None
    # An unhealthy system has a description of the failure here instead of True.
    return value is True


def exception_type(traceback):
    """Return the module and the class of the first exception in a traceback.

    The first line that isn't indented is "module.Class: message". Later lines can
    be part of the message, so they are never looked at.
    """
    lines = traceback.splitlines()
    if lines and lines[0] == "Traceback (most recent call last):":
        del lines[0]
    line = next((line for line in lines if not line.startswith(" ")), "")
    found = EXCEPTION.fullmatch(line)
    return (found["module"] or "", found["name"]) if found else ("", None)


def problems(entries, named):
    """Return what failed and where, never a message or a logger name."""
    counts = Counter()
    for entry in entries:
        path, line = entry["source"]
        source = SOURCE.fullmatch(path)
        logger = LOGGER.fullmatch(entry["name"])
        module, exception = exception_type(entry["exception"])
        raised_in = LOGGER.fullmatch(module)
        integrations = [
            logger and logger[1],
            source and source["integration"],
            raised_in and raised_in[1],
        ]
        # A private integration took part in it, so leave out the whole entry.
        if path.startswith("custom_components/") and not source:
            continue
        if any(i and i not in named for i in integrations):
            continue
        integration = integrations[0] or integrations[1]
        if entry["level"] not in LEVELS or not (integration or source):
            continue
        place = f"{path}:{int(line)}" if source and len(path) <= 150 else None
        key = (integration, LEVELS[entry["level"]], exception, place)
        counts[key] += entry["count"]
    return [
        {
            "integration": integration,
            "level": level,
            "exception": exception,
            "source": place,
            "count": min(count, 1_000_000_000),
        }
        for (integration, level, exception, place), count in counts.most_common(100)
    ]


def public_repositories(repositories):
    """Return the installed or added Marketplace repositories that everyone can see."""
    return [
        r
        for r in repositories
        if (r["installed"] or r["custom"])
        and matching(REPOSITORY, r["full_name"])
        and matching(DOMAIN, r["category"])
        and (not r["custom"] or is_public(r["full_name"]))
    ]


def build_report(home_assistant, instance_id):
    """Pick the reported fields one by one. Never pass an API answer through."""
    try:
        return _build_report(home_assistant, instance_id)
    except (KeyError, TypeError, AttributeError, IndexError) as err:
        raise ReportError(f"Unexpected answer from Home Assistant: {err!r}") from err


def _build_report(home_assistant, instance_id):
    app = home_assistant.rest("/addons/self/info")["data"]
    info = home_assistant.rest("/info")["data"]
    config = home_assistant.rest("/core/api/config")
    if config["state"] != "RUNNING":
        raise ReportError("Home Assistant is still starting")
    entries = home_assistant.rest("/core/api/config/config_entries/entry")
    entities = home_assistant.rest(
        "/core/api/template", {"template": ENTITIES_TEMPLATE}
    )
    commands = ["manifest/list", "system_health/info", "system_log/list"]
    # HACS became the Marketplace, a part of Home Assistant, in 2026.12.
    store = next((s for s in ("marketplace", "hacs") if s in config["components"]), None)
    if store:
        commands.append(f"{store}/repositories/list")
    manifests, health, log_entries, *listed = home_assistant.commands(*commands)
    if manifests is None:
        raise ReportError("Home Assistant didn't list its integrations")

    repositories = None
    if listed and listed[0] is not None:
        repositories = public_repositories(listed[0])

    # A custom integration can be private and carry someone's name, so only those
    # from a public repository are reported.
    named = {m["domain"] for m in manifests if m["is_built_in"]} | {
        r["domain"]
        for r in repositories or []
        if r["installed"] and r["category"] == "integration"
    }
    named = {domain for domain in named if matching(DOMAIN, domain)}

    addons, updates = [], []
    # This app knows itself best. Home Assistant lists an old version for a while
    # after an update, and misses the first app of a system until it restarts.
    own = matching(SLUG, app.get("slug"))
    if own and not own.startswith("local_"):
        addons.append(
            {
                "slug": own,
                "name": text(app.get("name"), 100),
                "version": version(app["version"]),
                "repository": OWN_REPOSITORY,
            }
        )
        if app.get("update_available") is True:
            updates.append(
                {
                    "integration": "hassio",
                    "name": text(app.get("name"), 100),
                    "installed": version(app["version"]),
                    "latest": version(app.get("version_latest")),
                }
            )
    for entity in entities["updates"]:
        name = None
        if entity["domain"] == "hassio":
            name = text(entity["title"], 100)
            device = entity["device"][0][1] if entity["device"] else None
            if own and device == own:
                continue
            if device not in SYSTEM_DEVICES:
                if not matching(SLUG, device) or device.startswith("local_"):
                    continue
                source = text(entity["repository"], 100)
                addons.append(
                    {
                        "slug": device,
                        "name": name,
                        "version": version(entity["installed"]),
                        # Without a repository name this is an address.
                        "repository": None if source and "://" in source else source,
                    }
                )
        # Updates of repositories come from the list below.
        if entity["available"] and entity["domain"] in named - {"marketplace", "hacs"}:
            updates.append(
                {
                    "integration": entity["domain"],
                    "name": name,
                    "installed": version(entity["installed"]),
                    "latest": version(entity["latest"]),
                }
            )
    updates += [
        {
            "integration": store,
            "name": r["full_name"],
            "installed": version(r["installed_version"]),
            "latest": version(r["available_version"]),
        }
        for r in repositories or []
        if r["installed"] and r["pending_upgrade"]
    ]

    failed = {
        (e["domain"], e["state"])
        for e in entries
        if e["state"] in FAILED_STATES and e["domain"] in named
    }
    counts = Counter(domain for domain in entities["domains"] if domain in named)
    return {
        "schema": SCHEMA,
        "instance_id": instance_id,
        "app_version": app["version"],
        "homeassistant_version": info["homeassistant"],
        # Home Assistant Container and Core can't run apps.
        "install_type": "os" if info["hassos"] else "supervised",
        "os_version": version(info["hassos"]),
        "supported": info["supported"] is True,
        "healthy": healthy(health),
        "machine": matching(SLUG, info["machine"]),
        "arch": info["arch"],
        "database": database(health),
        # "sensor.mqtt" is a platform of the integration "mqtt", listed separately.
        "integrations": sorted(named.intersection(config["components"]))[:1000],
        "failed_integrations": [
            {"integration": domain, "state": state} for domain, state in sorted(failed)
        ][:200],
        "entity_counts": dict(sorted(counts.items())[:200]),
        "addons": sorted(addons, key=lambda a: a["slug"])[:200],
        "marketplace": None
        if repositories is None
        else [
            {
                "repository": r["full_name"],
                "category": r["category"],
                "custom": r["custom"],
                "installed": version(r["installed_version"]) if r["installed"] else None,
            }
            for r in sorted(repositories, key=lambda r: r["full_name"])
        ][:500],
        "updates": updates[:500],
        "problems": None if log_entries is None else problems(log_entries, named),
    }
