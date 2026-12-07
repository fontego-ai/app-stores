#!/usr/bin/env python3
"""From an empty Fontego install to a synced workspace, as a person does it after installing from a store.

  scripts/verify-install.py --url PUBLIC_URL --logs "COMMAND THAT PRINTS THE SERVER'S LOG" [--workspace notes] [--cli fontego]

Steps (this script stands in for the person's browser):
  1. the server answers /v1/health at its public URL, and /v1/instance says it waits for its first admin;
  2. the last link to choose the password is in the server's log, as each template's notes say;
  3. the password is set at that link, as the browser does, which signs that browser in;
  4. `fontego login URL --device` signs the CLI in, approved by that browser session;
  5. `fontego clone WORKSPACE`, a new file, `fontego sync`, and `fontego cat` reads it back from the server.

The server must have started with FONTEGO_INIT_ADMIN, and FONTEGO_INIT_WORKSPACE set to that workspace. Stdlib only,
so it runs on a CI runner or inside a test machine. The CLI runs with its own config dirs, thrown away at the end. The
public URL must resolve and answer from where this runs.
"""

import argparse
import http.cookiejar
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

PASSWORD = "a long password for the store test"


def step(t0, msg):
    print(f"{int(time.time() - t0):4d}s  {msg}", flush=True)


def fail(msg):
    print(f"FAILED: {msg}", file=sys.stderr, flush=True)
    sys.exit(1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--logs", required=True, help="shell command printing the server's log")
    ap.add_argument("--workspace", default="notes")
    ap.add_argument("--cli", default="fontego")
    ap.add_argument("--timeout", type=int, default=300)
    ap.add_argument("--insecure", action="store_true", help="accept a self-signed certificate")
    args = ap.parse_args()
    url = args.url.rstrip("/")
    t0 = time.time()

    import ssl

    ctx = ssl.create_default_context()
    if args.insecure:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(jar), urllib.request.HTTPSHandler(context=ctx)
    )

    def req(method, path, body=None, headers=None):
        data = json.dumps(body).encode() if body is not None else None
        h = {"content-type": "application/json", "user-agent": "fontego-store-test"}
        h.update(headers or {})
        r = urllib.request.Request(url + path, data=data, method=method, headers=h)
        try:
            with opener.open(r, timeout=20) as resp:
                raw = resp.read()
                return resp.status, (json.loads(raw) if raw[:1] in (b"{", b"[") else raw)
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    step(t0, f"waiting for {url}/v1/health")
    deadline = time.time() + args.timeout
    while True:
        try:
            code, body = req("GET", "/v1/health")
            if code == 200:
                break
        except Exception:
            pass
        if time.time() > deadline:
            fail(f"{url}/v1/health didn't answer 200 in {args.timeout}s")
        time.sleep(2)
    step(t0, f"health: {json.dumps(body)}")

    code, inst = req("GET", "/v1/instance")
    if code != 200 or inst.get("firstAdmin") != "waiting":
        fail(f"/v1/instance doesn't say it waits for its first admin: {code} {inst}")

    step(t0, "the link to choose the password, from the server's log")
    link = None
    while time.time() < deadline:
        log = subprocess.run(args.logs, shell=True, capture_output=True, text=True).stdout
        found = re.findall(r"(https?://\S+?)/#/link/([A-Za-z0-9_-]+)", log)
        if found:
            base, link = found[-1]
            if base.rstrip("/") != url:
                fail(f"the link in the log names {base}, not the public URL {url}")
            break
        time.sleep(2)
    if not link:
        fail("no link in the server's log")
    step(t0, f"link found ({base}/#/link/…)")

    code, _ = req("GET", f"/v1/links/{link}")
    if code != 200:
        fail(f"the link doesn't work: {code}")
    code, body = req("POST", f"/v1/links/{link}", {"password": PASSWORD})
    if code != 200:
        fail(f"setting the password at the link: {code} {body}")
    code, inst = req("GET", "/v1/instance")
    if inst.get("firstAdmin"):
        fail(f"the instance still waits for its admin: {inst}")
    step(t0, "password chosen; the browser session is signed in")

    work = tempfile.mkdtemp(prefix="fontego-store-")
    env = dict(os.environ)
    env.update(
        XDG_CONFIG_HOME=f"{work}/config",
        XDG_CACHE_HOME=f"{work}/cache",
        FONTEGO_CREDENTIAL_STORE="file",
        FONTEGO_BROWSER="none",
        FONTEGO_URL="",
        FONTEGO_TOKEN="",
        FONTEGO_INSTANCE="",
    )
    if args.insecure:
        env["NODE_TLS_REJECT_UNAUTHORIZED"] = "0"
    cli = shlex.split(args.cli)

    # Never from inside another synced copy (the CLI would take that copy's server): the commands run in the work dir.
    def fontego(*a, check=True, cwd=work):
        r = subprocess.run(cli + list(a), env=env, capture_output=True, text=True, cwd=cwd)
        if check and r.returncode != 0:
            fail(f"fontego {' '.join(a)}: {r.stdout}\n{r.stderr}")
        return r

    step(t0, "fontego login --device, approved by that browser session")
    out = open(f"{work}/login.json", "w+")
    err = open(f"{work}/login.err", "w+")
    # Plain http to another machine (a NAS on the home network) needs the person's yes: --allow-http, as the docs say
    from urllib.parse import urlsplit

    plain = urlsplit(url).scheme == "http" and urlsplit(url).hostname not in ("127.0.0.1", "localhost", "::1")
    login = ["login", url, "--device", "--json"] + (["--allow-http"] if plain else [])
    p = subprocess.Popen(cli + login, env=env, stdout=out, stderr=err, cwd=work)
    user_code = None
    for _ in range(100):
        out.seek(0)
        first = out.readline()
        if "user_code" in first:
            user_code = json.loads(first)["user_code"]
            break
        time.sleep(0.2)
    if not user_code:
        p.kill()
        err.seek(0)
        fail(f"no device code: {err.read()}")
    code, body = req("POST", f"/v1/oauth/device/{user_code}", {"approve": True}, {"x-requested-with": "fontego-web"})
    if code != 200:
        p.kill()
        fail(f"approving the device code: {code} {body}")
    if p.wait(timeout=60) != 0:
        out.seek(0)
        err.seek(0)
        fail(f"fontego login: {out.read()} {err.read()}")

    step(t0, f"fontego clone {args.workspace}")
    clone = f"{work}/{args.workspace}"
    fontego("clone", args.workspace, clone)
    files = sorted(os.listdir(clone))
    step(t0, f"cloned: {', '.join(f for f in files if not f.startswith('.'))[:120]}")

    text = f"Written by the store test at {time.strftime('%Y-%m-%d %H:%M:%S')}."
    with open(f"{clone}/from-the-store-test.md", "w") as f:
        f.write(text + "\n")
    fontego("sync", cwd=clone)
    got = fontego("cat", args.workspace, "from-the-store-test.md").stdout.strip()
    if got != text:
        fail(f"the change isn't on the server: {got!r}")
    step(t0, "a change went up and the server has it: OK, from an empty install to a synced workspace")
    subprocess.run(["rm", "-rf", work])


if __name__ == "__main__":
    main()
