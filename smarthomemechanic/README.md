# Smart Home Mechanic

Sends a pseudonymous usage report to smarthomemechanic.com once a day and each
time it starts. The report has a random ID and:

- versions of Home Assistant and this app, the type of installation and hardware,
  the database in use, and whether the system is supported and healthy
- installed integrations, apps and Marketplace projects, and available updates
- how many entities of each kind you have, such as lights, automations and people
- which integrations failed, and the type, place in the code and number of errors

It has no names of your devices, entities, rooms or people, no states, no location
and no log messages.

**Reports are on by default, and the first one is sent when you start the app.**
If you don't want to send them, open the **Configuration** tab, turn off **Send
usage reports** and save before you start it.

## Set it up

After installing, on this page:

1. Turn on **Start on boot**, **Watchdog** and **Auto update**, so the app keeps
   running and stays up to date.
2. Select **Start**.

   ![The Controls card with Start and the three switches turned on](https://raw.githubusercontent.com/smarthomemechanic/smarthomemechanic_support/main/docs/images/controls.png)

The **Documentation** tab describes the report in detail.
