<p align="center">
  <img src="./assets/open-ngfw-signal-shield.png" width="560" alt="open-ngfw Signal Shield logo">
</p>

# OpenNGFW

**Firewall controls and traffic visibility in one appliance.** OpenNGFW is a lab-stage network edge project for dedicated x86-64 hardware. It pairs the native OPNsense firewall console with an Ubuntu-hosted stack for analyzing traffic, alerts, logs, and flows.

[Build your own home firewall](https://github.com/ccaiccie/open-ngfw/blob/main/docs/home-firewall.md) · [Full OpenNGFW build repo](https://github.com/ccaiccie/open-ngfw) · [Appliance source and design](https://github.com/ccaiccie/opnsense-ngfw-appliance) · [Acceptance checklist](https://github.com/ccaiccie/opnsense-ngfw-appliance/blob/main/docs/acceptance.md) · [Application releases](https://github.com/ccaiccie/open-ngfw.net/releases)

## What it brings together

| Area | Components and purpose |
| --- | --- |
| Firewall and DNS | OPNsense handles routing, firewall rules and NAT; Unbound provides DNS and whole-domain filtering. Make live rule changes in **OPNsense → Firewall → Rules**. |
| Traffic and threat visibility | Suricata provides signature-based detection and prevention; Zeek records observed protocols and network metadata. |
| Dashboards and flows | Grafana shows metrics and logs backed by Prometheus and Loki, with Alloy for log collection and nfdump for NetFlow analysis. |
| Optional tools | Squid supports explicit-proxy use cases; LibreNMS and n8n are optional container workloads, not required firewall services. |

**Early preview, not for production cutover.** The setup wizard and appliance components are undergoing isolated validation. There is no public boot image or stable application release. Feature availability depends on the build and commissioning. The project does not inspect full encrypted HTTPS URLs by default.

## GitHub update channel

This repository is the release channel for OpenNGFW application bundles, such as the management UI, tool links, dashboards and supported collectors. The channel is not a full appliance image or firewall firmware repository. Ubuntu, OPNsense and installed browsers keep their respective vendor update mechanisms.

**Status:** No stable application bundle or production signing key has been published. Recent private QA images include an automatic **check**, not automatic installation: they check shortly after boot and daily when a trusted public key is provisioned and the management network can reach GitHub. The desktop reports a newer verified application version once per user and version. Use **Check for OpenNGFW Updates** to see the latest status. Earlier images and repository-only setups can use the manual CLI below.

Automatic checks do not download or install a bundle, enable an add-on, change firewall policy, or reboot the appliance. Wi-Fi is not part of the scheduled application check; it has a separate, explicitly selected release tag as described below.

### Check or download

On a commissioned management host with Python 3.10+ and OpenSSL, run as a regular operator. No GitHub token is required for this public channel. Provision the release-signing public PEM on the appliance through a verified local process; don't fetch the trust key from the same channel at update time. Use the real installed application bundle version. Use `v0.0.0` only if no bundle is installed.

```sh
python3 update.py --installed v1.2.2 --key /etc/openngfw/update-signing.pem
```

To download an approved candidate for offline review, add `--download-to PATH`, where PATH is an existing operator-owned directory on a local filesystem that supports hard links. The tool checks GitHub's latest stable release, validates the signed manifest and, when downloading, requires the exact signed size and SHA-256. It never extracts the archive, replaces an existing file, changes firewall policy, installs anything or restarts services.

If the appliance is isolated, perform the check and download from an approved management workstation. Before using manually transferred files, retain and verify the original signed manifest and signature against the appliance's separately provisioned public key; don't rely solely on a copied checksum or filename. This preview CLI does not implement an offline import or apply operation.

### Release contract

A stable version uses a tag `vMAJOR.MINOR.PATCH`. Stage these three assets together, then review the release before publishing:

- `openngfw-apps.tar.gz`: application-only bundle, at most 512 MiB for this checker.
- `openngfw-update.json`: UTF-8 manifest with exactly the keys below. Size and SHA-256 must come from the exact bundle.
- `openngfw-update.json.sig`: raw detached OpenSSL SHA-256 signature over the exact unmodified manifest bytes from the separately controlled release-signing key.

```json
{"schema":1,"tag":"v1.2.3","kind":"openngfw-apps","asset":"openngfw-apps.tar.gz","size":123,"sha256":"REPLACE_WITH_64_LOWERCASE_HEX_DIGITS"}
```

The signer can use `openssl dgst -sha256 -sign /secure/path/release-private.pem -out openngfw-update.json.sig openngfw-update.json` with an RSA or ECDSA key. Never commit a private key, device configuration, credentials or diagnostic logs. Keep releases immutable when available, and do not replace a published tag or its bundle. A separate reviewed installation workflow must validate compatibility, take backups, and provide rollback before any change is applied. Do not use `git pull` in the running appliance's install directory.

See the [GitHub Releases API](https://docs.github.com/en/rest/releases/releases) and [release assets API](https://docs.github.com/en/rest/releases/assets). Run the offline fixture tests with `python3 -m unittest -v test_update`.

## Optional Wi-Fi add-on

Wi-Fi is separate from the base installer and application bundle. **No installable Wi-Fi package is published.** The opt-in checker can verify and download a future signed Wi-Fi release, but cannot extract, install, enable a radio, or change firewall policy.

After a release is published, select its exact reviewed tag (example only):

```sh
python3 addon_update.py --tag wifi-v1.0.0 --installed v0.0.0 \
  --appliance-build YOUR_ACTUAL_BUILD_ID --key /etc/openngfw/update-signing.pem
```

Use the actual locally recorded appliance build ID and Wi-Fi version. Omit `--download-to` to check only. The base application channel is unchanged and never fetches Wi-Fi. Mark every Wi-Fi release **not latest** so the GitHub latest endpoint remains reserved for normal application updates.

An approved Wi-Fi release needs `openngfw-wifi.tar.gz` (maximum 64 MiB), `openngfw-wifi.json`, and `openngfw-wifi.json.sig`. The manifest uses the same signature and checksum procedure as application releases, with exactly these fields:

```json
{"schema":1,"tag":"wifi-v1.0.0","kind":"openngfw-wifi","asset":"openngfw-wifi.tar.gz","size":123,"sha256":"REPLACE_WITH_64_LOWERCASE_HEX_DIGITS","appliance_build":"EXACT_APPLIANCE_BUILD_ID"}
```

Release gate: verify the supported Ubuntu kernel and OPNsense version, adapter/firmware and authentication, WLAN-only DHCP and DNS, isolation from the wired LAN and management, and an explicit disable/rollback path. Wi-Fi activation must be a separate local administrator action; no SSID is enabled by downloading the package. Run both fixture suites with `python3 -m unittest -v test_update test_addon_update`.
