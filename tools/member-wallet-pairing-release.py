"""Install the WalletConnect approval fix on the current FTI member workspace."""

import argparse
import fcntl
import gzip
import os
from pathlib import Path
import subprocess
import sys

import fti_workspace_helpers as web


DIRECTORY = "fti-member-boot-041226b7fedc9f323021"
ORIGINS = (web.LOCAL, "https://ftiprotocol.net", "https://ftiprotocol.org")
APP_SHA = "f832a234a804f4c25b75198f66c34a0c3f927ccd65ba89785ecc371eb9e011ac"
ENTRY_SHA = "755250e64be958c29d837ddeb0bf825e410e7d6d9d6a0b38755dbe7e064af92f"
SDK_SHA = "63173775b6e9dcd32222c5841432cfe2b34532e8e40421c039346bc2afe2ad36"
HTML_SHA = "54703bfdb5df5f583f0265519fa00055f9e33607398f23331b519cd036c9bd83"


def change(data, old, new):
    web.require(data.count(old) == 1, "Unexpected workspace reference")
    return data.replace(old, new)


def original(directory, name, checksum):
    data, _ = web.regular(directory / name)
    web.require(web.sha(data) == checksum, "The installed version changed: " + name)
    return data


def updated_assets(directory):
    original(directory, "vendor/walletconnect.js", SDK_SHA)
    app = original(directory, "app.js", APP_SHA)
    # Equivalent to requestWalletAccounts in frontend/wallet-selector.js.
    app = change(app, b"async function ek(e,t=!1,a=t?5e3:6e4){", b"async function ek(e,t=!1,a){")
    app = change(app, b"return xC(n,t,a)}function tk(",
                 b"if(a===void 0){if(e.remote&&!t)return n;a=t?5e3:6e4}return xC(n,t,a)}function tk(")
    app_name = "app-wallet-" + web.sha(app)[:16] + ".js"
    entry = original(directory, "entry.js", ENTRY_SHA)
    entry = change(entry, b"import('./app.js')", ("import('./" + app_name + "')").encode())
    entry_name = "entry-wallet-" + web.sha(entry)[:16] + ".js"
    return {"app.js": (app_name, app), "entry.js": (entry_name, entry)}


def pages(current, assets):
    before = after = current
    for source, (name, _) in assets.items():
        old = f'"/{DIRECTORY}/{source}"'.encode()
        new = f'"/{DIRECTORY}/{name}"'.encode()
        before = before.replace(new, old)
        after = after.replace(old, new)
    web.require(web.sha(before) == HTML_SHA and current in (before, after),
                "The active workspace HTML changed")
    for source, (name, _) in assets.items():
        web.require(before.count(f'"/{DIRECTORY}/{source}"'.encode()) == 1 and
                    after.count(f'"/{DIRECTORY}/{name}"'.encode()) == 1, "Unexpected entry or preload")
    return before, after


def wire(node, data, suffix, decode=False):
    if suffix == ".gz":
        return gzip.decompress(data) if decode else gzip.compress(data, compresslevel=6, mtime=0)
    if suffix == ".br":
        function = "brotliDecompressSync" if decode else "brotliCompressSync"
        command = f"process.stdout.write(require('node:zlib').{function}(require('node:fs').readFileSync(0)))"
        return subprocess.run([node, "-e", command], input=data, capture_output=True, check=True).stdout
    return data


def page_changes(path, before, after, desired, node):
    changes = []
    for suffix in (".br", ".gz", ""):
        item = path.with_name(path.name + suffix)
        if suffix and not item.exists():
            continue
        data, info = web.regular(item)
        decoded = wire(node, data, suffix, decode=True)
        web.require(decoded in (before, after), "Unexpected contents: " + item.name)
        if decoded != desired:
            changes.append((item, data, wire(node, desired, suffix), info))
    return changes


def publish(directory, assets, node):
    for source, (name, data) in assets.items():
        for suffix in (".br", ".gz", ""):
            if not suffix or (directory / (source + suffix)).is_file():
                target = directory / (name + suffix)
                # A prior run may have used a different gzip/Brotli implementation.
                if suffix and target.exists():
                    existing, _ = web.regular(target)
                    web.existing_asset(target, existing)
                    web.require(wire(node, existing, suffix, True) == data, "Conflicting compressed asset")
                else:
                    web.publish_asset(target, wire(node, data, suffix))
        for origin in ORIGINS:
            web.served(f"{origin}/{DIRECTORY}/{name}", data, "js")


def install(mode):
    saved, root = web.service()
    node = web.node_executable(saved)
    directory = web.safe_path(root / "web" / DIRECTORY)
    index = root / "web/index.html"
    assets = updated_assets(directory)
    current, _ = web.regular(index)
    before, after = pages(current, assets)
    desired = before if mode == "restore" else after
    changes = page_changes(index, before, after, desired, node)
    for origin in ORIGINS:
        web.served(origin + "/app/", current)
    if mode == "check":
        print("FTI_WALLET_READY_TO_INSTALL" if changes else "FTI_WALLET_FIX_ACTIVE")
        return
    if mode == "apply":
        publish(directory, assets, node)
    web.require(web.service()[1] == root, "The active FTI release changed")
    attempted = []
    try:
        for path, data, updated, info in changes:
            attempted.append((path, data, updated))
            web.replace(path, data, updated, info)
        for origin in ORIGINS:
            web.served(origin + "/app/", desired)
    except BaseException:
        for path, data, updated in reversed(attempted):
            now, info = web.regular(path)
            if now == updated:
                web.replace(path, now, data, info)
        raise
    print("FTI_WALLET_FIX_ACTIVE" if mode == "apply" else "FTI_WALLET_FIX_RESTORED")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--apply", action="store_true")
    group.add_argument("--restore", action="store_true")
    args = parser.parse_args()
    try:
        web.require(os.geteuid() == 0, "Run on the FTI VPS as root")
        with open("/run/lock/fti-service-cutover.lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            install("apply" if args.apply else "restore" if args.restore else "check")
    except (RuntimeError, OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit("FTI: " + str(error))
