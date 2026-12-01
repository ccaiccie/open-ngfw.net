# OpenNGFW update channel

This repository is the release channel for OpenNGFW application bundles, such as the management UI, tool links, dashboards and supported collectors. The channel is not a full appliance image or firewall firmware repository. Ubuntu, OPNsense and installed browsers keep their respective vendor update mechanisms.

**Status:** Update checker available for testing. No stable application bundle or production signing key has been published. No updater runs automatically on the appliance.

## Check or download

On a commissioned management host with Python 3.10+ and OpenSSL, run as a regular operator. No GitHub token is required for this public channel. Provision the release-signing public PEM on the appliance through a verified local process; don't fetch the trust key from the same channel at update time. Use the real installed application bundle version. Use `v0.0.0` only if no bundle is installed.

```sh
python3 update.py --installed v1.2.2 --key /etc/openngfw/update-signing.pem
```

To download an approved candidate for offline review, add `--download-to PATH`, where PATH is an existing operator-owned directory on a local filesystem that supports hard links. The tool checks GitHub's latest stable release, validates the signed manifest and, when downloading, requires the exact signed size and SHA-256. It never extracts the archive, replaces an existing file, changes firewall policy, installs anything or restarts services.

If the appliance is isolated, perform the check and download from an approved management workstation. Before using manually transferred files, retain and verify the original signed manifest and signature against the appliance's separately provisioned public key; don't rely solely on a copied checksum or filename. This preview CLI does not implement an offline import or apply operation.

## Release contract

A stable version uses a tag `vMAJOR.MINOR.PATCH`. Stage these three assets together, then review the release before publishing:

- `openngfw-apps.tar.gz`: application-only bundle, at most 512 MiB for this checker.
- `openngfw-update.json`: UTF-8 manifest with exactly the keys below. Size and SHA-256 must come from the exact bundle.
- `openngfw-update.json.sig`: raw detached OpenSSL SHA-256 signature over the exact unmodified manifest bytes from the separately controlled release-signing key.

```json
{"schema":1,"tag":"v1.2.3","kind":"openngfw-apps","asset":"openngfw-apps.tar.gz","size":123,"sha256":"REPLACE_WITH_64_LOWERCASE_HEX_DIGITS"}
```

The signer can use `openssl dgst -sha256 -sign /secure/path/release-private.pem -out openngfw-update.json.sig openngfw-update.json` with an RSA or ECDSA key. Never commit a private key, device configuration, credentials or diagnostic logs. Keep releases immutable when available, and do not replace a published tag or its bundle. A separate reviewed installation workflow must validate compatibility, take backups, and provide rollback before any change is applied. Do not use `git pull` in the running appliance's install directory.

See the [GitHub Releases API](https://docs.github.com/en/rest/releases/releases) and [release assets API](https://docs.github.com/en/rest/releases/assets). Run the offline fixture tests with `python3 -m unittest -v test_update`.
