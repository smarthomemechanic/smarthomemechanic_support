## 0.5.5

- Right after an update, the report now lists this app with its new version. Until now it
  could list the old one until the next report.

## 0.5.4

- On a system without other apps, the report now lists this app right away. Until now it
  was missing until Home Assistant restarted.

## 0.5.3

- The Configuration tab now says how to connect your account after you turn usage reports on.

## 0.5.2

- If usage reports are off, the app's page now links straight to its Configuration tab.

## 0.5.1

- The app's page now looks like the rest of Home Assistant and follows your theme.
- When you remove the home on our website, the app notices as soon as you open its page.
  Until now it took up to a day.
- If you connected your account, the app also sends whether it has an update, and whether
  Start on boot, Watchdog, Auto update and Show in sidebar are on for it. You see them
  under My homes on our website.

## 0.5.0

- **You can connect your account.** The app has its own page: select **Open web UI**, then
  **Connect**, and confirm the code on smarthomemechanic.com. Your Home Assistant is then on
  our website under My homes. It needs usage reports turned on.
- Connecting links the usage reports to your account, including the ones already sent. If
  you don't connect, nothing changes.
- You can disconnect and connect the same home again later. The home, and the link to the
  reports, stay in your account until you remove the home on our website.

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
