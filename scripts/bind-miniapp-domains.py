#!/usr/bin/env python3
"""Add the two FTI Mini App hostnames to the existing Mini App reverse proxy."""
import fcntl
import importlib
import json
import os
from html.parser import HTMLParser
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
from urllib.parse import urljoin, urlsplit

web = importlib.import_module("bind-existing-ip-site")
OLD_HOST = "miniapp.ftiprotocol.com"
NAMES = ("miniapp.ftiprotocol.net", "miniapp.ftiprotocol.org")
IP = "206.206.125.201"
UPSTREAM = "http://127.0.0.1:8080/"
TITLES = {b"fti protocol | mini app", b"fti ecosystem mini app"}
MARKER = "# Managed FTI Mini App aliases"
FILENAME = "zzzz-fti-miniapp-public.conf"
ROOT = Path("/var/www/fti-miniapp-public-acme")
CERT_NAME = "fti-miniapp-net-org"
CERT = Path("/etc/letsencrypt/live") / CERT_NAME
LOCK = "/run/lock/fti-miniapp-domains.lock"


class Assets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.resources = set()
        self.base = None

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == "base" and self.base is None and values.get("href"):
            self.base = values["href"]
        elif tag == "script" and values.get("src"):
            self.resources.add(("js", values["src"]))
        elif tag == "link" and values.get("href"):
            rel = (values.get("rel") or "").lower().split()
            if "stylesheet" in rel:
                self.resources.add(("css", values["href"]))
            elif "modulepreload" in rel:
                self.resources.add(("js", values["href"]))


def get_on_site(url, host, ip):
    for _ in range(5):
        parts = urlsplit(url)
        web.require(parts.scheme == "https" and parts.hostname == host and parts.port in (None, 443)
                    and not parts.username and not parts.password, f"Unexpected redirect on {host}.")
        code, location, mime, body = web.probe(url, ip)
        if code in web.REDIRECTS and location:
            url = urljoin(url, location)
            continue
        web.require(code == 200 and body, f"{host}{parts.path}: HTTPS returned {code}.")
        return url, mime, body
    raise ValueError(f"{host}: redirect loop.")


def verify(host, ip, identity):
    url, mime, body = get_on_site(f"https://{host}/", host, ip)
    web.require(web.page_id(body, mime) == identity, f"{host} did not return the running FTI Mini App.")
    assets = Assets()
    assets.feed(body.decode("utf-8", "replace"))
    assets.close()
    base = urljoin(url, assets.base or url)
    for kind, ref in sorted(assets.resources):
        src = urljoin(base, ref)
        target = urlsplit(src)
        web.require(target.hostname != OLD_HOST, "A startup asset still references the old Mini App hostname.")
        if target.hostname not in NAMES:
            continue
        _, mime, data = get_on_site(src, target.hostname, ip)
        content_type = mime.split(";", 1)[0].strip().lower()
        valid = content_type == "text/css" if kind == "css" else ("javascript" in content_type or "ecmascript" in content_type)
        web.require(valid and not data.lstrip().lower().startswith((b"<!doctype html", b"<html")),
                    f"{target.hostname}{target.path}: expected a {kind} asset.")
    print("MINIAPP_HTTPS_OK", url, flush=True)


def routes_from(blocks):
    old = [row for row in blocks if OLD_HOST in row[1]]
    web.require(old, "The existing miniapp.ftiprotocol.com Nginx site was not found.")
    source = web.select(old, 443, optional=True) or web.select(old, 80)
    excluded = {"listen", "server_name", "ssl_certificate", "ssl_certificate_key", "ssl_stapling_file"}
    routes = "\n".join(raw for words, raw, _ in source[3] if words[0] not in excluded)
    # Forward the browser's real public hostname for both aliases.
    old_host = re.escape(OLD_HOST)
    routes = re.sub(r'(\bproxy_set_header\s+(?:Host|X-Forwarded-Host)\s+)(?:"?(?:' + old_host +
                    r'|\$server_name)"?)\s*;', r'\g<1>$host;', routes, flags=re.I)
    web.require(not re.search(r"\bproxy_set_header\s+(?:Origin|Referer)\s+[^;]*" + old_host, routes, re.I),
                "The old site overrides the request origin. Review its Mini App origin settings.")
    return routes


def install():
    web.require(os.geteuid() == 0, "Run this command in the Mini App server terminal as root.")
    state, _, mime, data = web.probe(UPSTREAM)
    identity = web.page_id(data, mime)
    web.require(state == 200 and identity in TITLES,
                f"The FTI Mini App is not answering at 127.0.0.1:8080 (HTTP {state}).")
    dump = web.output("nginx", "-T")
    path = web.choose_path(dump).with_name(FILENAME)
    web.require(not path.is_symlink(), "The alias configuration path is a symlink.")
    previous = path.read_bytes() if path.exists() else None
    web.require(previous is None or previous.startswith((MARKER + "\n").encode()), "Existing unmanaged alias file.")
    blocks = [row for row in web.inventory(dump) if row[0].resolve() != path.resolve()]
    http = web.select(blocks, 80, default_only=True)
    tls = web.select(blocks, 443, default_only=True)
    addrs = json.loads(web.output("ip", "-j", "-4", "addr", "show"))
    local = IP if any(a.get("local") == IP for row in addrs for a in row.get("addr_info", [])) else "127.0.0.1"
    claims = [(file, set(names).intersection(NAMES)) for file, names, _ in blocks if set(names).intersection(NAMES)]
    if claims:
        names = set.union(*(part for _, part in claims))
        if names == set(NAMES) and all(web.addresses_for(h) == {IP} for h in NAMES):
            try:
                for host in NAMES:
                    verify(host, local, identity)
            except ValueError:
                pass
            else:
                print("FTI_MINIAPP_ACTIVE", *NAMES, IP)
                return
        raise ValueError("An existing vhost already claims a new Mini App name: " +
                         ", ".join(sorted({str(file) for file, _ in claims})))
    routes = routes_from(blocks)
    challenge = ROOT / ".well-known/acme-challenge"
    for folder in (ROOT, challenge.parent, challenge):
        web.require(not folder.is_symlink(), "Unexpected ACME directory symlink.")
        folder.mkdir(parents=True, exist_ok=True, mode=0o755)
    token = "fti-miniapp-" + secrets.token_hex(16)
    proof = challenge / token
    current = previous

    def activate(certificate):
        nonlocal current
        updated = web.render_aliases(http[0][1], tls[0][1], routes, NAMES, MARKER, ROOT, certificate)
        found = path.read_bytes() if path.exists() else None
        web.require(not path.is_symlink() and found == current, "The Mini App vhost changed during installation.")
        if updated == current:
            return
        web.write(path, updated, mode=0o600)
        current = updated
        loaded = web.inventory(web.output("nginx", "-T"))
        web.require(any(row[0].resolve() == path.resolve() for row in loaded), "Nginx did not include the new alias file.")
        for port, original in ((80, http), (443, tls)):
            new = web.select(loaded, port, default_only=True)
            web.require(original[1:3] == new[1:3], f"The Mini App aliases would displace the default site on port {port}.")
        web.reload()

    try:
        with proof.open("xb") as stream:
            stream.write(token.encode())
            os.fchmod(stream.fileno(), 0o644)
        existing = all((CERT / file).is_file() for file in ("fullchain.pem", "privkey.pem"))
        activate(CERT if existing else None)
        for host in NAMES:
            url = f"http://{host}/.well-known/acme-challenge/{token}"
            web.wait_for(lambda: web.probe(url, local)[3] == token.encode(), f"The local alias did not answer for {host}.")
            records = web.addresses_for(host)
            web.require(records == {IP}, f"{host} resolves to {sorted(records)} here. Expected {IP}; retry after DNS updates.")
            status, _, _, response = web.probe(url)
            web.require(status == 200 and response == token.encode(), f"Public certificate challenge failed for {host} (HTTP {status}).")
        if not shutil.which("certbot"):
            web.require(shutil.which("apt-get"), "Install Certbot for this operating system and rerun.")
            web.shared.run("apt-get", "update")
            web.shared.run("apt-get", "install", "-y", "certbot")
        web.shared.run("certbot", "certonly", "--webroot", "-w", str(ROOT), "--cert-name", CERT_NAME,
                       "--keep-until-expiring", "--deploy-hook", "nginx -t && systemctl reload nginx",
                       "-d", NAMES[0], "-d", NAMES[1])
        activate(CERT)
        for host in NAMES:
            web.wait_for(lambda: web.probe(f"https://{host}/", local)[0] in {200, *web.REDIRECTS},
                         f"HTTPS did not become available for {host}.")
            verify(host, local, identity)
    except BaseException:
        if current != previous and not path.is_symlink() and path.is_file() and path.read_bytes() == current:
            web.write(path, previous, mode=0o600)
            web.reload()
        raise
    finally:
        proof.unlink(missing_ok=True)
    print("FTI_MINIAPP_ACTIVE", *NAMES, IP, flush=True)


if __name__ == "__main__":
    try:
        with open(LOCK, "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            install()
    except (OSError, ValueError, subprocess.SubprocessError, KeyboardInterrupt) as error:
        sys.exit("FTI Mini App: " + str(error))
