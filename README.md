# Keystone for CloudKey Gen2 Plus · ARM64

An unofficial, experimental AI Key for a spare UCK-G2-PLUS on a trusted lab LAN. Runs Keystone 0.1.15 in an ARM64 Debian filesystem with a separate macvlan IP. Protect runs on a separate console. The installer downloads pinned packages and models and runs without a Docker daemon.

**Current status** — AI Key adoption, camera event indexing, Find Anything and a normal reboot were observed on one CloudKey using Protect. The installation survived one firmware upgrade, with manual startup afterwards. AI Port is an experimental add-on. Its detector ran under ARM64 emulation. Adoption, ReID accuracy and continuous camera processing still need hardware testing. Face matching and plate recognition accuracy are unverified.

## Before installing

- Read the scripts and back up your CloudKey. Root access is required. Unofficial modifications can affect warranty, support and availability. A chroot shares the host kernel.
- Use a dedicated device with local Network and Protect stopped. The script checks those services and leaves them alone. Keep the device isolated from untrusted clients and the internet inbound. Allow outbound HTTPS for downloads.
- Use a separately mounted, executable /data with at least 4 GiB free, 1,650,000 KiB available RAM and the required host tools. The boot and AI Port helpers target /data only.
- Reserve an unused second IPv4 address outside DHCP on the CloudKey subnet. The switch must allow another MAC. Protect can run on your gateway. The address check does not detect other devices using the proposed IP.
- Research use only for this model selection. Review [MobileCLIP2 terms](https://github.com/apple/ml-mobileclip/blob/main/LICENSE_MODELS) and [InsightFace terms](https://github.com/deepinsight/insightface#license) before accepting. No model weights, credentials, device backups or recordings are included.

## Run directly from GitHub

From a root SSH session on the CloudKey, paste the block below. It downloads a single launcher from this private repository and displays a menu. No clone or SCP is needed. Use a short-lived [fine-grained GitHub token](https://github.com/settings/personal-access-tokens/new) restricted to this repository with **Contents → Read-only**. Paste it only at the hidden prompt. The token is passed through standard input to curl and stays out of the launcher, command history and process arguments.

```bash
(
  set -euo pipefail
  read -rsp 'GitHub read-only token: ' ks_token </dev/tty
  echo
  f=$(mktemp)
  trap 'rm -f "$f"' EXIT
  printf 'Authorization: Bearer %s\n' "$ks_token" |
    curl -qfsS -H @- -H 'Accept: application/vnd.github.raw+json' \
      'https://api.github.com/repos/ke4t0/keystone-cloudkey-arm64/contents/run.sh?ref=main' -o "$f"
  unset ks_token
  bash "$f"
)
```

This runs the latest code on main as root. Review the scripts and trust the branch before running it. For a fixed version replace the main ref with a reviewed commit SHA. If GitHub CLI is already authenticated on the CloudKey, this shorter alternative works in an interactive SSH session.

```bash
gh api -H 'Accept: application/vnd.github.raw+json' repos/ke4t0/keystone-cloudkey-arm64/contents/run.sh | bash
```

Existing installations can check status, start, enable boot, or manage AI Port. Select **5** to enable experimental AI Port and confirm the restart. Select **4** to check its status and **6** to roll back. A fresh device offers preflight and interactive installation. The original installer must run from a file so it can save its management script. Only pipe the generated run.sh launcher.

## Manual installation via SCP

Copy the three scripts from this repository to the CloudKey. Replace the example address with the management IP.

```bash
scp install.sh enable-boot.sh keystone-aiport.sh root@192.168.1.20:/tmp/
ssh root@192.168.1.20
```

Run the checks first. The install arguments are the **unused AI Key IP with prefix**, gateway, and Protect console, in order. The example assumes Protect runs on the gateway. Do not use the CloudKey management IP as the AI Key IP.

```bash
export KS_DISK=/data
bash /tmp/install.sh check
bash /tmp/install.sh install 192.168.1.50/24 192.168.1.1 192.168.1.1 --accept-research
```

Adopt the virtual AI Key in Protect, assign one camera and test a new event. The first text search may start a background semantic index build. The default profile uses four MobileCLIP2 threads, two face and plate threads, and a 1,450 MiB service limit. Captions and speech transcription are off.

## Existing installation and boot

Skip installation if /data/keystone-arm64 already exists. The helpers preserve your current AI Key settings. Enable delayed boot with the following command while Keystone is running.

```bash
bash /tmp/enable-boot.sh
```

The helper saves a copy under /data/keystone-arm64 and registers a systemd service for the next boot. It waits 60 seconds after network readiness. The installer’s manual-start message still appears when the wrapper starts it. After a firmware update, check registration and service status. If registration is missing, run the saved enable-boot.sh again. The wrapper retries startup failures and does not monitor subsequent crashes.

```bash
export KS_DISK=/data
cd /data/keystone-arm64
bash manage.sh status
bash manage.sh verify
journalctl -b -u keystone-boot -u ks64-app -n 50 --no-pager
ip netns exec ks64lab curl -fsS http://127.0.0.1:8088/metrics
```

Use `bash manage.sh start` when stopped and `bash manage.sh stop` for a clean stop. To prevent automatic startup on subsequent boots run `systemctl disable keystone-boot.service`. Stop leaves models, database and adoption state in place. Back up the stopped installation privately. Never commit its contents. Keep raw console output, logs and build details private.

## Optional AI Port X

With the AI Key and search connected, run the following on the CloudKey. Enabling restarts Keystone, downloads YOLOX Tiny, and grants the isolated Python interpreter permission to bind privileged ports if needed. This applies to all code run by that interpreter. TCP 443 must be available inside the namespace. The add-on attempts to restore the prior configuration on startup failure.

```bash
cd /data/keystone-arm64
install -m 700 /tmp/keystone-aiport.sh ./keystone-aiport.sh
bash keystone-aiport.sh enable
bash keystone-aiport.sh status
```

Look for a second virtual device in Protect. Test person scans before adding camera streams. AI Port uses the same IP, separate device identity and a conservative one-frame-per-second configuration. To revert, remove the AI Port from Protect if adopted, then run `bash keystone-aiport.sh disable`. It refuses to overwrite intervening configuration edits. The downloaded model and backups remain on disk.

## Development and attribution

After editing a script or tools/menu.sh, regenerate run.sh with `python3 tools/build-launcher.py`. Run `bash tests/check.sh` from a Linux checkout with Bash, Python 3 and standard Linux utilities. These offline tests check shell syntax, subnet validation, and AI Port configuration changes. They do not install anything.

- [Keystone](https://github.com/seeARMS/keystone) by Colin Armstrong provides the AI Key, AI Port and ARM64 image.
- [sdona49’s CloudKey port](https://github.com/sdona49/keystone-cloudkey/tree/4c6d2d1d0a12bfc442b80844edbfbf0043cfdfbd) provides the lightweight MobileCLIP2 application code. The installer lists source hashes and the ARM64 manifest digest.
- [YOLOX](https://github.com/Megvii-BaseDetection/YOLOX) supplies the optional detector.

Third-party components retain their respective licences. This project is independent of Ubiquiti. No public distribution licence has been selected for these packaging scripts.
