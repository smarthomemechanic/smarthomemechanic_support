# Usage report request, version 1

What the [app](../smarthomemechanic/) sends and what the server must answer.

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

## Fields

All are required. The server rejects a body with other fields.

| Field | Type | Rule |
| --- | --- | --- |
| `schema` | integer | `1` |
| `instance_id` | string | Random UUID version 4, lower case with dashes |
| `app_version` | string | 1 to 32 characters from `A-Z a-z 0-9 . + -` |
| `homeassistant_version` | string | 1 to 32 characters from `A-Z a-z 0-9 . + -` |
| `integration_count` | integer | 0 to 10000 |

## Answers

The app ignores the body of the answer.

| Status | When |
| --- | --- |
| `204` | The report is stored. The app sends the next one in 24 hours |
| `400` | The body is not valid |
| `413` | The body is over 4 KB |
| `429` | Too many requests |

After anything other than 2xx, the app tries again after 1 minute, then doubles
the wait up to an hour. It doesn't follow redirects, so the address must answer
directly.

## Rules for the server

- The request has no key or login, because the app's code is public. Anyone can
  send a made-up report, so limit the request rate and treat the numbers as estimates.
- The same `instance_id` can report more than once a day, for example when an
  answer was lost or a backup was restored. Count distinct IDs, not requests.
- Don't store the sender's IP address with a report. A rate limiter may keep it briefly.
- It must be possible to delete every report of one `instance_id`, because the
  app's documentation offers that to users.

## Changing the format

Add or change a field only with a new `schema` number and a new address
(`/api/telemetry/v2`), and update the table in the app's
[documentation](../smarthomemechanic/DOCS.md) in the same change.
