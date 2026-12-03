import hashlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import addon_update as a
from update import is_metadata_url, release_url

class AddonTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        private, self.key = self.root / "private.pem", self.root / "public.pem"
        self.private = private
        subprocess.run(["openssl","ecparam","-name","prime256v1","-genkey","-noout","-out",str(private)], check=True)
        subprocess.run(["openssl","pkey","-in",str(private),"-pubout","-out",str(self.key)], check=True)
        self.tag = "wifi-v1.0.0"
        self.payload = b"test only"
        self.m = dict(schema=1,kind=a.ADDON,tag=self.tag,asset=a.ASSET,size=len(self.payload),
                      sha256=hashlib.sha256(self.payload).hexdigest(),appliance_build="LAB-01")
        self.args = ["--tag",self.tag,"--installed","v0.0.0","--key",str(self.key),"--appliance-build","LAB-01"]
        self.bundle_url = release_url(self.tag,a.ASSET)
        self.target = self.root / "openngfw-wifi-wifi-v1.0.0.tar.gz"

    def cli(self, *, bad_sig=False, bad_payload=False, download=False, duplicate=False, draft=False, args=None):
        data = json.dumps(self.m).encode()
        if duplicate:
            data = b'{"schema":1,' + data[1:]
        sig = subprocess.run(["openssl","dgst","-sha256","-sign",str(self.private)],input=data,check=True,capture_output=True).stdout
        if bad_sig:
            sig = bytes([sig[0] ^ 1]) + sig[1:]
        urls = {release_url(self.tag,name): blob for name,blob in
                ((a.ASSET,self.payload),(a.MANIFEST,data),(a.SIGNATURE,sig))}
        assets = [dict(name=url.rsplit("/",1)[1],size=len(blob),state="uploaded",
                       browser_download_url=url) for url,blob in urls.items()]
        urls[a.ADDON_API+self.tag] = json.dumps(dict(tag_name=self.tag,draft=draft,prerelease=False,assets=assets)).encode()
        if bad_payload:
            urls[self.bundle_url] = b"TEST ONLY"
        args = (self.args if args is None else args) + (["--download-to",str(self.root)] if download else [])
        with patch("update.fetch", side_effect=lambda url: io.BytesIO(urls[url])) as fetch:
            code = a.main(args)
        return code, [c.args[0] for c in fetch.call_args_list]

    def test_check_is_opt_in_and_never_fetches_archive(self):
        code,calls = self.cli()
        self.assertEqual(code,0)
        self.assertNotIn(self.bundle_url,calls)
        self.assertFalse(self.target.exists())
    def test_verified_download_no_replace(self):
        self.assertEqual(self.cli(download=True)[0],0)
        self.assertEqual(self.target.read_bytes(),self.payload)
        self.assertEqual(self.cli(download=True)[0],1)
        self.assertEqual(self.target.read_bytes(),self.payload)
    def test_incompatible_build_and_kind(self):
        for field,val in (("appliance_build","LAB-02"),("kind","openngfw-apps")):
            previous = self.m[field]
            self.m[field] = val
            code,calls = self.cli(download=True)
            self.assertEqual(code,1)
            self.assertNotIn(self.bundle_url,calls)
            self.m[field] = previous
    def test_bad_signature_duplicate_manifest_or_draft(self):
        for flags in (dict(bad_sig=True),dict(duplicate=True),dict(draft=True)):
            code,calls = self.cli(download=True,**flags)
            self.assertEqual(code,1)
            self.assertNotIn(self.bundle_url,calls)
    def test_wrong_bytes(self):
        self.assertEqual(self.cli(download=True,bad_payload=True)[0],1)
        self.assertFalse(self.target.exists())
    def test_only_exact_wifi_tag_and_no_downgrade(self):
        for idx,val in ((1,"v1.0.0"),(1,"wifi-v1.0.0?x"),(3,"v1.0.0")):
            args=self.args[:]
            args[idx]=val
            self.assertEqual(self.cli(args=args),(1,[]))
        self.assertTrue(is_metadata_url(a.ADDON_API+"wifi-v1.0.0"))
        self.assertFalse(is_metadata_url(a.ADDON_API+"wifi-v1.0.0?x"))
