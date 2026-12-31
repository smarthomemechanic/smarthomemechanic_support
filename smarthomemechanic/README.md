# Smart Home Mechanic

Once you turn usage reports on, this app sends a pseudonymous report to
smarthomemechanic.com once a day and each time it starts. The report has a random
ID and:

- versions of Home Assistant and this app, the type of installation and hardware,
  the database in use, and whether the system is supported and healthy
- installed integrations, apps and Marketplace projects, and available updates
- how many entities of each kind you have, such as lights, automations and people
- which integrations failed, and the type, place in the code and number of errors

It has no names of your devices, entities, rooms or people, no states, no location
and no log messages.

**Reports are off until you turn them on, and nothing is sent before that. Please
turn them on.** We can't look after a system we know nothing about, so everything we
add to the app later will need them. You can turn them off again at any time.

## Set it up

After installing:

1. Open the **Configuration** tab, turn on **Send usage reports** and save.
2. Back on this page, turn on **Start on boot**, **Watchdog** and **Auto update**, so
   the app keeps running and stays up to date.
3. Select **Start**. The first report is sent right away.

   ![The Controls card with Start and the three switches turned on](https://raw.githubusercontent.com/smarthomemechanic/smarthomemechanic_support/main/docs/images/controls.png)

The **Documentation** tab describes the report in detail.
