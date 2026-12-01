import hashlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from urllib import request
from update import API, ASSET, MANIFEST, SIGNATURE, GitHubRedirect, main, release_url
from urllib.error import HTTPError
from unittest.mock import patch

class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.private = self.root / "test-private.pem"
        self.public = self.root / "test-public.pem"
        subprocess.run(["openssl", "ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", str(self.private)], check=True, capture_output=True)
        subprocess.run(["openssl", "pkey", "-in", str(self.private), "-pubout", "-out", str(self.public)], check=True, capture_output=True)
        self.bundle = b"offline updater fixture"
        self.m = dict(schema=1, tag="v1.2.3", kind="openngfw-apps", asset=ASSET,
                      size=len(self.bundle), sha256=hashlib.sha256(self.bundle).hexdigest())
        self.raw = json.dumps(self.m).encode()
        self.sig = subprocess.run(["openssl", "dgst", "-sha256", "-sign", str(self.private)],
                                  input=self.raw, check=True, capture_output=True).stdout

    def cli(self, method="valid", download_arg=True):
        rows = {ASSET: self.bundle, MANIFEST: self.raw, SIGNATURE: self.sig}
        if method == "bad-signature":
            rows[SIGNATURE] = bytes([self.sig[0] ^ 1]) + self.sig[1:]
        args = ["--installed", "v1.2.2", "--key", str(self.public)]
        if download_arg:
            args += ["--download-to", str(self.root)]
        if method == "older":
            args[1] = "v1.2.4"
        urls = {release_url(self.m["tag"], n): b for n,b in rows.items()}
        assets = [dict(name=n, size=len(b), state="uploaded",
                       browser_download_url=release_url(self.m["tag"], n)) for n,b in rows.items()]
        urls[API] = json.dumps(dict(tag_name=self.m["tag"], draft=False, prerelease=False, assets=assets)).encode()
        if method == "bad-bundle":
            urls[release_url(self.m["tag"], ASSET)] = b"X" + self.bundle[1:]
        def simulate(url):
            if method == "empty":
                raise HTTPError(url, 404, "fixture", {}, None)
            return io.BytesIO(urls[url])
        with patch("update.fetch", side_effect=simulate) as stub:
            code = main(args)
            return code, [c.args[0] for c in stub.call_args_list]

    @property
    def target(self):
        return self.root / "openngfw-apps-v1.2.3.tar.gz"

    def test_check(self):
        code, calls = self.cli(download_arg=False)
        self.assertEqual(code, 0)
        self.assertNotIn(release_url(self.m["tag"], ASSET), calls)
        self.assertFalse(self.target.exists())

    def test_verified_download(self):
        code, _ = self.cli()
        self.assertEqual(code, 0)
        self.assertEqual(self.target.read_bytes(), self.bundle)

    def test_bad_signature(self):
        code, calls = self.cli("bad-signature")
        self.assertEqual(code, 1)
        self.assertNotIn(release_url(self.m["tag"], ASSET), calls)

    def test_bad_bundle(self):
        code, _ = self.cli("bad-bundle")
        self.assertEqual(code, 1)
        self.assertFalse(self.target.exists())

    def test_older_release(self):
        code, calls = self.cli("older")
        self.assertEqual((code, calls), (0, [API]))

    def test_no_release(self):
        code, calls = self.cli("empty")
        self.assertEqual((code, calls), (0, [API]))

    def test_existing_file_is_not_overwritten(self):
        self.target.write_bytes(b"original")
        code, _ = self.cli()
        self.assertEqual(code, 1)
        self.assertEqual(self.target.read_bytes(), b"original")

    def test_redirect_allowlist(self):
        handler = GitHubRedirect()
        req = request.Request(release_url(self.m["tag"], ASSET))
        self.assertIsNotNone(handler.redirect_request(req, None, 302, "", {},
            "https://release-assets.githubusercontent.com/fixture"))
        for url in ("https://example.com/fixture", "http://release-assets.githubusercontent.com/a",
                    "https://release-assets.githubusercontent.com:8443/a"):
            with self.assertRaises(ValueError):
                handler.redirect_request(req, None, 302, "", {}, url)

if __name__ == "__main__":
    unittest.main(verbosity=2)
