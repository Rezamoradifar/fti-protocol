"""Check the real incremental package against its matching installed release."""
import gzip
from pathlib import Path
import runpy
import tempfile
import unittest
import zipfile


REPO = Path(__file__).resolve().parents[1]
STUDIO = REPO / 'delivery/fti-studio-20261214.pyz'
DIRECT = REPO / 'delivery/fti-direct-20261214.pyz'


class LandingUpdate(unittest.TestCase):
    def test_only_public_pages_change_and_are_recoverable(self):
        install = runpy.run_path(str(DIRECT))
        home, web = install['HOME'], install['PANEL']
        with tempfile.TemporaryDirectory() as work, zipfile.ZipFile(DIRECT) as update:
            root, backup = Path(work) / 'fixture', Path(work) / 'backup'
            with zipfile.ZipFile(STUDIO) as previous:
                for name in previous.namelist():
                    if name.startswith('payload/'):
                        dst = root / name.removeprefix('payload/')
                        dst.parent.mkdir(exist_ok=True, parents=True)
                        dst.write_bytes(previous.read(name))

            def read(url):
                for name, routes in install['ROUTES'].items():
                    if url in routes:
                        return (root / name).read_bytes()
                self.assertTrue(url.startswith('/assets/'))
                return (root / 'landing/dist' / url[1:]).read_bytes()

            def run(mode, handler=read):
                install['deploy'](update, root, backup, mode, handler, lambda: root)

            old = {f: f.read_bytes() for f in root.rglob('*') if f.is_file()}
            run('check')
            run('apply')
            run('apply')
            self.assertIn(b'data-first-view', read('/'))
            for name in install['ROUTES']:
                if name == web:
                    continue
                page = (root / name).read_bytes()
                self.assertNotIn(b'fti-boot', page)
                self.assertEqual(page, gzip.decompress((root / (name + '.gz')).read_bytes()))
            self.assertTrue(all(f.read_bytes() == data for f, data in old.items()
                                if f.is_relative_to(root / 'web')))
            run('restore')
            self.assertTrue(all(f.read_bytes() == data for f, data in old.items()))

            def bad_route(url):
                if url == '/roadmap/' and read('/') != old[root / home]:
                    return b'Unexpected content'
                return read(url)

            with self.assertRaisesRegex(RuntimeError, 'Route did not serve expected'):
                run('apply', bad_route)
            self.assertTrue(all(f.read_bytes() == data for f, data in old.items()))
            (root / home).write_bytes(b'Subsequent release')
            with self.assertRaisesRegex(RuntimeError, 'version has changed'):
                run('apply')
            self.assertEqual((root / home).read_bytes(), b'Subsequent release')


if __name__ == '__main__':
    unittest.main()
