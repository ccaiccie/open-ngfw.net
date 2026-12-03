#!/usr/bin/env python3
"""Check or download an explicitly selected signed Wi-Fi add-on. Never install it."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.error import HTTPError, URLError

from update import ADDON_API, bounded, download, release_url, verify_manifest, version

ADDON = "openngfw-wifi"
ASSET = ADDON + ".tar.gz"
MANIFEST = ADDON + ".json"
SIGNATURE = MANIFEST + ".sig"
LIMIT = 64 * 1024 * 1024
BUILD = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")

def unique_object(pairs):
    data = dict(pairs)
    if len(pairs) != len(data):
        raise ValueError("manifest contains duplicate fields")
    return data

def inspect(tag, installed, build, key):
    candidate = version(tag.removeprefix("wifi-"))
    if tag != "wifi-" + ("v%d.%d.%d" % candidate):
        raise ValueError("expected a wifi-vMAJOR.MINOR.PATCH tag")
    if candidate <= installed:
        raise ValueError("add-on is not newer than the installed Wi-Fi version")
    if not BUILD.fullmatch(build):
        raise ValueError("invalid appliance build ID")
    metadata = json.loads(bounded(ADDON_API + tag, 1024 * 1024))
    if not isinstance(metadata, dict) or not isinstance(metadata.get("assets"), list):
        raise ValueError("invalid release metadata")
    if (metadata["tag_name"] != tag or metadata["draft"] is not False
            or metadata["prerelease"] is not False):
        raise ValueError("not the requested published Wi-Fi release")
    bounds = {ASSET: LIMIT, MANIFEST: 16384, SIGNATURE: 8192}
    sizes = {}
    for item in metadata["assets"]:
        if not isinstance(item, dict):
            raise ValueError("invalid asset metadata row")
        name = item["name"]
        if name not in bounds:
            continue
        size = item["size"]
        if (name in sizes or type(size) is not int or not 0 < size <= bounds[name]
                or item["state"] != "uploaded" or item["browser_download_url"] != release_url(tag, name)):
            raise ValueError("invalid add-on asset metadata")
        sizes[name] = size
    if set(sizes) != set(bounds):
        raise ValueError("release is missing required Wi-Fi add-on assets")
    raw = bounded(release_url(tag, MANIFEST), bounds[MANIFEST])
    sig = bounded(release_url(tag, SIGNATURE), bounds[SIGNATURE])
    if len(raw) != sizes[MANIFEST] or len(sig) != sizes[SIGNATURE]:
        raise ValueError("add-on manifest or signature length mismatch")
    verify_manifest(raw, sig, key)
    m = json.loads(raw, object_pairs_hook=unique_object)
    if (not isinstance(m, dict) or set(m) != {"schema","tag","kind","asset","size","sha256","appliance_build"}
            or type(m["schema"]) is not int or m["schema"] != 1 or m["tag"] != tag
            or m["kind"] != ADDON or m["asset"] != ASSET
            or type(m["size"]) is not int or m["size"] != sizes[ASSET]
            or not isinstance(m["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", m["sha256"])):
        raise ValueError("invalid signed Wi-Fi add-on manifest")
    if m["appliance_build"] != build:
        raise ValueError("this Wi-Fi add-on does not match the appliance build")
    return m

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", required=True, help="Published Wi-Fi tag: wifi-vMAJOR.MINOR.PATCH.")
    parser.add_argument("--installed", required=True, help="Installed Wi-Fi add-on version, or v0.0.0 if none.")
    parser.add_argument("--appliance-build", required=True, help="Exact build ID from the appliance inventory.")
    parser.add_argument("--key", type=Path, required=True, help="Separately provisioned trusted signing public key.")
    parser.add_argument("--download-to", type=Path, help="Existing local directory; omit to check only.")
    args = parser.parse_args(argv)
    try:
        if not args.key.is_file():
            raise ValueError("trusted public key file not found")
        m = inspect(args.tag, version(args.installed), args.appliance_build, args.key)
        print(f"Signed Wi-Fi add-on available: {m['tag']} for {args.appliance_build}.")
        if args.download_to:
            path = download(m, args.download_to, asset=ASSET, stem=ADDON)
            print(f"Verified Wi-Fi add-on saved to {path}. Nothing installed or enabled.")
        return 0
    except HTTPError as exc:
        print(f"Wi-Fi add-on refused: GitHub HTTP {exc.code}.", file=sys.stderr)
    except URLError:
        print("Wi-Fi add-on refused: could not establish a verified GitHub connection.", file=sys.stderr)
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as exc:
        print(f"Wi-Fi add-on refused: {exc}", file=sys.stderr)
    return 1

if __name__ == "__main__":
    sys.exit(main())
