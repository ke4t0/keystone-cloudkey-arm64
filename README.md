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

**Already installed?** Use the same command and select **1** for status or **2** to start. No reinstall is needed.

1. On a new unit, choose **7** to check requirements. Run the launcher again and choose **8** to install.
2. Enter the unused AI Key IP with its prefix (for example, `192.168.1.50/24`), the gateway and the Protect console IP. Keep the CloudKey's management IP separate.
3. Type `ACCEPT` if you agree to the terms. Choose whether to start automatically after reboot.
4. Adopt the AI Key in Protect, assign one camera and trigger a new event. Try a Find Anything search. The first search may start a background index build.

## Launcher menu

Run the launcher again whenever you want to change a setting. Enabling or restoring an add-on restarts Keystone, briefly interrupts streams and resets counters.

| Feature | Menu options | What to check |
| --- | --- | --- |
| AI Key | **1** Status · **2** Start · **3** Enable boot | Check adoption and search in Protect. |
| AI Port | **4** Status · **5** Enable · **6** Disable · **9** Diagnose | Adopt the second device in Protect. Use H.264 for live view and recording. |
| Low-power AI Port | **10** Enable Nano · **11** Status · **12** Restore Tiny | Configure an H.264 ONVIF substream. Check that analysed frames increase. |
| English transcription | **13** Enable · **14** Status · **15** Disable | Whisper processes up to 30 seconds per request locally. Check microphone permissions first. |
| Adaptive scheduling | **16** Enable · **17** Status · **18** Disable | Prioritises live work. Protect must supply historical jobs. |
| Benchmark | **19** Sample for five minutes | Keep the session open. Compare similar workloads. |
| Plate recognition | **20** Enhanced OCR · **21** Diagnostics · **22** Restore | Start with **24** for baseline counters. Compare results before and after **20**. |
| Australian plates | **23** Enable format hints | Optional. Keeps custom plates eligible. [LPR guide](GUIDE.md#plate-recognition) |
| Live dashboard | **25** Read-only status | Shows memory, CPU frequency ceiling, queues, camera counters and LPR results every five seconds. Exit with Ctrl+C. |
| Vision | **26** Status · **27** Compare | Synthetic FP32 and INT8 test only. Live search keeps FP32. |
| [Memory mode](GUIDE.md#memory-mode) | **28** Enable · **29** Restore | Unloads idle search text and reduces batch sizes. Both actions restart Keystone. |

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
