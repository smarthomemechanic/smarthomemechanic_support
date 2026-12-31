# Pairing API, version 1

How the app connects a Home Assistant to a user's account on
`https://smarthomemechanic.com`. A home is one Home Assistant installation.

A released format doesn't change. New optional attributes can be added to version 1. Any
other change gets a new version with its own address.

## 1. Get a code

The [OAuth 2.0 Device Authorization Grant (RFC 8628)](https://www.rfc-editor.org/rfc/rfc8628).
The app is a public client, so it has no secret.

```http
POST /oauth/device_authorization
Content-Type: application/x-www-form-urlencoded

client_id=home-assistant-app&scope=home
```

```json
{
  "device_code": "…",
  "user_code": "MQMC-KLRM",
  "verification_uri": "https://smarthomemechanic.com/connect",
  "verification_uri_complete": "https://smarthomemechanic.com/connect?user_code=MQMC-KLRM",
  "expires_in": 1800,
  "interval": 5
}
```

The app shows `user_code`, and the user confirms it at `verification_uri`.

## 2. Get the tokens

Ask every `interval` seconds:

```http
POST /oauth/token
Content-Type: application/x-www-form-urlencoded

grant_type=urn:ietf:params:oauth:grant-type:device_code&device_code=…&client_id=home-assistant-app
```

| Answer | Meaning |
| --- | --- |
| `200` | Confirmed. The body has `access_token` and `refresh_token` |
| `authorization_pending` | Ask again |
| `slow_down` | Ask again, from now on 5 seconds later |
| `access_denied` | The user refused |
| Any other error | The code is no longer valid |

An access token works for an hour, a refresh token for 90 days. To get new ones, send
`grant_type=refresh_token`, `refresh_token` and `client_id` to the same address. **Each
refresh token works once**, so save the new one before anything else. The error
`invalid_grant` means that the connection has ended.

## 3. Save the home

[JSON:API](https://jsonapi.org/format/1.1/), with the access token:

```http
POST /api/pairing/v1/homes
Authorization: Bearer …
Content-Type: application/vnd.api+json
```

```json
{
  "data": {
    "type": "home",
    "id": "5f0c3c1e-6d0b-4b7e-9f43-0c1d2e3f4a5b",
    "attributes": {"name": "Home", "app_version": "0.5.0", "connected": true}
  }
}
```

| Field | Type | Rule |
| --- | --- | --- |
| `id` | string | `instance_id` of the [usage reports](telemetry-api.md), a random UUID version 4 |
| `name` | string | 1 to 255 characters. The user can change it on the website |
| `app_version` | string | Up to 32 characters |
| `connected` | boolean | `false` after disconnecting. `true` when left out while adding |
| `start_on_boot`, `watchdog`, `auto_update`, `show_in_sidebar` | boolean | Optional, since app version 0.5.1. The switches on the app's page in Home Assistant. Left out when the app can't read them |
| `update_available` | boolean | Optional, since app version 0.5.1. Whether Home Assistant offers an update of the app |

| Request | Used for | Answers |
| --- | --- | --- |
| `POST /api/pairing/v1/homes` | Add the home | `201`, or `409` when a home with this ID exists |
| `PATCH /api/pairing/v1/homes/{id}` | Send `app_version`, `connected` and the switches | `200`, `403` when it is in another account, `404` when it was removed |

After `409`, the app sends the `PATCH`. With `200` it is connected to the same home again,
and with `403` the home is in another account.

The app can't delete a home. Only the user can, on the website.

The app sends its version and the switches once a day, after each start and when the user
opens its page. That is also how it finds out
that the user removed the home.

## 4. Disconnect

Set `connected` to `false`, then revoke the tokens
([RFC 7009](https://www.rfc-editor.org/rfc/rfc7009)):

```http
POST /oauth/revoke
Content-Type: application/x-www-form-urlencoded

token=…&token_type_hint=refresh_token&client_id=home-assistant-app
```
