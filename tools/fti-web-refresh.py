#!/usr/bin/env python3
"""Build a static-only, versioned FTI web release or apply its zipapp.

Build in an isolated checkout with npm run build:web, then
FTI_STATIC_SERVICES=1 npm --prefix landing run build, then
python3 tools/fti-web-refresh.py --pack PREVIOUS_PUBLIC_SNAPSHOT OUTPUT.pyz.
For the public pages alone, use --pack-landing STUDIO_ZIPAPP OUTPUT.pyz
after building with FTI_STATIC_SERVICES=1. On the VPS use the pinned zipapp. No Node installation,
wallet access, DNS changes, restarts or contract calls are required there.
"""
import argparse
import fcntl
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

UNIT = 'fti-continuity-web.service'
BASE = 'http://127.0.0.1:3110'
BACKUP = Path('/var/backups/fti-web-refresh')
OLD = 'fti-member-boot-041226b7fedc9f323021'
HOME = 'landing/dist/index.html'
PANEL = 'web/index.html'
ROUTES = {PANEL: ['/app/', '/token/', '/admin/'], HOME: ['/']}
for name in ['token-site', 'whitepaper', 'roadmap']:
    ROUTES['landing/dist/' + name + '/index.html'] = ['/' + name + '/']
SHELLS = {PANEL: '54703bfdb5df5f583f0265519fa00055f9e33607398f23331b519cd036c9bd83',
          HOME: '062a1e81cc842709169a5ba271cd2741611e73de65fd2d25fbd7d841a45bcb7b'}
DOCUMENT = '41f0b6fd5ba5d188455a0d8fd6b61df05985cfcee20c3b5e2f0650a03fd6c76b'


def check(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def packed_hash(files):
    return digest(json.dumps({k: digest(v) for k, v in files.items()}, sort_keys=True).encode())


def brotli(data):
    return subprocess.run(['node', '-e', "const fs=require('node:fs');process.stdout.write("
                           "require('node:zlib').brotliCompressSync(fs.readFileSync(0)))"],
                          input=data, capture_output=True, check=True).stdout


def pack(previous, output):
    root = Path(__file__).resolve().parents[1]
    web, land = root / 'web', root / 'landing/dist'
    old = previous / OLD
    before, after, assets = {}, {}, {}
    for key, paths in ROUTES.items():
        before[key] = (previous / paths[0][1:] / 'index.html').read_bytes()
        check(digest(before[key]) == SHELLS.get(key, DOCUMENT), 'Wrong baseline: ' + key)
        if key != PANEL:
            after[key] = (root / key).read_bytes()
            check(b'data-fti-customer-entry' not in after[key], 'Build with FTI_STATIC_SERVICES=1')
    check(digest((old / 'app.js').read_bytes()) ==
          'f832a234a804f4c25b75198f66c34a0c3f927ccd65ba89785ecc371eb9e011ac', 'Wrong baseline JS')
    check(digest((old / 'workspace.css').read_bytes()) ==
          '52fbb5a231f7e8e92219c08d7c2dde45f3661f24c5cc15b1c828869c35c6b62d', 'Wrong baseline CSS')
    panel = {k: (web / k).read_bytes() for k in (
        'app.js', 'app.js.LEGAL.txt', 'vendor/ethers.js', 'vendor/walletconnect.js',
        'vendor/walletconnect.js.LEGAL.txt')}
    for key in ['entry.js', 'boot-guard.js']:
        panel[key] = (old / key).read_bytes()
    check(b'installReferralContext' in panel['entry.js'], 'Missing referral bootstrap')
    # Preserve the deployed font URLs and the installed fallback on the same origin.
    skin = (web / 'app.css').read_bytes()
    panel['workspace.css'] = (old / 'workspace.css').read_bytes() + b'\n' + skin
    for key in re.findall(rb'url\(["\x27]?\./(assets/[\w.-]+)', skin):
        panel[key.decode()] = (web / key.decode()).read_bytes()
    folder = 'fti-studio-' + packed_hash(panel)[:20]
    after[PANEL] = before[PANEL].replace(('/' + OLD + '/').encode(), ('/' + folder + '/').encode())
    check(after[PANEL] != before[PANEL] and b'fti-official-channel-' in after[PANEL],
          'Missing versioned workspace or channel script')
    for key, data in panel.items():
        assets['web/' + folder + '/' + key] = data
    for key, expected in json.loads((land / 'release.json').read_text())['files'].items():
        if key.startswith('assets/') and not key.endswith(('.gz', '.br')):
            data = (land / key).read_bytes()
            check(digest(data) == expected, 'Changed build output: ' + key)
            assets['landing/dist/' + key] = data
    for key, data in list(after.items()):
        after[key + '.br'] = brotli(data)
        after[key + '.gz'] = gzip.compress(data, mtime=0)
    contents = dict(assets, **after)
    write_package(output, contents, folder, 'all')


def pack_landing(studio, output):
    # Send only new assets and the four public HTML documents. This update
    # never replaces a wallet, account, admin or token-trading file.
    check(digest(studio.read_bytes()) ==
          '6cc832cbbd72f384c6de32b98c57ea20ebc423e6db738760e4670bbdf99eb235',
          'Expected the original 1cb463139386809e587e release')
    with zipfile.ZipFile(studio) as z:
        old = json.loads(z.read('manifest.json'))['hashes']
    dist = Path(__file__).resolve().parents[1] / 'landing/dist'
    contents = {}
    files = json.loads((dist / 'release.json').read_text())['files']
    for name, sha in files.items():
        key = 'landing/dist/' + name
        if key.removesuffix('.gz').removesuffix('.br') not in ROUTES:
            if not name.startswith('assets/') or name.endswith(('.gz', '.br')) or old.get(key) == sha:
                continue
        data = (dist / name).read_bytes()
        check(digest(data) == sha, 'Changed build output: ' + key)
        contents[key] = data
    for key in ROUTES:
        if key != PANEL:
            check(b'data-fti-customer-entry' not in contents[key], 'Build with FTI_STATIC_SERVICES=1')
            check(b'fti-boot' not in contents[key], 'Public loading card still present')
    check(b'data-first-view' in contents[HOME], 'Missing pre-rendered homepage')
    write_package(output, contents, '', 'landing')


def write_package(output, contents, folder, scope):
    marker = {'release': packed_hash(contents)[:20], 'dir': folder, 'scope': scope,
              'hashes': {k: digest(v) for k, v in contents.items()}}
    output.parent.mkdir(exist_ok=True, parents=True)
    with zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        def add(key, data):
            info = zipfile.ZipInfo(key)
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data, compresslevel=9)
        add('__main__.py', Path(__file__).read_bytes())
        add('manifest.json', json.dumps(marker, sort_keys=True).encode())
        for key in sorted(contents):
            add('payload/' + key, contents[key])
    print('PACKAGE_OK', marker['release'], digest(output.read_bytes()))


def service_root():
    cmd = ['systemctl', 'show', UNIT, '-p', 'MainPID', '-p', 'WorkingDirectory', '-p', 'ActiveState']
    props = dict(x.split('=', 1) for x in subprocess.check_output(cmd, text=True).splitlines() if '=' in x)
    pid = int(props.get('MainPID', '0'))
    check(pid > 1 and props.get('ActiveState') == 'active',
          'FTI web service not running here. Use the website VPS (vps-titan-5320).')
    root = Path(props['WorkingDirectory']).resolve()
    check(root.parent == Path('/opt/fti/releases') and Path('/proc', str(pid), 'cwd').resolve() == root,
          'Unexpected FTI release location')
    return root


def regular(path):
    check(path.resolve() == path and path.is_file() and not path.is_symlink(),
          'Expected regular file: ' + str(path))
    return path.read_bytes()


def atomic(path, data, mode=0o644, owner=None):
    check(path.resolve() == path and not path.is_symlink(), 'Unexpected path: ' + str(path))
    path.parent.mkdir(parents=True, mode=0o755, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        work = Path(out.name)
        try:
            if owner is not None:
                os.fchown(out.fileno(), *owner)
            os.fchmod(out.fileno(), mode)
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
            os.replace(work, path)
        finally:
            work.unlink(missing_ok=True)


def fetch(path):
    request = urllib.request.Request(BASE + path, headers={'Accept-Encoding': 'identity'})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=9) as r:
        check(r.status == 200 and r.url == BASE + path, 'Unexpected route: ' + path)
        return r.read()


def verify(entries, read, pages=ROUTES):
    for key, routes in pages.items():
        for route in routes:
            check(read(route) == entries[key], 'Route did not serve expected file: ' + route)


def deploy(z, root, backups, mode, read=fetch, current=service_root):
    manifest = json.loads(z.read('manifest.json'))
    contents = {}
    landing = manifest.get('scope') == 'landing'
    pages = {k: v for k, v in ROUTES.items() if not landing or k != PANEL}
    baseline = {k: SHELLS.get(k, DOCUMENT) for k in pages}
    allowed = ('landing/dist/assets/',)
    success = 'FTI_DIRECT_ACTIVE' if landing else 'FTI_STUDIO_ACTIVE'
    if landing:
        baseline = {k: 'e32538f8bd8316ed92e5be32536d3d8a00ce14c16a67e3ad655e67407ac91b53'
                    for k in pages}
        baseline[HOME] = '659d3ea544b527054eda2bfbf46090c76a1836642fe1a372cec34aa0725bd285'
    else:
        folder = manifest['dir']
        check(re.fullmatch(r'fti-studio-[0-9a-f]{20}', folder), 'Invalid release identifier')
        allowed += ('web/' + folder + '/',)
    shells = {key + ext for key in pages for ext in ('', '.gz', '.br')}
    for key, sha in manifest['hashes'].items():
        check(key in shells or key.startswith(allowed),
              'Unexpected file ' + key)
        check('..' not in Path(key).parts and (root / key).resolve() == root / key,
              'Invalid destination')
        contents[key] = z.read('payload/' + key)
        check(digest(contents[key]) == sha, 'Invalid checksum ' + key)
    release = packed_hash(contents)[:20]
    check(release == manifest['release'], 'Release checksum mismatch')
    saved = backups / (root.name + '-' + release)
    keys = [k + ext for k in pages for ext in ('.br', '.gz', '') if ext == '' or (root / (k + ext)).exists()]
    now = {k: regular(root / k) for k in keys}
    old = all(digest(now[k]) == baseline[k] for k in pages)
    installed = all(now[k] == contents[k] for k in keys)
    check(old or installed, 'The website version has changed. No files replaced.')
    verify(now, read, pages)
    if mode == 'check' or (mode == 'apply' and installed) or (mode == 'restore' and old):
        print(success if installed else 'FTI_PREFLIGHT_OK', release)
        return
    check(current() == root, 'The service release changed')
    if mode == 'apply':
        check(shutil.disk_usage(root).free >= 32 * 1024**2, 'Insufficient free space')
        check(saved.resolve() == saved, 'Unexpected backup location')
        saved.mkdir(parents=True, exist_ok=True, mode=0o700)
        for key in keys:
            dest = saved / key
            if not dest.exists():
                atomic(dest, now[key], 0o600)
            check(regular(dest) == now[key], 'Backup mismatch')
        print('BACKUP', saved, flush=True)
        for key, data in contents.items():
            if key in shells:
                continue
            path = root / key
            if not path.exists():
                atomic(path, data)
            check(regular(path) == data, 'Asset already exists with different content: ' + key)
            if path.suffix in ('.js', '.css'):
                compressed = Path(str(path) + '.gz')
                if not compressed.exists():
                    atomic(compressed, gzip.compress(data, compresslevel=9, mtime=0))
                check(gzip.decompress(regular(compressed)) == data, 'Incorrect gzip asset')
        # All first-paint assets are served before switching either entry point.
        for key, data in contents.items():
            if key in shells or key.endswith('.txt'):
                continue
            public_path = '/' + (key[4:] if key.startswith('web/') else key[len('landing/dist/'):])
            check(read(public_path) == data, 'Asset not served ' + public_path)
        goal = contents
    else:
        goal = {k: regular(saved / k) for k in keys}
        check(all(digest(goal[k]) == baseline[k] for k in pages), 'Invalid restore data')
    changed = []
    def replace(key, data):
        path = root / key
        meta = path.stat()
        atomic(path, data, stat.S_IMODE(meta.st_mode), (meta.st_uid, meta.st_gid))
    try:
        check(current() == root, 'The service release changed')
        for key in keys:
            check(regular(root / key) == now[key], 'The site changed concurrently')
            replace(key, goal[key])
            changed.append(key)
        verify(goal, read, pages)
        check(current() == root, 'The service release changed')
    except BaseException:
        for key in reversed(changed):
            if regular(root / key) == goal[key]:
                replace(key, now[key])
        verify(now, read, pages)
        print('FTI_ROLLBACK_OK', flush=True)
        raise
    print(success if mode == 'apply' else 'FTI_RESTORE_OK', release)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    task = parser.add_mutually_exclusive_group()
    task.add_argument('--pack', nargs=2, type=Path)
    task.add_argument('--pack-landing', nargs=2, type=Path)
    task.add_argument('--apply', action='store_true')
    task.add_argument('--restore', action='store_true')
    task.add_argument('--check', action='store_true')
    args = parser.parse_args()
    if args.pack:
        return pack(*args.pack)
    if args.pack_landing:
        return pack_landing(*args.pack_landing)
    check(os.geteuid() == 0, 'Run on the FTI website VPS as root')
    mode = 'apply' if args.apply else 'restore' if args.restore else 'check'
    with zipfile.ZipFile(sys.argv[0]) as z, open('/run/lock/fti-service-cutover.lock', 'a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        deploy(z, service_root(), BACKUP, mode)


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        sys.exit('FTI_STOP: ' + str(error))
