# Keystone for CloudKey Gen2 Plus · ARM64

An unofficial, experimental AI Key for a spare UCK-G2-PLUS on a trusted lab LAN. Runs Keystone 0.1.15 in an ARM64 Debian filesystem with a separate macvlan IP. Protect runs on a separate console. The installer downloads pinned packages and models and runs without a Docker daemon.

**Current status** — AI Key adoption, camera event indexing, Find Anything and a normal reboot were observed on one CloudKey using Protect. The installation survived one firmware upgrade, with manual startup afterwards. AI Port is an experimental add-on. Its detector ran under ARM64 emulation. AI Port adoption and camera pairing were observed on a CloudKey. Low-power mode processed an ONVIF substream and emitted person and face events on one unit. ReID accuracy and continuous recording still need hardware validation. Face matching and plate recognition accuracy are unverified.

## Before installing

- Read the scripts and back up your CloudKey. Root access is required. Unofficial modifications can affect warranty, support and availability. A chroot shares the host kernel.
- Use a dedicated device with local Network and Protect stopped. The script checks those services and leaves them alone. Keep the device isolated from untrusted clients and the internet inbound. Allow outbound HTTPS for downloads.
- Use a separately mounted, executable /data with at least 4 GiB free, 1,650,000 KiB available RAM and the required host tools. The boot and AI Port helpers target /data only.
- Reserve an unused second IPv4 address outside DHCP on the CloudKey subnet. The switch must allow another MAC. Protect can run on your gateway. The address check does not detect other devices using the proposed IP.
- Research use only for this model selection. Review [MobileCLIP2 terms](https://github.com/apple/ml-mobileclip/blob/main/LICENSE_MODELS) and [InsightFace terms](https://github.com/deepinsight/insightface#license) before accepting. No model weights, credentials, device backups or recordings are included.

## Run directly from GitHub

Run this in an interactive Bash session as root on the CloudKey. No GitHub account, token or file transfer is needed.

```bash
curl -fsSL https://raw.githubusercontent.com/ke4t0/keystone-cloudkey-arm64/main/run.sh | bash
```

This executes the current launcher on main as root. Review [run.sh](run.sh) before use. To run a specific reviewed revision, replace `main` in the URL with its full commit SHA. The launcher stages the management scripts in a temporary directory and reads menu selections from the terminal.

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

### Low-power ONVIF analysis (experimental)

After adopting AI Port, run the launcher and select **10** or use the following command. Confirm the brief service interruption. The patch requires the unmodified pinned Keystone 0.1.15 AI Port source and the AI Port profile installed above.

```bash
curl -fsSL https://raw.githubusercontent.com/ke4t0/keystone-cloudkey-arm64/main/run.sh | bash -s -- low-power
```

The main recording path is unchanged. For Protect live view and recording use H.264 on the camera. Configure a lower-resolution H.264 ONVIF profile with the same framing. The default ONVIF detector reuses that relay or tries a direct RTSP decode when an advertised profile fails the AVC check. Direct analysis cannot fix HEVC recording. Cameras without a usable substream pause detection. UniFi restreams and custom camera-clock or alarm-driven pipelines keep their standard input. This affects live AI Port object detection, not the AI Key's event footage downloads.

The add-on verifies YOLOX Nano, keeps keyframe-only sampling at 1 FPS with a 640 px analysis width cap, and preserves the existing CPU backend. Nano trades possible accuracy for lower processing cost and is shared by person scans. Hardware decoding is not enabled. One successful 4K relay or smooth detection is not guaranteed.

**11** or `low-power-status` reports the selected source, frame counters and AVC compatibility. Compare two samples 30 seconds apart. Check that framesAnalyzed grows and analyzerStalled stays false. Verify recordings in Protect separately. **12** or `low-power-off` restores the previous files and restarts Keystone. Use it before disabling AI Port. Activation also attempts rollback if connections fail or previously paired cameras do not deliver two analyzed frames within the startup window. A power interruption can leave a backup requiring manual rollback. The backup under /data/keystone-arm64 contains private configuration. Do not share it.

### AI Port troubleshooting

Choose **9** in the launcher or run this read-only diagnostic. It checks the service, previous change marker, detector checksum, Python permissions, TCP 443 inside the private namespace and recent startup errors. Review logs for private data before sharing.

```bash
curl -fsSL https://raw.githubusercontent.com/ke4t0/keystone-cloudkey-arm64/main/run.sh | bash -s -- aiport-diagnose
```

Enable accepts y or yes. If AI Port is already listening, check its adoption in Protect before attempting any rollback. A missing detector and empty Python capabilities are expected before the first activation.

## Local English transcription (experimental)

On an existing connected AI Key, select **13** to enable, **14** for status or **15** to restore the previous configuration. Direct activation from an interactive root shell:

```bash
curl -fsSL https://raw.githubusercontent.com/ke4t0/keystone-cloudkey-arm64/main/run.sh | bash -s -- stt-enable
```

- The launcher downloads and verifies four [Whisper Tiny files](https://huggingface.co/onnx-community/whisper-tiny/tree/ff4177021cc41f7db950912b73ea4fdf7d01d8e7) before restarting Keystone. The restart briefly interrupts AI Port. Activation checks the CPU providers, control and search connections, and frame progress on previously analysing cameras. A failed activation attempts to restore the prior configuration and restart.
- Keystone uses two ONNX threads per session, INT8 and English. Speech jobs defer to live captions. Only the first 30 seconds of audio per request are eligible. This applies to all eligible cameras when Protect requests transcription. Check microphone permissions and recording settings before enabling. Audio is processed locally and results go to Protect. Keystone can include transcript text in its recent activity.
- Run the same command with `stt-status` after a new speech event. Check `ready=True`, an increasing `segments` count, and the actual words in Protect. An empty result can still increment `completed`. Counters reset on restart. An English sample was transcribed under ARM64 emulation. Device latency and live Protect integration remain unverified.
- Use `stt-off` before changing AI Port or low-power mode. This restarts Keystone and leaves verified model files on disk for reuse. Rollback refuses to overwrite unrelated configuration edits. The pre-change file is stored at `/data/keystone-arm64/stt-before.yaml` while enabled.

## Development and attribution

After editing a script or tools/menu.sh, regenerate run.sh with `python3 tools/build-launcher.py`. Run `bash tests/check.sh` from a Linux checkout with Bash, Python 3 and standard Linux utilities. These offline tests check shell syntax, subnet validation, and AI Port configuration changes. They do not install anything.

- [Keystone](https://github.com/seeARMS/keystone) by Colin Armstrong provides the AI Key, AI Port and ARM64 image.
- [sdona49’s CloudKey port](https://github.com/sdona49/keystone-cloudkey/tree/4c6d2d1d0a12bfc442b80844edbfbf0043cfdfbd) provides the lightweight MobileCLIP2 application code. The installer lists source hashes and the ARM64 manifest digest.
- [YOLOX](https://github.com/Megvii-BaseDetection/YOLOX) supplies the optional detector.

Third-party components retain their respective licences. This project is independent of Ubiquiti. No public distribution licence has been selected for these packaging scripts.

## Measuring performance and scheduling

Run these commands from a downloaded copy of run.sh on an existing installation. The benchmark alone makes no configuration changes.

```bash
bash run.sh benchmark 600 > before.json
bash run.sh adaptive-enable
bash run.sh adaptive-status
# After the cameras reconnect and the models warm up
bash run.sh benchmark 600 > after.json
# To revert the scheduler
bash run.sh adaptive-off
```

Benchmark intervals accept 10 to 604800 seconds, default 300. Keep the session running. CPU non-idle time includes I/O wait. Available memory and CPU are sampled every five seconds. Job counters and queue depth are read at the endpoints. Disconnected paired cameras can still raise stall flags. Compare similar workloads on the same unit and check sample counts. A service restart invalidates the interval.

The experimental scheduler is opt-in. Enabling or restoring it restarts Keystone, interrupts streams and resets counters. It checks the worker checksum, backs up the original and attempts rollback if startup checks fail. Restore before changing the worker or upgrading. Test on one device first. Dispatch has been tested under ARM64 emulation. Hardware performance is unmeasured.

- Up to two foreground jobs can run, with one speech job at a time. Speech can overlap captions after a shorter hold and gains priority over ordinary captions after 20 seconds. Interactive requests retain priority.
- New historical batches wait for foreground work to clear. Sustained live traffic can delay them indefinitely. Protect must send the jobs. This option cannot trigger a backfill.
- The scheduler normally admits one historical batch. Three consecutive samples below 55% non-idle with at least 640 MiB available and no detected CPU frequency cap allow two. High load, a cap or less than 400 MiB available slows admission. Below 256 MiB new historical work pauses. Status shows the most recent backfill decision. CPU limits and thermal protections stay unchanged.
