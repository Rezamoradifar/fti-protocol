#!/usr/bin/env python3
"""Bind only the two FTI apex domains to the site's existing Nginx routes on the destination."""
import fcntl
import hashlib
import importlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from urllib.parse import urljoin, urlsplit

shared = importlib.import_module("enable-fti-public-domains")
IP = "206.206.125.201"
NAMES = ("ftiprotocol.net", "ftiprotocol.org")
MARKER = "# FTI apex aliases for the existing IP website"
BASENAME = "zzzz-fti-ip-site.conf"
WEBROOT = Path("/var/www/fti-ip-site-acme")
CERT_NAME = "fti-apex-206-206-125-201"
CERT = Path("/etc/letsencrypt/live") / CERT_NAME
LOCK = "/run/lock/fti-ip-site.lock"
REDIRECTS = {301, 302, 303, 307, 308}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def output(*args):
    return subprocess.check_output(args, text=True, timeout=20)


def probe(url, host_ip=None):
    target = urlsplit(url)
    args = ["curl", "-4", "--noproxy", "*", "-sS", "--connect-timeout", "4", "--max-time", "12"]
    if host_ip:
        port = 443 if target.scheme == "https" else 80
        args += ["--resolve", f"{target.hostname}:{port}:{host_ip}"]
    p = subprocess.run([*args, "-w", "\\n%{http_code}\\n%{redirect_url}\\n%{content_type}", url],
                       capture_output=True)
    if p.returncode:
        return 0, "", "", b""
    body, status, location, mime = p.stdout.rsplit(b"\n", 3)
    return int(status), location.decode(errors="replace"), mime.decode(errors="replace"), body


def page_id(body, mime):
    if "html" not in mime.lower() or not body.strip():
        return None
    if re.search(rb"<title>\s*(?:Welcome to nginx!|Apache2 (?:Debian|Ubuntu) Default Page)", body, re.I):
        return None
    title = re.search(rb"<title\b[^>]*>\s*(.+?)\s*</title>", body, re.I | re.S)
    return re.sub(rb"\s+", b" ", title[1].strip()).lower() if title else hashlib.sha256(body).digest()


def source_site():
    url = f"http://{IP}/"
    for _ in range(5):
        code, location, mime, body = probe(url)
        if code in REDIRECTS and location:
            url = urljoin(url, location)
            dest = urlsplit(url)
            require(dest.hostname == IP and not dest.username and not dest.password and
                    (dest.scheme, dest.port) in {("http", None), ("http", 80), ("https", None), ("https", 443)},
                    "The IP redirects to another host or port. Identify the intended main site first.")
            if dest.scheme == "https":
                # Certificate names often exclude the numeric IP. Identify its TLS listener
                # from Nginx and validate the issued certificate on each new hostname.
                return 443, None
            continue
        identity = page_id(body, mime)
        require(code == 200 and identity, f"IP website returned HTTP {code} or a placeholder. No aliases installed.")
        return 80, identity
    raise ValueError("The IP website has a redirect loop.")


def listener(block, port):
    specs = [words[1:] for words, _, _ in block if words[0] == "listen"] or [["80"]]
    result = []
    for address, *options in specs:
        if address == IP and port == 80:
            address = IP + ":80"
        if address not in (str(port), "*:" + str(port), "0.0.0.0:" + str(port), f"{IP}:{port}"):
            continue
        require("proxy_protocol" not in options and "quic" not in options,
                "This Nginx listener uses an external load balancer or QUIC. Review its binding first.")
        result.append((address.startswith(IP + ":"), address, "default_server" in options or "default" in options))
    return max(result) if result else None


def inventory(dump):
    parts = re.split(r"(?m)^# configuration file (.+):\r?\n", dump)
    files = {Path(path): source for path, source in zip(parts[1::2], parts[2::2])}
    require(files, "Nginx did not report its active configuration files.")
    main = next(iter(files))

    def walk(file, content, http):
        for words, _, body in shared.directives(content):
            if words == ["http"] and not http and body is not None:
                yield from walk(file, body, True)
            elif words == ["server"] and http and body is not None:
                block = list(shared.directives(body))
                names = [n.lower() for w, _, _ in block if w[0] == "server_name" for n in w[1:]]
                yield file, names, block
            elif words[0] == "include" and len(words) == 2:
                pattern = str(main.parent / words[1])
                for included in sorted(p for p in files if p.match(pattern)):
                    yield from walk(included, files[included], http)

    return list(walk(main, files[main], False))


def select(blocks, port, optional=False, default_only=False):
    candidates = []
    for filename, names, block in blocks:
        listen = listener(block, port)
        if listen:
            candidates.append((listen, filename, names, block))
    if not candidates and optional:
        return None
    require(candidates, f"No IPv4 Nginx site listens on port {port}.")
    specific = max(row[0][0] for row in candidates)
    group = [row for row in candidates if row[0][0] == specific]
    matches = [] if default_only else [row for row in group if IP in row[2]]
    require(len(matches) <= 1, f"Multiple Nginx sites claim {IP}:{port}.")
    return (matches or [row for row in group if row[0][2]] or group)[0]


def choose_path(dump):
    for directory, pattern in (("/etc/nginx/sites-enabled", "*"), ("/etc/nginx/conf.d", "*.conf")):
        path = Path(directory)
        if path.is_dir() and re.search(r"(?m)^\s*include\s+" + re.escape(str(path / pattern)) + r"\s*;", dump):
            return path / BASENAME
    raise ValueError("The active Nginx configuration has no standard vhost include. No changes were made.")


def render(http_listen, tls_listen, routes, tls):
    return render_aliases(http_listen, tls_listen, routes, NAMES, MARKER, WEBROOT, CERT if tls else None)


def render_aliases(http_listen, tls_listen, routes, domains, marker, webroot, certificate):
    names = " ".join(domains)
    config = f"""{marker}
server {{
    listen {http_listen};
    server_name {names};
    location ^~ /.well-known/acme-challenge/ {{ root {webroot}; default_type text/plain; }}
    location / {{ return 301 https://$host$request_uri; }}
}}
"""
    if certificate is not None:
        config += f"""server {{
    listen {tls_listen} ssl;
    server_name {names};
    ssl_certificate {certificate}/fullchain.pem;
    ssl_certificate_key {certificate}/privkey.pem;
    {routes}
}}
"""
    return config.encode()


def write(path, data, mode=0o644):
    if data is None:
        path.unlink(missing_ok=True)
        return
    fd, name = tempfile.mkstemp(prefix=".fti-apex-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
            os.fchmod(stream.fileno(), mode)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def reload():
    shared.run("nginx", "-t")
    shared.run("systemctl", "reload", "nginx")


def wait_for(check, reason):
    for i in range(10):
        if check():
            return
        if i < 9:
            time.sleep(0.35)
    raise ValueError(reason)


def verify_site(host, identity):
    url = f"https://{host}/"
    for _ in range(5):
        code, location, mime, body = probe(url, IP)
        if code in REDIRECTS and location:
            url = urljoin(url, location)
            dest = urlsplit(url)
            require(dest.scheme == "https" and dest.hostname == host and dest.port in (None, 443),
                    f"{host} redirects outside its HTTPS origin.")
            continue
        actual = page_id(body, mime)
        require(code == 200 and actual and (identity is None or actual == identity),
                f"{host} does not serve the expected IP website (HTTP {code}).")
        return
    raise ValueError(f"{host} has a redirect loop.")


def addresses_for(host):
    try:
        return {row[4][0] for row in socket.getaddrinfo(host, 80, type=socket.SOCK_STREAM)}
    except socket.gaierror:
        return set()


def install():
    require(os.geteuid() == 0, "Run this command as root on " + IP)
    addrs = json.loads(output("ip", "-j", "-4", "addr", "show"))
    require(any(a.get("local") == IP for row in addrs for a in row.get("addr_info", [])),
            f"The destination IPv4 {IP} is not assigned to this server.")
    if not shutil.which("nginx") or subprocess.run(["systemctl", "is-active", "--quiet", "nginx"]).returncode:
        subprocess.run(["ss", "-ltnp", "( sport = :80 or sport = :443 )"])
        raise ValueError("Nginx is not the active system web server. The listeners above identify the existing site.")
    baseline = source_site()
    port, identity = baseline
    dump = output("nginx", "-T")
    path = choose_path(dump)
    require(not path.is_symlink(), "Refusing to overwrite an existing vhost link.")
    previous = path.read_bytes() if path.exists() else None
    require(previous is None or previous.startswith((MARKER + "\n").encode()), "Existing unmanaged vhost file.")
    blocks = [row for row in inventory(dump) if row[0].resolve() != path.resolve()]
    http = select(blocks, 80)
    tls = select(blocks, 443, optional=True)
    source = http if port == 80 else tls
    require(source is not None, "No Nginx HTTPS site matches the IP redirect.")
    if port == 443 and IP not in source[2] and any(n not in ("_", "") for n in source[2]):
        canonical = next((name for name in source[2] if re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", name)), None)
        require(canonical, "The existing HTTPS site could not be identified by name.")
        code, _, mime, body = probe(f"https://{canonical}/", IP)
        identity = page_id(body, mime)
        require(code == 200 and identity,
                f"The IP's default HTTPS site in {source[1]} could not be verified.")
    claims = [(file, set(names).intersection(NAMES)) for file, names, _ in blocks if set(names).intersection(NAMES)]
    if claims:
        if identity and set.union(*(names for _, names in claims)) == set(NAMES):
            try:
                for host in NAMES:
                    verify_site(host, identity)
            except ValueError:
                pass
            else:
                state = "FTI_DOMAINS_ACTIVE" if all(addresses_for(h) == {IP} for h in NAMES) else "FTI_HTTPS_READY_DNS_PENDING"
                print(state, *NAMES, IP)
                return state.endswith("PENDING")
        raise ValueError("Existing domain configuration requires review: " +
                         ", ".join(sorted({str(file) for file, _ in claims})))
    excluded = {"listen", "server_name", "ssl_certificate", "ssl_certificate_key", "ssl_stapling_file"}
    routes = "\n".join(raw for words, raw, _ in source[3] if words[0] not in excluded)
    require(routes and not re.search(r"\bssl_reject_handshake\s+on\s*;", routes), "The IP listener rejects hostnames.")
    h_listen = http[0][1]
    t_listen = tls[0][1] if tls else (f"{IP}:443" if http[0][0] else "443")
    challenge = WEBROOT / ".well-known/acme-challenge"
    for folder in (WEBROOT, challenge.parent, challenge):
        require(not folder.is_symlink(), "Unexpected ACME directory link.")
        folder.mkdir(parents=True, exist_ok=True, mode=0o755)
    token = "fti-probe-" + secrets.token_hex(16)
    file = challenge / token
    changed = False
    expected = previous
    def switch(data):
        nonlocal changed, expected
        require(not path.is_symlink() and (path.read_bytes() if path.exists() else None) == expected,
                "The domain vhost changed during installation.")
        write(path, data)
        expected = data
        changed = True
        configured = inventory(output("nginx", "-T"))
        for number in (80, 443):
            old = select(blocks, number, optional=True, default_only=True)
            new = select(configured, number, optional=True, default_only=True)
            require(not old or (new and old[1:3] == new[1:3]),
                    f"The new vhost would take over the default on port {number}.")
        reload()

    try:
        with file.open("xb") as stream:
            stream.write(token.encode())
            os.fchmod(stream.fileno(), 0o644)
        have_cert = all((CERT / name).is_file() for name in ("fullchain.pem", "privkey.pem"))
        stage = render(h_listen, t_listen, routes, have_cert)
        if stage != previous:
            switch(stage)
        # A new name-based vhost must not displace the existing IP site as the default.
        require(source_site() == baseline, "Adding the names changed the site's default route.")
        for host in NAMES:
            url = f"http://{host}/.well-known/acme-challenge/{token}"
            wait_for(lambda: probe(url, IP)[3] == token.encode(),
                     f"The {host} HTTP alias did not answer on this server.")
        ready = True
        for host in NAMES:
            addresses = addresses_for(host)
            url = f"http://{host}/.well-known/acme-challenge/{token}"
            if addresses != {IP}:
                print(f"{host}: DNS currently reports {sorted(addresses)}", flush=True)
                ready = False
            else:
                status, _, _, data = probe(url)
                require(status == 200 and data == token.encode(),
                        f"DNS points here but the public HTTP certificate challenge for {host} returned {status}.")
        if not ready:
            print("FTI_HTTP_READY_DNS_PENDING", flush=True)
            return True
        if not shutil.which("certbot"):
            require(shutil.which("apt-get"), "Install Certbot for this operating system and rerun.")
            shared.run("apt-get", "update")
            shared.run("apt-get", "install", "-y", "certbot")
        shared.run("certbot", "certonly", "--webroot", "-w", str(WEBROOT), "--cert-name", CERT_NAME,
                   "--keep-until-expiring", "--deploy-hook", "nginx -t && systemctl reload nginx",
                   "-d", NAMES[0], "-d", NAMES[1])
        final = render(h_listen, t_listen, routes, True)
        if final != stage:
            switch(final)
            for host in NAMES:
                wait_for(lambda: probe(f"https://{host}/", IP)[0] in {200, *REDIRECTS},
                         f"{host}: the new HTTPS certificate or route did not become available.")
        for host in NAMES:
            verify_site(host, identity)
        require(source_site() == baseline, "The final binding changed the original IP website.")
    except BaseException:
        if changed and not path.is_symlink() and path.is_file() and path.read_bytes() == expected:
            write(path, previous)
            reload()
        raise
    finally:
        file.unlink(missing_ok=True)
    print("FTI_DOMAINS_ACTIVE", *NAMES, IP, flush=True)
    return False


if __name__ == "__main__":
    try:
        require(sys.argv[1:] in ([], ["--wait-dns"]), "Use --wait-dns to wait for DNS after binding the domains.")
        with open(LOCK, "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            pending = install()
            if pending and sys.argv[1:] == ["--wait-dns"]:
                print("HTTP aliases are staged. Waiting up to 90 minutes for DNS; keep this terminal open.", flush=True)
                deadline = time.monotonic() + 5400
                while pending and time.monotonic() < deadline:
                    time.sleep(30)
                    if all(addresses_for(host) == {IP} for host in NAMES):
                        pending = install()
            if pending:
                sys.exit("DNS is still pending. The server binding is staged; rerun after DNS updates.")
    except (OSError, ValueError, subprocess.SubprocessError, KeyboardInterrupt) as error:
        sys.exit("FTI: " + str(error))
