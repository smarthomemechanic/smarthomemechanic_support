# Smart Home Mechanic

This is an early test version. It does two things:

- It sends a usage report once a day and each time it starts. Reports are off until you
  turn them on.
- It connects this Home Assistant to your account on smarthomemechanic.com, when you
  ask it to.

## Turn it on

1. Open the **Configuration** tab, turn on **Send usage reports** and save.
2. Start the app, or restart it if it is already running.

Please turn reports on if you want to use Smart Home Mechanic. We can't look after a
system we know nothing about, so everything we add to the app later will need them.

By turning reports on, you agree that the app reads and sends the data listed in
[What is sent](#what-is-sent). You can [turn them off](#turn-it-off) at any time.

## Connect your account

You need usage reports turned on. The reports themselves work without an account.

1. Open the app and select **Open web UI**, then **Connect**. The app shows a code.
2. Select **Open our website** and sign in. If you create a new account, confirm your
   email first, then come back to the app and open our website again.
3. Check that the code on our website is the same as in the app, and allow the connection.

Your Home Assistant is then on our website under **My homes**, as "Home". You can rename it
there. One account can have more homes.

**What changes:** the home has the same random ID as the usage reports. So from then on
we know which account the reports belong to, including the ones already sent. The app also
sends for the home, once a day and when you open its page, its version, whether it has an
update, and whether **Start on boot**, **Watchdog**, **Auto update** and **Show in
sidebar** are on. You see them under **My homes**. Only you and our administrators see
your homes.

The app keeps a key that lets it add and update homes in your account. It can't remove
them, sign in as you or change your account.

### Disconnect

Select **Disconnect** on the app's page. Turning usage reports off and restarting the app
does the same. If our website can't be reached, the app tries again every hour.

The home stays under **My homes** as "Not connected". When you connect again with the same
account, it's the same home, with the name you gave it.

**The reports stay linked to your account while the home is there.** That includes reports
the app sends after you disconnect.

### Remove the home

Select **Remove** under **My homes** on our website. The home is deleted, and nothing links
the reports to you any more. If the app is still connected, it notices when you open
its page, or within a day, and disconnects.

To connect this Home Assistant to another account, remove the home from the first one.

If you uninstall the app and install it again, it gets a new random ID, so it becomes a new
home. Restoring the app from a Home Assistant backup keeps the ID.

## See the report before it is sent

1. Start the app while **Send usage reports** is off, and open the **Log** tab. It
   shows the report, and nothing is sent.
2. If you are happy with it, turn **Send usage reports** on, save and restart the
   app. The log shows every report it sends.

## What is sent

| Field | Example | Meaning |
| --- | --- | --- |
| `schema` | `2` | Version of the report format |
| `instance_id` | `5f0c…` | Random ID, created before the first report |
| `app_version` | `0.3.0` | Version of this app |
| `homeassistant_version` | `2026.12.3` | Version of Home Assistant |
| `install_type` | `os` | Home Assistant OS or Supervised |
| `os_version` | `17.0` | Version of Home Assistant OS |
| `supported`, `healthy` | `true` | Whether Home Assistant considers your system supported and healthy |
| `machine`, `arch` | `green`, `aarch64` | Type of hardware |
| `database` | `sqlite` | Database that keeps your history |
| `integrations` | `hue`, `mqtt` | Loaded integrations, including built-in ones |
| `failed_integrations` | `hue`: `setup_retry` | Integrations that failed to set up |
| `entity_counts` | `light`: `23` | How many entities of each kind you have. This includes automations, scripts and people |
| `addons` | `Mosquitto broker 6.5.1` | Installed apps (add-ons), with the version and the name of their repository |
| `marketplace` | `example/some-theme` | Projects you installed or repositories you added in the Marketplace, or in HACS before Home Assistant 2026.12 |
| `updates` | `Home Assistant Core 2026.12.4` | Available updates, with the installed and the latest version |
| `problems` | `hue`: `TimeoutError`, 7 times | Warnings and errors from Home Assistant's log: the integration, type of error, file and line in the code, and count |

Reports go to `https://smarthomemechanic.com`. Nothing else is in the report.

## What is never sent

- Names that you gave to devices, entities, rooms, people, automations or
  integrations. For an update of a device, only its integration and versions are sent.
- States and history of your entities, and your location.
- Text of log messages, because it can have names, addresses or passwords in it.
- Addresses of app repositories.
- Apps from your own `local` folder, Marketplace repositories that aren't public on
  GitHub, and custom integrations that didn't come from a public one.

The app can't tell whether an app repository is public. If you installed an app from
a private repository, its name and the name of the repository are in the report.

As with any internet connection, the server that receives the report can see your
IP address. The random ID lets reports from one installation be counted once. It
isn't derived from your hardware or your account. We can't tell whose the reports are,
unless you [connect your account](#connect-your-account).

## What the app can access

The app needs Home Assistant's API permission. That permission covers more than the
app uses. The app changes nothing, except for showing or removing its own notification. It
reads:

- the Supervisor's basic information, for the versions and the type of hardware
- its own settings: Start on boot, Watchdog, Auto update and Show in sidebar, and
  whether it has an update
- Home Assistant's configuration, integrations and system information
- the kinds of your entities, and the details of update entities
- the list of Marketplace repositories
- the overview of warnings and errors, the same one as in **Settings** > **System** >
  **Logs**

Some of those answers also contain things such as your location, names of
integration entries and log messages. The app ignores them.

To find out if a repository that you added to the Marketplace is public, the app
opens its page on GitHub without a login. GitHub sees your IP address and the name
of the repository, like when the Marketplace itself checks for updates.

## If the app is too old

New versions of the app can use a new report format. At some point the server stops
accepting an old one. The app then stops sending reports, writes an error to its log
and shows a notification in Home Assistant every day until you update it. The app
never installs an update by itself. That is up to you and the **Auto update** switch.

## Turn it off

Turn off **Send usage reports** and restart the app. It deletes the random ID, so
turning reports on again creates a new one. If you connected your account, it also
[disconnects](#disconnect). To have reports you already sent
deleted, copy the `instance_id` from the log before you turn it off, because it is
the only way to find them.
Uninstalling the app also stops the reports.
