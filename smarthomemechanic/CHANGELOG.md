## 0.3.0

- **The usage report has more details.** It now also has the type of installation
  and hardware, the operating system version, whether the system is supported and
  healthy, the database, the lists of integrations, apps, Marketplace projects
  and available updates, the number of entities of each kind, failed integrations,
  and the type and place of errors. The Documentation tab describes each of them.
- The app also sends a report each time it starts, not only once a day.
- When a version of the app becomes too old for the server, it stops sending and
  shows a notification in Home Assistant that asks you to update it.
- Because the report has more details, Auto update doesn't install this version
  by itself.

## 0.2.0

- **Usage reports are now on by default.** If you never saved the app's
  configuration, reports start after this update. To prevent that, turn off
  **Send usage reports** in the Configuration tab and save before you update.
- Because of this change, Auto update doesn't install this version by itself.

## 0.1.1

- Setup steps on the app's page.
- The app keeps running while usage reports are off, so Watchdog doesn't restart
  it over and over.

## 0.1.0

- First test version: an opt-in daily usage report.
