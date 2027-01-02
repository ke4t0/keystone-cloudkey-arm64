# Keystone for CloudKey Gen2 Plus

Turn a spare **UCK-G2-PLUS** into an AI Key for UniFi Protect. Keystone runs locally on the ARM64 CPU without Docker or a GPU. Protect runs on a separate console.

[Setup and recovery guide](GUIDE.md) · [Benchmarks](benchmarks.md)

## Before you start

- Back up the CloudKey. Use a dedicated unit with Network and Protect stopped. This unofficial project requires root access and may affect warranty and support.
- Allow at least 4 GiB free on a separately mounted, executable `/data` and 1,650,000 KiB available RAM.
- Reserve a second IP on the same subnet outside the DHCP pool. Confirm it's unused and the switch allows another MAC address. Use a trusted LAN with outbound HTTPS and no inbound internet access.
- Use these models for non-commercial research only. Review the [MobileCLIP2](https://github.com/apple/ml-mobileclip/blob/main/LICENSE_MODELS) and [InsightFace](https://github.com/deepinsight/insightface#license) terms.

## Quick start

SSH into the CloudKey as root. Review [run.sh](run.sh) first. This command runs the latest launcher from GitHub.

```bash
curl -fsSL https://raw.githubusercontent.com/ke4t0/keystone-cloudkey-arm64/main/run.sh | bash
```

**Already installed?** Skip installation and use the [launcher menu](GUIDE.md#launcher-menu).

1. On a new unit, choose **7** to check requirements. Run the launcher again and choose **8** to install.
2. Enter the unused AI Key IP with its prefix (for example, `192.168.1.50/24`), the gateway and the Protect console IP. Keep the CloudKey's management IP separate.
3. Type `ACCEPT` if you agree to the terms. Choose whether to start automatically after reboot.
4. Adopt the AI Key in Protect, assign one camera and trigger a new event. Try a Find Anything search. The first search may start a background index build.

## Using an installed CloudKey

Choose **25** for a live dashboard or **19** for a five-minute benchmark. Use **1** to check status and **2** to start a stopped installation. Changing add-ons can interrupt streams and reset counters.

[Full launcher menu](GUIDE.md#launcher-menu) · [AI Port](GUIDE.md#optional-ai-port-x) · [Transcription](GUIDE.md#local-english-transcription-experimental) · [Plate recognition](GUIDE.md#plate-recognition) · [Memory mode](GUIDE.md#memory-mode)

**Optional camera update.** Check compatibility with **30**, apply with **31** and restore with **32**. See the [camera and plate backport guide](GUIDE.md#camera-and-plate-backport) before restarting.

**[Quality mode](GUIDE.md#quality-mode)** adds local face enhancement, frame selection and plate retries. Start with **34** to observe speech decisions, then check **33**. **37** tests OSNet independently of live search.

[Optional ReID observation](GUIDE.md#live-reid-observation) compares recent person events across cameras on one unit and reports aggregate scores.

**Test status.** Live indexing, Find Anything, AI Port detections and speech segments have been observed on hardware. The add-ons are experimental. Scheduling gains, continuous recording, face matching, ReID and plate recognition accuracy still need validation.

## Recovery and privacy

- If an update stops automatic startup, check **1**, start with **2** if needed, then select **3** to register boot startup again.
- Restore LPR with **22** before changing low-power mode or adaptive scheduling. Undo other options in reverse order. Disable transcription before changing low-power mode or AI Port. Restore Tiny before removing AI Port.
- Keep backups, logs, transcripts and device details private. See the [guide](GUIDE.md) for manual installation, diagnostics, rollback, credits and licences.

## Credits

This port builds on the work of three upstream projects.

- **[Colin Armstrong (seeARMS) and the Keystone contributors](https://github.com/seeARMS/keystone)** built Keystone, including the AI Key, AI Port and ARM64 runtime.
- **[sdona49](https://github.com/sdona49/keystone-cloudkey/tree/4c6d2d1d0a12bfc442b80844edbfbf0043cfdfbd)** adapted Keystone for CloudKey and supplied the lightweight MobileCLIP2 integration used here.
- **[Olli0103](https://github.com/Olli0103/unifi-protect-local-ai)** developed code that Keystone adapted for Protect communication, adoption and AI processing.

See the upstream [copyright and contributor notices](https://github.com/sdona49/keystone-cloudkey/blob/4c6d2d1d0a12bfc442b80844edbfbf0043cfdfbd/NOTICE), [Apache 2.0 licence](https://github.com/sdona49/keystone-cloudkey/blob/4c6d2d1d0a12bfc442b80844edbfbf0043cfdfbd/LICENSE) and [model credits](GUIDE.md#development-and-attribution).
