#!/usr/bin/env python3
"""Check and stage signed OpenNGFW application bundles. Never install them."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib import error, request
from urllib.parse import urlsplit

REPO = "ccaiccie/open-ngfw.net"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
ASSET = "openngfw-apps.tar.gz"
MANIFEST = "openngfw-update.json"
SIGNATURE = MANIFEST + ".sig"
LIMIT = 512 * 1024 * 1024
HOSTS = {"github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"}
ADDON_API = f"https://api.github.com/repos/{REPO}/releases/tags/"
VERSION = re.compile(r"v(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})")


def version(value):
    match = VERSION.fullmatch(value) if isinstance(value, str) else None
    if not match:
        raise ValueError("expected a stable vMAJOR.MINOR.PATCH tag")
    return tuple(map(int, match.groups()))


def is_metadata_url(url):
    return url == API or (url.startswith(ADDON_API + "wifi-") and
                          VERSION.fullmatch(url[len(ADDON_API + "wifi-"):]) is not None)


def trusted_url(url, hosts):
    u = urlsplit(url)
    if (u.scheme != "https" or u.hostname not in hosts or u.username is not None
            or u.password is not None or u.port not in (443, None) or u.fragment):
        raise ValueError("refusing a non-GitHub HTTPS endpoint")


class GitHubRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if is_metadata_url(req.full_url) or urlsplit(newurl).hostname == "github.com":
            raise ValueError("unexpected GitHub redirect")
        trusted_url(newurl, HOSTS - {"github.com"})
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url):
    trusted_url(url, {"api.github.com"} if is_metadata_url(url) else HOSTS)
    accept = "application/vnd.github+json" if is_metadata_url(url) else "application/octet-stream"
    req = request.Request(url, headers={"Accept": accept, "User-Agent": "OpenNGFW-update/1"})
    return request.build_opener(GitHubRedirect()).open(req, timeout=20)


def bounded(url, limit):
    with fetch(url) as res:
        data = res.read(limit + 1)
    if len(data) > limit:
        raise ValueError("GitHub response exceeded the size limit")
    return data


def verify_manifest(raw, signature, key):
    with tempfile.TemporaryDirectory(prefix="openngfw-signature-") as tmp:
        manifest = Path(tmp, MANIFEST)
        sig = Path(tmp, SIGNATURE)
        manifest.write_bytes(raw)
        sig.write_bytes(signature)
        p = subprocess.run(["openssl", "dgst", "-sha256", "-verify", str(key.resolve(strict=True)),
                            "-signature", str(sig), str(manifest)],
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=15)
    if p.returncode != 0:
        raise ValueError("manifest signature verification failed")


def release_url(tag, name):
    return f"https://github.com/{REPO}/releases/download/{tag}/{name}"


def inspect_release(installed, key):
    try:
        raw = bounded(API, 1024 * 1024)
    except error.HTTPError as exc:
        if exc.code == 404:
            print("No published stable release found. Nothing was downloaded.")
            return None
        raise
    metadata = json.loads(raw)
    tag = metadata["tag_name"]
    remote_version = version(tag)
    if metadata["draft"] is not False or metadata["prerelease"] is not False:
        raise ValueError("not a public stable release")
    if remote_version <= installed:
        print(f"No newer stable release. Latest GitHub tag: {tag}.")
        return None
    sizes = {}
    for item in metadata["assets"]:
        name = item["name"]
        if name not in {ASSET, MANIFEST, SIGNATURE}:
            continue
        size = item["size"]
        if (name in sizes or type(size) is not int or size <= 0 or item["state"] != "uploaded"
                or item["browser_download_url"] != release_url(tag, name)):
            raise ValueError("invalid release asset metadata")
        sizes[name] = size
    if set(sizes) != {ASSET, MANIFEST, SIGNATURE}:
        raise ValueError("release is missing required update assets")
    raw = bounded(release_url(tag, MANIFEST), 16384)
    signature = bounded(release_url(tag, SIGNATURE), 8192)
    if len(raw) != sizes[MANIFEST] or len(signature) != sizes[SIGNATURE]:
        raise ValueError("release manifest or signature length mismatch")
    verify_manifest(raw, signature, key)
    m = json.loads(raw)
    if (
        not isinstance(m, dict) or set(m) != {"schema", "tag", "kind", "asset", "size", "sha256"}
        or type(m["schema"]) is not int or m["schema"] != 1 or m["tag"] != tag
        or m["kind"] != "openngfw-apps" or m["asset"] != ASSET
        or type(m["size"]) is not int or not 0 < m["size"] <= LIMIT or m["size"] != sizes[ASSET]
        or not isinstance(m["sha256"], str) or not re.fullmatch(r"[a-f0-9]{64}", m["sha256"])
    ):
        raise ValueError("invalid signed manifest")
    return m


def download(m, directory, *, asset=ASSET, stem="openngfw-apps"):
    directory = directory.resolve(strict=True)
    target = directory / f"{stem}-{m['tag']}.tar.gz"
    sha = hashlib.sha256()
    count = 0
    with tempfile.TemporaryDirectory(prefix=".openngfw-download-", dir=directory) as tmp:
        stage = Path(tmp, "bundle")
        with fetch(release_url(m["tag"], asset)) as source, stage.open("xb") as f:
            while block := source.read(1024 * 1024):
                count += len(block)
                if count > m["size"]:
                    raise ValueError("bundle exceeds signed size")
                sha.update(block)
                f.write(block)
            if count != m["size"] or sha.hexdigest() != m["sha256"]:
                raise ValueError("download failed signed size/SHA-256 validation")
            f.flush()
            os.fsync(f.fileno())
        os.link(stage, target)
    return target


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--installed", required=True, help="Installed vMAJOR.MINOR.PATCH; v0.0.0 on first setup.")
    p.add_argument("--key", type=Path, required=True, help="Locally provisioned trusted public PEM; never download it in this tool.")
    p.add_argument("--download-to", type=Path, metavar="EXISTING_DIR", help="Download a verified bundle here; omit to check only.")
    a = p.parse_args(argv)
    try:
        installed = version(a.installed)
        if not a.key.is_file():
            raise ValueError("trusted public key file not found")
        result = inspect_release(installed, a.key)
        if result:
            print(f"Signed update available: {result['tag']} ({result['size']} bytes).")
            if a.download_to:
                path = download(result, a.download_to)
                print(f"Verified bundle saved to {path}. Nothing installed.")
        return 0
    except error.HTTPError as exc:
        print(f"Update refused: GitHub HTTP {exc.code}.", file=sys.stderr)
    except error.URLError:
        print("Update refused: could not establish a verified GitHub connection.", file=sys.stderr)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print(f"Update refused: {exc}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
