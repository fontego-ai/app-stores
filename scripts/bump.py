#!/usr/bin/env python3
"""Put every template in this repository on another version of the Fontego server.

  scripts/bump.py VERSION [--digest sha256:…]   VERSION as in the image tag, such as 0.4.0
  scripts/bump.py --current                     the version the templates name now

The digest is the one of the multi-arch image index on GHCR (Umbrel pins tag@digest); without --digest it is read
from the registry, so the image must be published already. Each rule below names one field of one file: if a file
doesn't have it any more, this stops instead of leaving that store behind. Stdlib only.
"""

import argparse
import datetime
import json
import pathlib
import re
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
IMAGE = "ghcr.io/fontego-ai/fontego-server"
SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
TAG = r"\d+\.\d+\.\d+"
DIGEST = r"sha256:[0-9a-f]{64}"
UA = "fontego-app-stores"


def ghcr_digest(version):
    """The digest of the image index for that tag, as `docker buildx imagetools inspect` gives it."""
    repo = IMAGE.split("/", 1)[1]
    with urllib.request.urlopen(
        urllib.request.Request(f"https://ghcr.io/token?scope=repository:{repo}:pull", headers={"User-Agent": UA}),
        timeout=30,
    ) as r:
        token = json.load(r)["token"]
    req = urllib.request.Request(
        f"https://ghcr.io/v2/{repo}/manifests/{version}",
        method="HEAD",
        headers={
            "User-Agent": UA,
            "Authorization": f"Bearer {token}",
            "Accept": ", ".join(
                [
                    "application/vnd.oci.image.index.v1+json",
                    "application/vnd.docker.distribution.manifest.list.v2+json",
                ]
            ),
        },
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        digest = r.headers["Docker-Content-Digest"]
    if not re.fullmatch(DIGEST, digest or ""):
        raise SystemExit(f"GHCR gave no digest for {IMAGE}:{version}")
    return digest


def sub(text, pattern, repl, path, what):
    new, n = re.subn(pattern, repl, text, flags=re.M)
    if n == 0:
        raise SystemExit(f"{path}: {what} not found; the store's format changed, fix the rule in scripts/bump.py")
    return new


def bump_json(path, change):
    """JSON files are changed as text, field by field, to keep their layout (and so a small diff)."""
    text = path.read_text()
    new = change(text)
    json.loads(new)
    path.write_text(new)


# Each store: (file, function from (text, version, digest) to the new text). The paths are where each store reads
# them (our own stores) or where they sit in the store's repository (upstream/, the copies of what was sent).
def unraid(t, v, d):
    return sub(t, rf"(<Repository>{IMAGE}:){TAG}(</Repository>)", rf"\g<1>{v}\g<2>", "unraid", "<Repository>")


def portainer(t, v, d):
    return sub(t, rf"^(\s*image: {IMAGE}:){TAG}$", rf"\g<1>{v}", "portainer", "image")


def umbrel_compose(t, v, d):
    return sub(t, rf"^(\s*image: {IMAGE}:){TAG}@{DIGEST}$", rf"\g<1>{v}@{d}", "umbrel", "image tag@digest")


def umbrel_app(t, v, d):
    t = sub(t, rf'^version: "{TAG}"$', f'version: "{v}"', "umbrel", "version")
    notes = f"Fontego {v}: https://github.com/fontego-ai/fontego-app/releases/tag/v{v}"
    return sub(t, r"^releaseNotes: .*$", f"releaseNotes: {json.dumps(notes)}", "umbrel", "releaseNotes")


def runtipi_compose(t, v, d):
    return sub(t, rf"^(\s*image: {IMAGE}:){TAG}$", rf"\g<1>{v}", "runtipi", "image")


def runtipi_config(t, v, d):
    t = sub(t, rf'^(\s*"version": "){TAG}(",?)$', rf"\g<1>{v}\g<2>", "runtipi", '"version"')
    t = re.sub(r'^(\s*"tipi_version": )(\d+)', lambda m: f"{m[1]}{int(m[2]) + 1}", t, count=1, flags=re.M)
    now = int(datetime.datetime.now(datetime.timezone.utc).timestamp() * 1000)
    return sub(t, r'^(\s*"updated_at": )\d+', rf"\g<1>{now}", "runtipi", '"updated_at"')


def truenas_values(t, v, d):
    # Only Fontego's image: the permissions container's (container-utils) is TrueNAS's, and their Renovate bumps it
    return sub(
        t,
        rf'^(\s*repository: {IMAGE}\n\s*tag: "){TAG}@{DIGEST}(")$',
        rf"\g<1>{v}@{d}\g<2>",
        "truenas",
        "images.image.tag",
    )


def truenas_app(t, v, d):
    # As TrueNAS's Renovate does it: app_version is the image's, version (the app's own) goes up one patch.
    t = sub(t, rf"^app_version: {TAG}$", f"app_version: {v}", "truenas", "app_version")
    return re.sub(
        r"^version: (\d+)\.(\d+)\.(\d+)$", lambda m: f"version: {m[1]}.{m[2]}.{int(m[3]) + 1}", t, count=1, flags=re.M
    )


def easypanel_meta(t, v, d):
    t = sub(t, rf"^(\s*default: {IMAGE}:){TAG}$", rf"\g<1>{v}", "easypanel", "appServiceImage default")
    # A new entry at the end of changeLog, as Easypanel's own bumps do (oldest first)
    today = datetime.date.today().isoformat()
    return sub(
        t,
        r"^(changeLog:\n(?:  - .*\n|    .*\n)*)",
        rf"\g<1>  - date: {today}\n    description: Version bumped to {v}\n",
        "easypanel",
        "changeLog",
    )


def cosmos_compose(t, v, d):
    return sub(t, rf'^(\s*"image": "{IMAGE}:){TAG}(",?)$', rf"\g<1>{v}\g<2>", "cosmos", '"image"')


def casaos_compose(t, v, d):
    # The store's build adds the digest; version, update_at and release_notes are the app's own fields
    t = sub(t, rf"^(\s*image: {IMAGE}:){TAG}$", rf"\g<1>{v}", "casaos", "image")
    t = sub(t, rf'^(  version: "){TAG}(")$', rf"\g<1>{v}\g<2>", "casaos", "x-casaos.version")
    t = sub(t, r'^(  update_at: ")[\d-]+(")$', rf"\g<1>{datetime.date.today().isoformat()}\g<2>", "casaos", "update_at")
    notes = f"Fontego {v}: https://github.com/fontego-ai/fontego-app/releases/tag/v{v}"
    # Quoted, as umbrel's: "Fontego 0.4.0: https://…" unquoted is a mapping inside a mapping, which YAML refuses
    return sub(t, r"^(  release_notes:\n    en_US: ).*$", lambda m: m.group(1) + json.dumps(notes), "casaos", "release_notes")


def dokploy_compose(t, v, d):
    return sub(t, rf"^(\s*image: {IMAGE}:){TAG}$", rf"\g<1>{v}", "dokploy", "image")


def dokploy_meta(t, v, d):
    return sub(t, rf'^(\s*"version": "){TAG}(",?)$', rf"\g<1>{v}\g<2>", "dokploy", '"version"')


RULES = [
    ("unraid/fontego-server.xml", unraid),
    ("portainer/compose.yaml", portainer),
    ("fontego-server/docker-compose.yml", umbrel_compose),
    ("fontego-server/umbrel-app.yml", umbrel_app),
    ("apps/fontego/docker-compose.yml", runtipi_compose),
    ("apps/fontego/config.json", runtipi_config),
    ("upstream/truenas/ix-dev/community/fontego/ix_values.yaml", truenas_values),
    ("upstream/truenas/ix-dev/community/fontego/app.yaml", truenas_app),
    ("upstream/easypanel/templates/fontego/meta.yaml", easypanel_meta),
    ("upstream/cosmos/servapps/Fontego/cosmos-compose.json", cosmos_compose),
    ("upstream/casaos/Apps/Fontego/docker-compose.yml", casaos_compose),
    ("upstream/dokploy/blueprints/fontego/docker-compose.yml", dokploy_compose),
    ("upstream/dokploy/blueprints/fontego/meta.json", dokploy_meta),
]


def current():
    m = re.search(rf"<Repository>{IMAGE}:({TAG})</Repository>", (ROOT / "unraid/fontego-server.xml").read_text())
    return m[1]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("version", nargs="?")
    ap.add_argument("--digest")
    ap.add_argument("--current", action="store_true", help="print the version the templates name now")
    a = ap.parse_args()
    if a.current:
        print(current())
        return
    if not a.version or not SEMVER.match(a.version):
        ap.error("give the version as in the image tag, such as 0.4.0")
    if a.version == current():
        print(f"already on {a.version}")
        return
    digest = a.digest or ghcr_digest(a.version)
    for rel, rule in RULES:
        path = ROOT / rel
        # Cosmos's file is a template with {if …} blocks inside, not JSON: only the others are checked as JSON
        if path.suffix == ".json" and "cosmos" not in rel:
            bump_json(path, lambda t: rule(t, a.version, digest))
        else:
            path.write_text(rule(path.read_text(), a.version, digest))
        print(f"  {rel}")
    print(f"every template on {a.version} ({digest})")


if __name__ == "__main__":
    sys.exit(main())
