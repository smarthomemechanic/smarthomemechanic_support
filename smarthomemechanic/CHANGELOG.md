## 0.4.0

- **Usage reports are now off until you turn them on.** If you never saved the app's
  configuration, this update turns them off and deletes the random ID. To send
  reports, turn on **Send usage reports** in the Configuration tab, save and restart
  the app. If you saved the configuration with reports on, they stay on.
- The app's texts now explain why to turn reports on: we can't look after a system
  we know nothing about, so everything we add later will need them.

## 0.3.0

- **The usage report has more details.** It now also has the type of installation
  and hardware, the operating system version, whether the system is supported and
  healthy, the database, the lists of integrations, apps, Marketplace projects
  and available updates, the number of entities of each kind, failed integrations,
  and the type and place of errors. The Documentation tab describes each of them.
- The app also sends a report each time it starts, not only once a day.
- When a version of the app becomes too old for the server, it stops sending and
  shows a notification in Home Assistant that asks you to update it.

## 0.2.0

- **Usage reports are now on by default.** If you never saved the app's
  configuration, reports start after this update. To prevent that, turn off
  **Send usage reports** in the Configuration tab and save before you update.

## 0.1.1

- Setup steps on the app's page.
- The app keeps running while usage reports are off, so Watchdog doesn't restart
  it over and over.

## 0.1.0

- First test version: an opt-in daily usage report.
