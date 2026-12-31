# Smart Home Mechanic for Home Assistant

A Home Assistant app repository (apps were formerly called add-ons).

| App | What it does |
| --- | --- |
| [Smart Home Mechanic](smarthomemechanic/) | Sends a usage report once a day after you turn it on, and connects your account. [What is sent](smarthomemechanic/DOCS.md#what-is-sent) |

## Install

You need Home Assistant OS, because apps don't run in Home Assistant Container.

[![Add this repository to Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fsmarthomemechanic%2Fsmarthomemechanic_support)

1. Click the button above, or add `https://github.com/smarthomemechanic/smarthomemechanic_support`
   under **Repositories** in the app store.
2. Install **Smart Home Mechanic**. Your Home Assistant builds it, so this can take a few minutes.
3. Follow the setup steps on the app's page. Usage reports are off until you
   turn them on in the Configuration tab. Please do, because everything we add later will need them.

## Report server

Reports go to `https://smarthomemechanic.com/api/telemetry/v2`. The request is
described in [docs/telemetry-api.md](docs/telemetry-api.md).

Connecting an account is described in [docs/pairing-api.md](docs/pairing-api.md).

## Development

```shell
pip install -r smarthomemechanic/requirements.txt
python3 -m unittest discover -s tests
docker build --build-arg BUILD_VERSION=dev --build-arg BUILD_ARCH=amd64 smarthomemechanic
```

Users get an update when `version` in `smarthomemechanic/config.yaml` changes on
`main`. Add the change to `CHANGELOG.md` too.
