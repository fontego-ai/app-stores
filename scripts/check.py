#!/usr/bin/env python3
"""Check every template in this repository before it reaches a store.

  scripts/check.py

- each file parses in its format (XML, JSON, YAML);
- they all name one version of the server, the one scripts/bump.py --current gives, and the version fields of the
  stores (Umbrel, Runtipi, TrueNAS) match it;
- what a template links in this repository (icon, screenshots, the stack file) exists;
- the settings that make it work as a store installs it hold: the user each store's data folder belongs to, a public
  URL, the admin's email, the data in /data, the server's port.

Needs PyYAML. `docker compose config` and the install itself run in the workflow (.github/workflows/check.yml).
"""

import json
import pathlib
import re
import sys
import xml.etree.ElementTree as ET

import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
IMAGE = "ghcr.io/fontego-ai/fontego-server"
RAW = "https://raw.githubusercontent.com/fontego-ai/app-stores/main/"
problems = []


def problem(path, msg):
    problems.append(f"{path}: {msg}")


def text(rel):
    return (ROOT / rel).read_text()


def linked_files(rel, content):
    for url in re.findall(re.escape(RAW) + r"([\w./-]+)", content):
        if not (ROOT / url).is_file():
            problem(rel, f"links {url}, which isn't in the repository")


def main():
    version = re.search(rf"<Repository>{IMAGE}:(\d+\.\d+\.\d+)</Repository>", text("unraid/fontego-server.xml"))[1]

    # Every image of the server, in every file, on that version
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or ".git" in path.parts or path.suffix in (".png", ".jpg", ".svg"):
            continue
        rel = path.relative_to(ROOT).as_posix()
        if rel.startswith("scripts/") or rel.startswith(".github/") or rel == "README.md":
            continue
        for tag in re.findall(rf"{re.escape(IMAGE)}:([\w.@:-]+)", path.read_text()):
            if tag.split("@")[0] != version:
                problem(rel, f"names {IMAGE}:{tag}, not {version}")

    # Unraid
    rel = "unraid/fontego-server.xml"
    root = ET.fromstring(text(rel))
    configs = {c.get("Target"): c for c in root.iter("Config")}
    extra = root.findtext("ExtraParams") or ""
    if "--user 99:100" not in extra:
        problem(rel, "doesn't run as nobody:users (--user 99:100), the owner of the folders Unraid makes")
    for target in ("8740", "/data", "FONTEGO_PUBLIC_URL", "FONTEGO_INIT_ADMIN"):
        if target not in configs:
            problem(rel, f"has no Config for {target}")
    linked_files(rel, text(rel))
    ET.fromstring(text("ca_profile.xml"))

    # Portainer
    rel = "portainer/portainer-template.json"
    tpl = json.loads(text(rel))
    for t in tpl["templates"]:
        stack = t.get("repository", {}).get("stackfile")
        if not stack or not (ROOT / stack).is_file():
            problem(rel, f"its stack file {stack!r} isn't in the repository")
        names = {e["name"] for e in t.get("env", [])}
        for name in ("FONTEGO_PUBLIC_URL", "FONTEGO_INIT_ADMIN"):
            if name not in names:
                problem(rel, f"doesn't ask for {name}")
    linked_files(rel, text(rel))
    compose = yaml.safe_load(text("portainer/compose.yaml"))
    if "data:/data" not in compose["services"]["server"]["volumes"]:
        problem("portainer/compose.yaml", "doesn't keep /data in a volume")

    # Umbrel
    rel = "fontego-server/umbrel-app.yml"
    app = yaml.safe_load(text(rel))
    if str(app["version"]) != version:
        problem(rel, f"version {app['version']}, not {version}")
    if app["id"] != "fontego-server" or yaml.safe_load(text("umbrel-app-store.yml"))["id"] != "fontego":
        problem(rel, "the app's id must start with the store's (fontego-)")
    linked_files(rel, text(rel))
    compose = yaml.safe_load(text("fontego-server/docker-compose.yml"))
    image = compose["services"]["server"]["image"]
    if not re.fullmatch(rf"{re.escape(IMAGE)}:{re.escape(version)}@sha256:[0-9a-f]{{64}}", image):
        problem("fontego-server/docker-compose.yml", "Umbrel needs the image as tag@sha256 digest")

    # Runtipi
    rel = "apps/fontego/config.json"
    cfg = json.loads(text(rel))
    if cfg["version"] != version:
        problem(rel, f"version {cfg['version']}, not {version}")
    yaml.safe_load(text("apps/fontego/docker-compose.yml"))
    if not (ROOT / "apps/fontego/metadata/logo.jpg").is_file():
        problem(rel, "Runtipi shows apps/fontego/metadata/logo.jpg, and it isn't there")

    # The copies of what was sent upstream: they parse, and TrueNAS's version fields match
    # (TrueNAS's templates/docker-compose.yaml is Jinja, rendered by TrueNAS: their CI checks it)
    for path in sorted((ROOT / "upstream").rglob("*")):
        if path.suffix in (".yaml", ".yml") and path.name != "docker-compose.yaml":
            yaml.safe_load(path.read_text())
    rel = "upstream/truenas/ix-dev/community/fontego/app.yaml"
    if str(yaml.safe_load(text(rel))["app_version"]) != version:
        problem(rel, f"app_version isn't {version}")

    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    print(f"every template on {version}, and each one checks")


if __name__ == "__main__":
    sys.exit(main())
