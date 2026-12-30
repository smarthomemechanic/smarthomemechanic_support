# Smart Home Mechanic

This is an early test version. It does one thing: once a day it sends a small
usage report. Reports are on by default, and you can turn them off.

## See the report before it is sent

1. Before you start the app, open the **Configuration** tab, turn off **Send usage
   reports** and save.
2. Start the app and open the **Log** tab. It shows the report, and nothing is sent.
3. If you are happy with it, turn **Send usage reports** on again, save and restart
   the app. The log shows every report it sends.

## What is sent

| Field | Example | Meaning |
| --- | --- | --- |
| `schema` | `1` | Version of the report format |
| `instance_id` | `5f0c…` | Random ID, created before the first report |
| `app_version` | `0.1.0` | Version of this app |
| `homeassistant_version` | `2026.12.3` | Version of Home Assistant |
| `integration_count` | `87` | How many integrations are loaded, including built-in ones |

Reports go to `https://smarthomemechanic.com`. Nothing else is in the report: no names, location, entities, devices or
integration names.

As with any internet connection, the server that receives the report can see your
IP address. The random ID lets reports from one installation be counted once. It
isn't derived from your hardware or your account.

## What the app can access

To count integrations, the app needs Home Assistant's API permission. That
permission covers more than the app uses. It makes two read requests:

- the Supervisor's `/info`, for the Home Assistant version
- Home Assistant's `/api/config`, for the list of loaded integrations

Those answers also contain things such as your location name and time zone. The
app ignores them.

## Turn it off

Turn off **Send usage reports** and restart the app. It deletes the random ID, so
turning reports on again creates a new one. To have reports you already sent
deleted, copy the `instance_id` from the log before you turn it off, because it is
the only way to find them.
Uninstalling the app also stops the reports.
