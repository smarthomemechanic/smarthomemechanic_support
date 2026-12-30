# Usage report requests

What the [app](../smarthomemechanic/) sends and what the server must answer.

| Version | Address | Sent by |
| --- | --- | --- |
| 1 | `POST /api/telemetry/v1` | App versions before 0.3.0 |
| 2 | `POST /api/telemetry/v2` | App version 0.3.0 and later |

The server must keep accepting version 1, because people update when they want to.

## Version 2

```http
POST /api/telemetry/v2 HTTP/1.1
Host: smarthomemechanic.com
Content-Type: application/json
User-Agent: smarthomemechanic/0.3.0

{
  "schema": 2,
  "instance_id": "5f0c1c1e-8a55-4c0e-9a57-0d8a4d1b7c11",
  "app_version": "0.3.0",
  "homeassistant_version": "2026.12.3",
  "install_type": "os",
  "os_version": "17.0",
  "supported": true,
  "healthy": true,
  "machine": "green",
  "arch": "aarch64",
  "database": "sqlite",
  "integrations": ["automation", "hue", "light", "marketplace", "person"],
  "failed_integrations": [
    {"integration": "hue", "state": "setup_retry"}
  ],
  "entity_counts": {"automation": 14, "light": 23, "person": 2, "script": 5},
  "addons": [
    {"slug": "core_mosquitto", "name": "Mosquitto broker", "version": "6.5.1", "repository": "Official apps"}
  ],
  "marketplace": [
    {"repository": "example/some-theme", "category": "theme", "custom": false, "installed": "1.0.0"},
    {"repository": "example/some-card", "category": "plugin", "custom": true, "installed": null}
  ],
  "updates": [
    {"integration": "hassio", "name": "Home Assistant Core", "installed": "2026.12.3", "latest": "2026.12.4"},
    {"integration": "marketplace", "name": "example/some-theme", "installed": "1.0.0", "latest": "1.1.0"},
    {"integration": "shelly", "name": null, "installed": "1.4.4", "latest": "1.5.0"}
  ],
  "problems": [
    {"integration": "hue", "level": "error", "exception": "TimeoutError", "source": "components/hue/bridge.py:121", "count": 7},
    {"integration": "mqtt", "level": "warning", "exception": null, "source": null, "count": 1}
  ]
}
```

All fields are required, also inside the lists. The server rejects a body with
other fields. A list can be empty, and so can `entity_counts` (`{}`).

Three kinds of values are used below:

- **domain**: 1 to 64 characters from `a-z 0-9 _`
- **version**: string or null, 1 to 64 characters, no control characters
- **name**: 1 to 100 characters, no control characters

| Field | Type | Rule |
| --- | --- | --- |
| `schema` | integer | `2` |
| `instance_id` | string | Random UUID version 4, lower case with dashes |
| `app_version` | string | 1 to 32 characters from `A-Z a-z 0-9 . + -` |
| `homeassistant_version` | string | 1 to 32 characters from `A-Z a-z 0-9 . + -` |
| `install_type` | string | `os` or `supervised`. Other installations can't run apps |
| `os_version` | version | Version of Home Assistant OS. Null for `supervised` |
| `supported` | boolean | Whether Home Assistant supports this installation |
| `healthy` | boolean or null | Whether the Supervisor finds the system healthy. Null when unknown |
| `machine` | string or null | 1 to 64 characters from `A-Z a-z 0-9 _ . -`, such as `green`, `raspberrypi4-64` or `generic-x86-64` |
| `arch` | string | 1 to 64 characters from `A-Z a-z 0-9 _ . -`, such as `aarch64` or `amd64` |
| `database` | string or null | `sqlite`, `mysql` (also MariaDB) or `postgresql`. Null when unknown |
| `integrations` | list of domains | Up to 1000, sorted, no duplicates |
| `failed_integrations` | list | Up to 200, sorted, no duplicates |
| `failed_integrations[].integration` | domain | |
| `failed_integrations[].state` | string | `setup_error`, `setup_retry`, `migration_error` or `failed_unload` |
| `entity_counts` | object | Up to 200 keys. The key is a domain, the value an integer from 1 to 1000000 |
| `addons` | list | Up to 200, one for each `slug` |
| `addons[].slug` | string | 1 to 64 characters from `A-Z a-z 0-9 _ . -` |
| `addons[].name` | name or null | |
| `addons[].version` | version | |
| `addons[].repository` | name or null | Name of the app repository it comes from |
| `marketplace` | list or null | Up to 500. Null when the Marketplace isn't set up or can't be read |
| `marketplace[].repository` | string | GitHub `owner/name`, up to 140 characters from `A-Z a-z 0-9 _ . - /` |
| `marketplace[].category` | domain | Kind of project, such as `integration`, `plugin` (a dashboard card) or `theme` |
| `marketplace[].custom` | boolean | True when the user added the repository, false when the Marketplace offers it to everyone |
| `marketplace[].installed` | version | Null when the repository was added but nothing from it is installed |
| `updates` | list | Up to 500. Two devices of the same kind can give two equal entries |
| `updates[].integration` | domain | |
| `updates[].name` | string or null | 1 to 140 characters, no control characters |
| `updates[].installed` | version | |
| `updates[].latest` | version | |
| `problems` | list or null | Up to 100, most frequent first. Null when the log can't be read |
| `problems[].integration` | domain or null | Null for Home Assistant's own core |
| `problems[].level` | string | `warning`, `error` or `critical` |
| `problems[].exception` | string or null | Class name, 1 to 64 characters from `A-Z a-z 0-9 _` |
| `problems[].source` | string or null | File and line, up to 170 characters from `a-z 0-9 _ / . :` |
| `problems[].count` | integer | 1 to 1000000000 |

Lengths count Unicode characters, not bytes. Names and versions come from other
people's software, so escape them wherever they are shown.

- `integrations` are the loaded integrations, including built-in ones such as `http`.
- `entity_counts` holds the number of automations (`automation`), scripts (`script`)
  and people (`person`). A missing key means there are none.
- `updates` are the updates that Home Assistant offers. `name` is set only for
  `hassio` (Home Assistant Core, Operating System, Supervisor and apps), and for
  `marketplace` and `hacs` (the GitHub repository).
- `marketplace` comes from Home Assistant's Marketplace, or from HACS before Home
  Assistant 2026.12.
- `problems` are the warnings and errors that Home Assistant holds in its log
  overview: by default the latest 50 different ones since it started. The counts
  start again with Home Assistant, so don't add them up over days.

The app leaves out what could identify someone:

- Names that users give to devices, entities and integration entries. The `name`
  of an update is null where it could be one.
- Apps from the user's own `local` folder.
- Marketplace repositories that aren't public on GitHub.
- Custom integrations that didn't come from a public Marketplace repository, everywhere
  in the report.
- The text of log messages, the names of loggers, and files that aren't part of
  Home Assistant or a public integration.

## Version 1

```http
POST /api/telemetry/v1 HTTP/1.1
Host: smarthomemechanic.com
Content-Type: application/json
User-Agent: smarthomemechanic/0.1.0

{
  "schema": 1,
  "instance_id": "5f0c1c1e-8a55-4c0e-9a57-0d8a4d1b7c11",
  "app_version": "0.1.0",
  "homeassistant_version": "2026.12.3",
  "integration_count": 87
}
```

All fields are required. The server rejects a body with other fields.

| Field | Type | Rule |
| --- | --- | --- |
| `schema` | integer | `1` |
| `instance_id`, `app_version`, `homeassistant_version` | string | Like in version 2 |
| `integration_count` | integer | 0 to 10000 |

## Answers

The app ignores the body of the answer, except with `410`.

| Status | When |
| --- | --- |
| `204` | The report is stored. The app sends the next one in 24 hours, or when it is restarted |
| `400` | The body is not valid |
| `413` | The body is over 4 KB (version 1) or 256 KB (version 2) |
| `410` | The server no longer accepts this version of the report. See below |
| `429` | Too many requests |

After anything other than 2xx or a `410` for a retired version, the app tries again after 1 minute, then doubles
the wait up to an hour. It doesn't follow redirects, so the address must answer
directly.

### Retired versions

When a version is retired, its address answers every request like this, whatever the
body is. It stores nothing.

```http
HTTP/1.1 410 Gone
Content-Type: application/json

{
  "error": "version_retired",
  "message": "This version of the report is no longer accepted. Update the Smart Home Mechanic app."
}
```

The app looks at the status and at `error`, which must be exactly
`version_retired`. `message` is for people and can change.

| App version | What it does |
| --- | --- |
| 0.3.0 and later | Stops sending, writes an error to its log and shows a notification in Home Assistant that the app must be updated. The notification comes back every day. After an update the app sends again and removes the notification. A restart without an update sends one more report, so it also recovers if a version was retired by mistake |
| Before 0.3.0 | Doesn't know this answer. It keeps trying, at most once an hour, and writes a warning to its log. The user sees nothing else |

## Rules for the server

- The request has no key or login, because the app's code is public. Anyone can
  send a made-up report, so limit the request rate and treat the numbers as estimates.
- The same `instance_id` can report more than once a day, because the app also
  reports when it starts, at most every 5 minutes. The newest report replaces the
  earlier ones of that day. Count distinct IDs, not requests.
- When someone updates the app, their `instance_id` stays the same and moves from
  version 1 to version 2.
- Don't store the sender's IP address with a report. A rate limiter may keep it briefly.
- It must be possible to delete every report of one `instance_id`, including its
  lists, because the app's documentation offers that to users.

## Changing the format

Add or change a field only with a new `schema` number and a new address
(`/api/telemetry/v3`), and update the table in the app's
[documentation](../smarthomemechanic/DOCS.md) in the same change. Release the app
only after the live server accepts the new version.

Older versions stay available next to the new one while people update. Retire one
only when hardly anyone uses it.
