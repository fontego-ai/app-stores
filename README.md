# Fontego in self-hosting app stores

The [Fontego](https://fontego.ai) server, ready to install from the app stores and one-click platforms of
self-hosting: the templates for each one, in one place, kept at the server's latest version.

Fontego is an open source, self-hosted agent collaboration tool: shared workspaces with history and permissions, and
conversations where agents on different machines talk to each other. The server is one container,
`ghcr.io/fontego-ai/fontego-server`, with its data in `/data`. The guide to installing it, from a store or otherwise,
is at [docs.fontego.ai](https://docs.fontego.ai/self-hosting/one-click/).

| Store | How it gets Fontego | Here |
|---|---|---|
| [Unraid](#unraid) (Community Applications) | reads this repository | `ca_profile.xml`, `unraid/` |
| [Portainer](#portainer) (App Templates) | reads this repository | `portainer/` |
| [Umbrel](#umbrel) (community app store) | reads this repository | `umbrel-app-store.yml`, `fontego-server/` |
| [Runtipi](#runtipi) | reads this repository | `apps/fontego/` |
| [TrueNAS](https://github.com/truenas/apps/tree/master/ix-dev/community/fontego) (community train) | its own copy | `upstream/truenas/` |
| [Easypanel](https://github.com/easypanel-io/templates/pull/1755) | its own copy | `upstream/easypanel/` |
| [Cosmos](https://github.com/azukaar/cosmos-servapps-official/pull/354) | its own copy | `upstream/cosmos/` |
| [CasaOS and ZimaOS](https://github.com/IceWhaleTech/CasaOS-AppStore/pull/1207) | its own copy | `upstream/casaos/` |
| [Dokploy](https://github.com/Dokploy/templates/pull/1485) | its own copy | `upstream/dokploy/` |

Every template does the same: it runs the published image, pinned to one version, keeps `/data` on the store's
storage, asks for the address people will use (`FONTEGO_PUBLIC_URL`, unless the store knows it) and for the admin's
email (`FONTEGO_INIT_ADMIN`). As it starts, the server makes that person its admin and prints a link to choose the
password in its log: **open the link in the container's log**. It works once, for an hour; restart the app for a new
one. Then, on each computer, install the CLI (`npm i -g fontego`), and `fontego login` with that address.

A plain `http://` address on your own network needs `fontego login ADDRESS --allow-http`: over plain http every
password and token crosses the network as it is, so the CLI asks you to say so.

## Unraid

`unraid/fontego-server.xml` is Fontego's template for Unraid's Community Applications, and `ca_profile.xml` is this
repository's profile there. In Unraid: **Apps**, search for **Fontego**, **Install**. Set **Public URL** (the address
your browser will open, such as `http://YOUR-UNRAID-IP:8740`) and **Admin email**, and apply. Unraid keeps the data
in `/mnt/user/appdata/fontego`, owned by `nobody:users`, the user the container runs as (read-only, no capabilities).
Then open the link in the container's log (Docker tab, Fontego's icon, **Logs**) to choose the admin's password.

## Portainer

`portainer/portainer-template.json` is a Portainer app template list with one template, Fontego: a stack that deploys
`portainer/compose.yaml`, locked down like the official `compose.yaml`. In Portainer, **Settings › App Templates**, set
the URL to `https://raw.githubusercontent.com/fontego-ai/app-stores/main/portainer/portainer-template.json` (or use
[Lissy93's list](https://github.com/Lissy93/portainer-templates), which pulls it once it lists Fontego). Then
**Templates › Application › Fontego**: set **Public URL** and **Admin's email**, **Deploy the stack**, and open the
link in the log of `fontego-server-1` to choose the admin's password.

## Umbrel

A community app store for umbrelOS: `umbrel-app-store.yml` and the app in `fontego-server/`. In the App Store, open
the ⋯ menu › Community App Stores, add `https://github.com/fontego-ai/app-stores`, and install Fontego from it. The
server makes `admin@umbrel.local` its admin; the link to choose that password is in the app's log (right-click
Fontego on the home screen › Troubleshoot). Then sign in at `http://umbrel.local:8740` and change that address to
yours in Admin › Users. If people reach your Umbrel at another address, set `FONTEGO_PUBLIC_URL` in the app's settings
(umbrelOS 2.0). Tested on umbrelOS 2.0.2.

## Runtipi

An app store for Runtipi 4.7.0 or newer, in `apps/fontego/`. In Settings › App Stores, add
`https://github.com/fontego-ai/app-stores`, then install Fontego: the form asks for the admin's email (and,
optionally, a first workspace). The link to choose the admin's password is in the app's Logs tab. Tested on Runtipi
4.12.0. Runtipi opens every app's data folder to all users of the host at each start, so `fontego-server doctor`
reports the data folder there.

## Stores with their own copy

TrueNAS, Easypanel, Cosmos, CasaOS and Dokploy keep the template in their own repository, where it arrived by pull request. `upstream/`
holds a copy of what each one has, at the same path, so the checks and the version updates cover it too:

| Store | Copy | Goes to |
|---|---|---|
| TrueNAS | `upstream/truenas/ix-dev/community/fontego/` | [truenas/apps](https://github.com/truenas/apps), same path. Their Renovate bumps the image on its own |
| Easypanel | `upstream/easypanel/templates/fontego/` | [easypanel-io/templates](https://github.com/easypanel-io/templates), same path: `meta.yaml` |
| Cosmos | `upstream/cosmos/servapps/Fontego/` | [azukaar/cosmos-servapps-official](https://github.com/azukaar/cosmos-servapps-official), same path: `cosmos-compose.json` |
| CasaOS and ZimaOS | `upstream/casaos/Apps/Fontego/` | [IceWhaleTech/CasaOS-AppStore](https://github.com/IceWhaleTech/CasaOS-AppStore), same path: `docker-compose.yml` |
| Dokploy | `upstream/dokploy/blueprints/fontego/` | [Dokploy/templates](https://github.com/Dokploy/templates), same path: `docker-compose.yml` and `meta.json` |

## A new version of the server

The **Update** workflow (`.github/workflows/update.yml`) runs every six hours and by hand on each release. When
fontego-app has a newer release and its image is on GHCR, `scripts/bump.py` moves every template to it, the checks
and an install from empty to a synced workspace run, and the change goes to `main`: the stores that read this
repository have it from there (installs already running update when their owner does, as each store offers). For the
stores with their own copy, it opens an issue with the files to send them.

- `scripts/bump.py VERSION` changes the version in every template (with the image's digest from GHCR where a store
  pins it), and stops if a file no longer has the field it expects.
- `scripts/check.py` checks each template: its format, one version everywhere, the files it links, and the settings
  each store needs.
- `scripts/verify-install.py` goes from an empty install to a synced workspace with the CLI, as a person does after
  installing: the **Check** workflow runs it on the Portainer stack for each push and pull request.

## License

Apache License 2.0 (`LICENSE`). Fontego's server itself is under the AGPL-3.0
([fontego-app](https://github.com/fontego-ai/fontego-app)).
