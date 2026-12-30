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
  "integrations": ["hue", "mqtt", "sun"],
  "addons": [
    {"slug": "core_mosquitto", "name": "Mosquitto broker", "version": "6.5.1"}
  ],
  "updates": [
    {"integration": "hassio", "name": "Home Assistant Core", "installed": "2026.12.3", "latest": "2026.12.4"},
    {"integration": "hacs", "name": "hacs/integration", "installed": "2.0.5", "latest": "2.0.6"},
    {"integration": "shelly", "name": null, "installed": "1.4.4", "latest": "1.5.0"}
  ]
}
```

All fields are required. The server rejects a body with other fields, also inside
the lists. A list can be empty.

| Field | Type | Rule |
| --- | --- | --- |
| `schema` | integer | `2` |
| `instance_id` | string | Random UUID version 4, lower case with dashes |
| `app_version` | string | 1 to 32 characters from `A-Z a-z 0-9 . + -` |
| `homeassistant_version` | string | 1 to 32 characters from `A-Z a-z 0-9 . + -` |
| `integrations` | list of strings | Up to 1000, sorted, no duplicates. Each has 1 to 64 characters from `a-z 0-9 _` |
| `addons` | list of objects | Up to 200, one for each `slug` |
| `addons[].slug` | string | 1 to 64 characters from `A-Z a-z 0-9 _ . -` |
| `addons[].name` | string | 1 to 100 characters, no control characters |
| `addons[].version` | string or null | 1 to 64 characters, no control characters |
| `updates` | list of objects | Up to 500. Two devices of the same kind give two equal entries |
| `updates[].integration` | string | Like an entry of `integrations` |
| `updates[].name` | string or null | 1 to 100 characters, no control characters |
| `updates[].installed` | string or null | 1 to 64 characters, no control characters |
| `updates[].latest` | string or null | 1 to 64 characters, no control characters |

Lengths count Unicode characters, not bytes. Names and versions come from other
people's software, so escape them wherever they are shown.

- `integrations` are the loaded integrations, including built-in ones such as
  `http`. Version 1's `integration_count` is the length of this list.
- `addons` are the installed apps. Apps from the user's own `local` folder are left out.
- `updates` are the updates that Home Assistant offers. An update the user skipped
  isn't one of them. `name` is set only for `hassio` (Home Assistant Core, Operating
  System, Supervisor and apps) and `hacs` (the GitHub repository). For everything
  else it is null, because it could be a name the user typed in.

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

The app ignores the body of the answer.

| Status | When |
| --- | --- |
| `204` | The report is stored. The app sends the next one in 24 hours |
| `400` | The body is not valid |
| `413` | The body is over 4 KB (version 1) or 256 KB (version 2) |
| `429` | Too many requests |

After anything other than 2xx, the app tries again after 1 minute, then doubles
the wait up to an hour. It doesn't follow redirects, so the address must answer
directly.

## Rules for the server

- The request has no key or login, because the app's code is public. Anyone can
  send a made-up report, so limit the request rate and treat the numbers as estimates.
- The same `instance_id` can report more than once a day, for example when an
  answer was lost or a backup was restored. Count distinct IDs, not requests.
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
