#!/usr/bin/env python3
"""Add ftiprotocol.net and ftiprotocol.org to the existing FTI Nginx installation."""

import fcntl
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.request import ProxyHandler, build_opener


DOMAINS = ("ftiprotocol.net", "ftiprotocol.org")
OLD_DOMAIN = "ftiprotocol.com"
ORIGIN_IP = "185.114.206.44"
BINARY = "0x13ac3af4fe3e72dccffd52ab67e4d884b6d97df9"
TOKEN = "0x43755b1e813b2d41f669ea08bcf859de07195ea1"
UPSTREAM = "http://127.0.0.1:3110"
SITE = Path("/etc/nginx/conf.d/fti-public-net-org.conf")
WEBROOT = Path("/var/www/fti-public-acme")
CERT_NAME = "fti-public-net-org"
CERT_DIR = Path("/etc/letsencrypt/live") / CERT_NAME
MARKER = "# Managed by the FTI .net and .org domain installer"
MAINTENANCE = 'location / { default_type text/plain; return 503 "FTI website temporarily unavailable.\\n"; }'


def run(*args, **options):
    return subprocess.run(args, check=True, **options)


def validate_dns():
    for domain in DOMAINS:
        addresses = {r[4][0] for r in socket.getaddrinfo(domain, 443, type=socket.SOCK_STREAM)}
        if addresses != {ORIGIN_IP}:
            raise ValueError(f"{domain} resolves to {sorted(addresses)}. Expected {ORIGIN_IP}.")


# Keep Nginx directive bodies verbatim, including quoted regexes, includes and access rules.
LEX = re.compile(r""" \#[^\n]* | [;{}] |
    (?: \\. | "(?:\\.|[^"\\])*" | '(?:\\.|[^'\\])*' |
        \$\{[a-zA-Z_0-9]+\} | [^\s;{}#"'\\] )+
    """, re.X | re.S)


def directives(source):
    """Yield the name/arguments, exact text, and optional body of each top-level directive."""
    words = []
    depth = 0
    for match in LEX.finditer(source):
        token = match.group()
        if token.startswith("#"):
            continue
        if token == "{":
            if not depth:
                body_start = match.end()
            depth += 1
        elif token == "}":
            depth -= 1
            if depth == 0:
                yield words, source[start:match.end()], source[body_start:match.start()]
                words = []
        elif depth == 0:
            if token == ";":
                if words:
                    yield words, source[start:match.end()], None
                words = []
            else:
                if not words:
                    start = match.start()
                words.append(token.strip("\"'"))


def server_blocks(source):
    for words, _, body in directives(source):
        if words == ["server"] and body is not None:
            yield list(directives(body))
        elif words == ["http"] and body is not None:
            yield from server_blocks(body)


def existing_routes(dump):
    files = re.split(r"(?m)^# configuration file (.+):\r?\n", dump)
    candidates = []
    http_candidates = []
    for filename, source in zip(files[1::2], files[2::2]):
        if Path(filename) == SITE:
            continue
        for block in server_blocks(source):
            names = [arg.lower() for words, _, _ in block if words[0] == "server_name" for arg in words[1:]]
            if set(DOMAINS).intersection(names):
                raise ValueError(f"A requested name already belongs to {filename}. Review that vhost.")
            tls = any(w[0] == "listen" and "ssl" in w and re.search(r"(?:^|:)443$", w[1])
                      for w, _, _ in block)
            if OLD_DOMAIN not in names:
                continue
            if any(w[0] == "return" and len(w) > 1 and w[1] in ("301", "302", "303", "307", "308")
                   for w, _, _ in block):
                continue
            replaced = {"listen", "server_name", "ssl_certificate", "ssl_certificate_key", "ssl_stapling_file"}
            parts = []
            for words, raw, _ in block:
                if words[0] in replaced:
                    continue
                if words[0] == "ssl_trusted_certificate" and "/etc/letsencrypt/live/" in raw:
                    raw = f"ssl_trusted_certificate {CERT_DIR}/chain.pem;"
                parts.append(raw)
            (candidates if tls else http_candidates).append("\n".join(parts))
    if not candidates:
        candidates = http_candidates
    if len(set(candidates)) > 1:
        raise ValueError("Multiple different FTI production vhosts found. Review the active Nginx configuration.")
    return candidates[0] if candidates else None


def is_fti(config):
    return (isinstance(config, dict) and config.get("chainId") == 56 and str(config.get("binary")).lower() == BINARY
            and str(config.get("token")).lower() == TOKEN)


def app_routes():
    try:
        opener = build_opener(ProxyHandler({}))
        with opener.open(UPSTREAM + "/api/config", timeout=8) as response:
            verified = is_fti(json.load(response))
    except (OSError, ValueError, AttributeError):
        verified = False
    if not verified:
        return None
    return """location / {
        proxy_pass http://127.0.0.1:3110;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_read_timeout 90s;
    }"""


def config(routes=None):
    names = " ".join(DOMAINS)
    text = f"""{MARKER}
server {{
    listen 80;
    server_name {names};
    location ^~ /.well-known/acme-challenge/ {{ root {WEBROOT}; default_type text/plain; }}
    location / {{ return 301 https://$host$request_uri; }}
}}
"""
    if routes is not None:
        text += f"""server {{
    listen 443 ssl;
    server_name {names};
    ssl_certificate {CERT_DIR}/fullchain.pem;
    ssl_certificate_key {CERT_DIR}/privkey.pem;
    {routes}
}}
"""
    return text.encode()


def replace_site(data):
    fd, name = tempfile.mkstemp(prefix=".fti-net-org-", dir=SITE.parent)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(data)
            os.fchmod(out.fileno(), 0o600)
        os.replace(name, SITE)
    finally:
        Path(name).unlink(missing_ok=True)


def reload_nginx():
    run("nginx", "-t")
    run("systemctl", "reload", "nginx")


def check_webroot():
    folder = WEBROOT / ".well-known/acme-challenge"
    with tempfile.NamedTemporaryFile(dir=folder, prefix="fti-") as probe:
        token = Path(probe.name).name
        probe.write(token.encode())
        probe.flush()
        os.fchmod(probe.fileno(), 0o644)
        for domain in DOMAINS:
            result = run("curl", "--noproxy", "*", "--resolve", f"{domain}:80:127.0.0.1",
                         "--retry", "3", "--retry-delay", "1", "--retry-all-errors",
                         "-fsS", "--max-time", "10", f"http://{domain}/.well-known/acme-challenge/{token}",
                         stdout=subprocess.PIPE)
            if result.stdout != token.encode():
                raise ValueError(f"Nginx did not serve the certificate challenge for {domain}.")


def verify_https():
    for domain in DOMAINS:
        curl = ["curl", "--noproxy", "*", "--resolve", f"{domain}:443:127.0.0.1",
                "--retry", "2", "--retry-delay", "1", "--retry-all-errors",
                "--fail", "--silent", "--show-error", "--max-time", "20"]
        def get(path):
            # Do not follow a redirect to another site or accept a welcome page as a working panel.
            response = run(*curl, "--write-out", "\\n%{http_code}", f"https://{domain}{path}", capture_output=True)
            data, status = response.stdout.rsplit(b"\n", 1)
            if status != b"200":
                raise ValueError(f"{domain}{path} returned HTTP {status.decode()}.")
            return data

        if not is_fti(json.loads(get("/api/config"))):
            raise ValueError(f"{domain} did not return the expected FTI mainnet contract configuration.")
        for route in ("/", "/app/", "/token/"):
            page = get(route).lower()
            if b"<html" not in page or b"welcome to nginx!" in page:
                raise ValueError(f"{domain}{route} did not return an FTI web page.")
        print(f"OK https://{domain}/  https://{domain}/app/", flush=True)


def install():
    if os.geteuid() != 0:
        raise ValueError("Run in the FTI server terminal as root.")
    lock = open("/run/lock/fti-public-net-org.lock", "a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    validate_dns()
    dump = run("nginx", "-T", stdout=subprocess.PIPE, text=True).stdout
    routes = existing_routes(dump)
    if routes is None:
        routes = app_routes()
    if SITE.is_symlink():
        raise ValueError(f"Refusing to replace the symbolic link {SITE}.")
    previous = SITE.read_bytes() if SITE.exists() else None
    if previous is not None and not previous.startswith((MARKER + "\n").encode()):
        raise ValueError(f"Review the existing unmanaged file {SITE}.")
    if not shutil.which("certbot"):
        run("apt-get", "update")
        run("apt-get", "install", "-y", "certbot")
    for directory in (WEBROOT, WEBROOT / ".well-known", WEBROOT / ".well-known/acme-challenge"):
        directory.mkdir(exist_ok=True, parents=True)
        directory.chmod(0o755)
    Path("/var/backups").mkdir(exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix="fti-public-net-org-", dir="/var/backups"))
    if previous is not None:
        (stage / "previous.conf").write_bytes(previous)
    print(f"Nginx backup directory: {stage}", flush=True)
    changed = False
    try:
        if previous is None:
            changed = True
            replace_site(config())
            reload_nginx()
        check_webroot()
        run("certbot", "certonly", "--webroot", "-w", str(WEBROOT), "--cert-name", CERT_NAME,
            "--keep-until-expiring", "--deploy-hook", "nginx -t && systemctl reload nginx",
            "-d", DOMAINS[0], "-d", DOMAINS[1])
        # With no installed app yet, give both names valid HTTPS and a truthful service status.
        final = config(routes or MAINTENANCE)
        if SITE.read_bytes() != final:
            changed = True
            replace_site(final)
        reload_nginx()
    except BaseException:
        if changed:
            if previous is None:
                SITE.unlink(missing_ok=True)
            else:
                replace_site(previous)
            reload_nginx()
        raise
    timer = subprocess.run(["systemctl", "show", "-p", "LoadState", "--value", "certbot.timer"],
                           capture_output=True, text=True)
    if timer.stdout.strip() == "loaded":
        run("systemctl", "enable", "--now", "certbot.timer")
    if not routes:
        raise ValueError("HTTPS configured. FTI backend unavailable. Check systemctl status fti-continuity-web, then rerun.")
    try:
        verify_https()
    except ValueError as error:
        replace_site(config(MAINTENANCE))
        reload_nginx()
        raise ValueError(f"HTTPS configured. Showing the service notice because site verification failed: {error}") from None
    except (OSError, subprocess.CalledProcessError) as error:
        raise ValueError(f"HTTPS configured, but FTI page verification failed: {error}. "
                         "Check systemctl status fti-continuity-web and the Nginx error log.") from None


if __name__ == "__main__":
    try:
        install()
    except (ValueError, OSError, subprocess.CalledProcessError, KeyboardInterrupt) as exc:
        sys.exit(f"FTI domain setup: {exc}")
