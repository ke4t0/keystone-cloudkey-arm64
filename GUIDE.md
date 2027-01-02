# Keystone setup and recovery guide

[Quick start](README.md) · [Benchmarks](benchmarks.md)

## Launcher menu

Run the launcher again whenever you want to change a setting. Enabling or restoring an add-on restarts Keystone, briefly interrupts streams and resets counters.

| Feature | Menu options | What to check |
| --- | --- | --- |
| AI Key | **1** Status · **2** Start · **3** Enable boot | Check adoption and search in Protect. |
| Installation | **7** Check · **8** Install | Available on a new unit. Choose a separate, unused address. |
| AI Port | **4** Status · **5** Enable · **6** Disable · **9** Diagnose | Adopt the second device in Protect. Use H.264 for live view and recording. |
| Low-power AI Port | **10** Enable Nano · **11** Status · **12** Restore Tiny | Configure an H.264 ONVIF substream. Check that analysed frames increase. |
| English transcription | **13** Enable · **14** Status · **15** Disable | Whisper processes up to 30 seconds per request locally. Check microphone permissions first. |
| Adaptive scheduling | **16** Enable · **17** Status · **18** Disable | Prioritises live work. Protect must supply historical jobs. |
| Benchmark | **19** Sample for five minutes | Keep the session open. Compare similar workloads. |
| Plate recognition | **20** Enhanced OCR · **21** Diagnostics · **22** Restore | Start with **24** for baseline counters. Compare results before and after **20**. |
| Australian plates | **23** Enable format hints | Optional. Keeps custom plates eligible. [LPR guide](#plate-recognition) |
| Live dashboard | **25** Read-only status | Shows memory, CPU frequency ceiling, queues, camera counters and LPR results every five seconds. Exit with Ctrl+C. |
| Vision | **26** Status · **27** Compare | Synthetic FP32 and INT8 test only. Live search keeps FP32. |
| [Memory mode](#memory-mode) | **28** Enable · **29** Restore | Unloads idle search text and reduces batch sizes. Both actions restart Keystone. |
| [Camera and plate backport](#camera-and-plate-backport) | **30** Check · **31** Apply · **32** Restore | Experimental. Apply after configuring the other add-ons. |
| [Quality mode](#quality-mode) | **33–36** | Face enhancement, plate retries and speech observation or filtering. |
| [ReID test](#isolated-person-reid-test) | **37** | Standalone CPU test. |

## Quality mode

Start with one CloudKey. Let any benchmark finish first. This optional extension works alongside the camera backport. Use the same launcher for activation and rollback. It backs up the pinned application file and leaves the existing configuration, adoption state and database alone.

| Menu | Command | Effect |
| --- | --- | --- |
| 33 | `quality-status` | Show aggregate counters and the active mode. |
| 34 | `quality-on` | Enable frame selection, Pillow enhancement and plate retries. Observe speech decisions without suppressing any jobs. |
| 35 | `quality-filter` | Allow the detector to skip likely non-speech clips after observation. |
| 36 | `quality-off` | Restore the pre-quality application file. |
| 37 | `reid-test` | Run a separate OSNet probe without changing Protect or restarting services. |
| 38 | `reid-observe` | Start the local observer. Restarts Keystone. |
| 39 | `reid-status` | Show aggregate similarity and workload counters. |
| 40 | `reid-off` | Restore the previous runtime and restart Keystone. |

Options 34–36 restart Keystone, interrupt streams and reset counters. A failed activation attempts to restore the previous mode and verify that services reconnect. Unknown source edits stop the operation. Option 36 also works when the status endpoint is down. If a restart is interrupted, retry 36. Downloaded weights remain available locally.

### Check the results

- **Faces.** Use a person event followed by an enhancement request in Protect. `enhancement.enhanced` counts completed enhancements. Pillow adjusts contrast and sharpness for display. Recognition uses original images. For eligible single-track events, compare up to three cached frames with head regions. A new frame must score over 25% higher to change priority. Single-frame events cannot benefit. Check `frameComparisons` and `frameChanges`.
- **Plates.** For up to two weak or empty crops per OCR batch, retry two contrast and denoising treatments, with limited tilt correction. Both readings must agree and meet the existing threshold. The text must be among the original top three or match an enabled Australian hint with both scores at least 0.95. Personalised plates remain eligible. Existing voting and stationary filtering still run. `ocrRecovered` counts recovered crop reads, including possible repeats. Verify actual uploads and false readings against footage.
- **Speech.** Local ONNX Whisper must already be active. Option 34 downloads and verifies [Silero VAD](https://github.com/snakers4/silero-vad/tree/63d4a2a7bfce8cd9bb39ed8fa0afcb5236d73e01) (2.2 MB, MIT). The first eligible clip loads the model. It checks clips from 0.5 to 30 seconds and passes through other lengths or detector errors. Audio passed to Whisper retains its timing. Compare `vadNegative` with `vadNegativeWithSegments` during daytime and night-time speech, including quiet voices. If the latter rises, review transcripts and leave observation enabled. The detector can miss speech. Filtering can increase empty responses. Return to observation with 34.
- Monitor CPU, available memory and dropped frames with option 25. Additional OCR work and speech observation cost CPU. Check both AI Key and AI Port after activation.

### Isolated person ReID test

Option 37 downloads and verifies the [OSNet x0.25 ONNX export](https://huggingface.co/anriha/osnet_x0_25_msmt17/tree/1e22b925c70caa5591e9fab3f5540af8484bcad8) (0.91 MB, model card lists MIT). Review the model and dataset terms before use. The model uses a fixed batch of 16. This test uses two CPU threads in a separate network namespace with no connection to Protect.

```bash
bash run.sh reid-test
# Optional local comparison with three authorised, cropped full-body images
bash run.sh reid-test reference.jpg same-person.jpg different-person.jpg
```

The probe uses temporary private mounts and reports each stage on stderr. If it stops, keep the last stage and any error or signal. A SIGKILL can indicate memory pressure. Check kernel logs before retrying. Leave the service running.

The default test checks shape, latency and repeatability with synthetic inputs. The optional test uses RGB, 128 × 256 pixels and ImageNet normalisation. Use JPEG or PNG images under 4 MiB and 4 megapixels each. Compare scores across several scenes. A higher score indicates closer embeddings. No identity threshold is calibrated. The probe emits aggregate numbers and writes no images or embeddings. It does not enable live ReID or modify the search index.

### Live ReID observation

After option 37 passes, finish any benchmark. Use option 38 on **one unit** during a maintenance window. Activation and removal briefly interrupt AI Port streams and clear runtime counters. Activation backs up the current application and attempts rollback if service checks fail. Keep this launcher for option 40. Remove the observer before changing quality settings.

For a controlled test, walk past two authorised cameras within five minutes. Both cameras must send person events with bounding boxes to the **same AI Key**. Run `bash run.sh reid-status` before and after. Repeat with different people for comparison.

- `scans` counts calls to the event frame scanner. `noBoxes` includes missing metadata or no frame within half a second. The observer skips face-only boxes. It does not read raw AI Port streams.
- `embedded` counts usable person tracks. The observer considers up to three cached frames and four tracks per event. It ranks crops by sharpness, size and exposure, then suppresses repeated camera, event and track combinations in the recent gallery.
- `crossCameraQueries` counts tracks compared with at least one other camera. `pairs` counts individual comparisons. Each query contributes its highest cosine score to one bin. The bins are below 0.60, 0.60 to under 0.75, 0.75 to under 0.90 and 0.90 or higher. These are descriptive ranges. A high score cannot confirm identity or establish accuracy.
- `busy`, `lowMemory` and `poorCrop` count skipped work. A low-priority CPU process runs one batch at a time with a three-second pause between successful batches. `lastBatchMs` includes process and model startup. If errors rise, check `lastError` and use option 40.

The observer keeps up to 64 embeddings in process memory for about five minutes. Its status contains only aggregate counters and diagnostics. It does not save crops or vectors to files, share them between units, label people, or change Protect events or search results.

## Camera and plate backport

Use the current launcher on **one unit first**. Leave the other unit unchanged for comparison. Wait for benchmarks to finish. Select the desired Nano, scheduler and plate profiles before applying the update. No reinstall, new models or database migration are required.

```bash
bash run.sh backport-status
bash run.sh backport-on
bash run.sh backport-status
bash run.sh low-power-status
bash run.sh lpr-status
```

- **30** checks source files against supported hashes. A compatible result means the installer recognises the files. It cannot prove that the camera streams work.
- **31** applies ONVIF request encoding, RTSP audio/video selection, motion tracking and plate association changes. It defaults ONNX Runtime telemetry to off before importing the runtime. Existing substream and audio retries remain in place.
- At the parked vehicle prompt, choose **yes** to allow skipping a vehicle name when the same event provides sufficient stationary plate evidence. This affects attribution. It does not improve OCR resolution.
- At the camera prompts, choose **yes** for one active entrance camera to try a 0.75 second interval while a person lacks a face capture. Protect face detection and the local recogniser must already be active. The interval depends on available frames. This can increase CPU use. Press Enter to retain existing settings. These choices leave YAML unchanged.
- After restart, check both search and camera events in Protect. Compare frame progress, dropped frames, parked and moving vehicles, and short walk-throughs under similar conditions. Test a search and speech event if enabled. Startup checks cannot measure detection accuracy.
- **32** or `bash run.sh backport-off` restores the saved sources and restarts Keystone. Restore before changing the three overlapping profiles or selecting different backport options. Use the same launcher throughout. If installation is interrupted, use **32** to recover. Unknown file edits stop restoration to avoid overwriting them. Keep the local backup private.

Activation compiles the patched files in the installed Python environment before writing. It waits up to three minutes for control, search, previously active cameras and enabled services. A failed activation attempts to restore the originals and verify the restart. The base application version stays unchanged.

### Source and attribution

These are modified excerpts of [seeARMS/Keystone](https://github.com/seeARMS/keystone/tree/42e93f226957f624bb2a031baa59ea9f8482ecb5) adapted to the pinned CloudKey source. Changes include [plate ownership](https://github.com/seeARMS/keystone/pull/551), [stream timing](https://github.com/seeARMS/keystone/pull/556), [ONVIF](https://github.com/seeARMS/keystone/pull/567), [brief face capture](https://github.com/seeARMS/keystone/pull/504) with the matching detector and [telemetry defaults](https://github.com/seeARMS/keystone/pull/572). The launcher includes the upstream [licence](upstream/LICENSE) and [notices](upstream/NOTICE).

The [patch manifest](src/backport.json) records line edits and separate input and output SHA-256 hashes for each supported file variant. Offsets are zero-based. Each edit specifies a line count to remove and replacement text. The enumerated OCR loop uses a variant-specific replacement to retain diagnostics. To verify all combinations with Python 3.12, run `python3 -B tests/backport-source.py /path/to/keystone-cloudkey` against the [pinned checkout](https://github.com/sdona49/keystone-cloudkey/tree/4c6d2d1d0a12bfc442b80844edbfbf0043cfdfbd).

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
- Run the same command with `stt-status` after a new speech event. Check `ready=True`, an increasing `segments` count, and the actual words in Protect. An empty result can still increment `completed`. Counters reset on restart. An English sample was transcribed under ARM64 emulation. Protect requests have also produced speech segments on a CloudKey. Verify accuracy on your own recordings.
- Use `stt-off` before changing AI Port or low-power mode. This restarts Keystone and leaves verified model files on disk for reuse. Rollback refuses to overwrite unrelated configuration edits. The pre-change file is stored at `/data/keystone-arm64/stt-before.yaml` while enabled.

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
- The scheduler normally admits one historical batch. Three consecutive samples below 55% non-idle with at least 640 MiB available and no detected CPU frequency cap allow two. High load, a cap or less than 400 MiB available slows admission. Below 256 MiB new historical work pauses. Status shows the last scheduling sample. CPU limits and thermal protections stay unchanged.

## Plate recognition

Use one CloudKey for the comparison. Keep the same camera, settings and similar lighting. The launcher offers these options on an existing installation.

| Menu | Command | Action |
| --- | --- | --- |
| 24 | `lpr-monitor` | Add detailed counters using the current OCR model and plate formats. |
| 21 | `lpr-status` | Read aggregate counts. Works with stock LPR too. |
| 20 | `lpr-enable` | Download and checksum [CCT S V2](https://github.com/ankandrew/fast-plate-ocr) (5.3 MB) and switch OCR. |
| 23 | `lpr-au` | Use Australian format hints in place of the configured formats. Can be enabled independently. |
| 22 | `lpr-off` | Restore the original three modules, removing all LPR options and counters. Keep the model for reuse. |

Options 20 and 23 each include counters and preserve the other option. Changes restart Keystone, briefly interrupt streams and reset counters. Option 21 only reads status. Choose 22 before starting a new baseline, changing the scheduler or low-power profile, or upgrading. The launcher leaves YAML, detector, thresholds, thread counts and frame limits alone.

1. Choose 24. Once cameras reconnect, let several known vehicles pass and check 21. Run `bash run.sh benchmark 600 > before.json` for a timed sample.
2. Choose 20 and repeat the sample with `after.json`. Check actual reads against recorded footage. Compare correct reads per readable vehicle, false positives, caption latency and available memory. The same plate may appear in multiple frames.
3. Test 23 separately. Examples include 123 ABC, 123 A4B, 123 AB4, ABC 123 and shorter personalised layouts. These are hints, not a registration validator. Keystone can resolve a single ambiguous character such as O/0, I/1, B/8 or S/5 when OCR alternatives or other frames support it. A conflicting region prediction can prevent correction. Other layouts remain eligible.

### Reading the counters

- `sources.aiKey` covers event frames and `sources.aiPort` covers live plate scans. `candidates` counts boxes returned after detector scoring and initial suppression. `small`, `aspect`, `overlay` and `duplicate` count subsequent filters. `ocrInputs` counts retained boxes once each.
- `invalidLength` means no candidate sequence fit the length limits. `invalidText` covers other empty OCR results. `lowConfidence` counts reads below threshold. `accepted` counts frame reads before tracking or event aggregation. Check `frameErrors` for interrupted processing.
- AI Port records standalone `zoneRejected` and vehicle `trackRejected` separately. AI Key counts `stationarySuppressed` plates and events excluded from delivery (`ineligible`, `noImages`). Upload attempts, successes and failures count callbacks containing LPR data. A successful callback does not confirm the displayed text. A cancelled callback can leave an unmatched attempt.

The launcher backs up verified original modules to a private file under /data/keystone-arm64. It checks connections, OCR readiness and previously active cameras, allowing up to three minutes. Failed activation attempts to restore the previous state. If interrupted, use 22 to recover. Unexpected source edits block restoration. Check 21 again after reconnection. Keep backups and raw logs private.

## Live performance checks

Run `bash run.sh dashboard` (option 25) in an interactive SSH session on either unit. This is a read-only terminal display with no new server or network listener. Run it in two sessions to compare devices. The CPU0 ceiling reflects the configured maximum, which can change under thermal load. Check whether camera counts advance. A camera with no frames may be disconnected.

Wait for any benchmark to finish before restarting Keystone. For an existing enhanced Australian installation, running `bash run.sh lpr-au` with the new launcher refreshes the counters while preserving enhanced OCR. The new score bands cover valid OCR candidates before confidence filtering. Each range includes its lower boundary and excludes its upper boundary. Empty OCR results are counted separately. Verify reads against footage before changing thresholds.

Adaptive scheduling remains opt-in. When a foreground job is active, a second ordinary job may wait until it is four seconds old under a CPU frequency cap, at least 90% non-idle time or less than 400 MiB available. Below 256 MiB the age threshold is ten seconds. Interactive requests, reverification and jobs within 30 seconds of their deadline bypass this additional hold. Existing speech priority rules still apply. The liveHolds counter counts deferred dispatch checks, including repeated checks for the same job. Thermal limits and CPU governors remain unchanged.

To test the scheduler on a unit with LPR options installed, record your options and restore LPR with 22. If an older scheduler is installed, restore it with 18. Enable 16, then reapply your LPR options in their original order. Each change restarts Keystone. To undo this test restore LPR first, then disable the scheduler and reapply your original LPR options. Compare similar camera workloads and check queue growth and timeouts. Hardware gains have not been established.

## Memory mode

Test one CloudKey at a time. Let existing benchmarks finish first. From the directory containing the new launcher, run the following commands on the test unit. Keep the other unit unchanged for comparison.

```bash
bash run.sh vision-status
bash run.sh memory-on
bash run.sh vision-status
```

The optional mode uses Keystone's existing lazy text encoder and unloads it after at most 120 idle seconds. It disables ONNX thread spinning for CLIP, uses eight tags per index batch and runs the vision graph one image at a time. FP32 vision stays loaded. The first search after unloading may take longer and large batches may lose throughput. The allocator may retain memory. Camera settings, speech, the database and cached embeddings are unchanged.

Search in Find Anything, check status, then check again after three minutes without queries or index building. Look for an increase in `textModelUnloads` and a false `textModelLoaded`. Search again to confirm reload. Compare available memory, queues and dropped frames under similar loads with `bash run.sh dashboard`. Stop the dashboard with Ctrl+C.

Use `bash run.sh memory-off` to restore the saved embedder. Both switches restart Keystone and interrupt active work. The launcher checks the pinned source before patching, then waits up to three minutes for connections and previously active cameras. If checks fail it attempts to restore the previous file and restart. Verify status afterwards. If the source has changed independently the launcher refuses to overwrite it.

### Optional comparison

Run `bash run.sh vision-test` while idle. It checks the installed FP32 model and downloads the [publisher's INT8 file](https://huggingface.co/felixhrdyn/mobileclip2-s0-onnx) into memory, verifying both SHA-256 digests. Each probe runs separately in a new network namespace with four CPU threads. It uses synthetic inputs only, one warm-up and eight timed calls. At least 320 MiB available memory is required before each run. The probe temporarily adds CPU and memory load. It never selects INT8 for live search or writes to the index.

Lower median milliseconds means faster inference. Cosine similarities near one indicate similar vector directions for the four inputs. Near-zero values in development testing raised compatibility concerns. These checks cannot establish real-world retrieval accuracy.

## Development and attribution

The root shell scripts support manual installation. Python helpers live in [src/](src/), and [tools/menu.sh](tools/menu.sh) defines the menu. Edit those sources and regenerate the self-contained launcher. The build embeds the helpers so the CloudKey only needs `run.sh`.

Run these offline checks from the repository root on Linux with Bash, Python 3 and standard Linux utilities.

```bash
python3 tools/build-launcher.py
bash tests/check.sh
```

Commit the generated launcher with its source changes. Tests cover launcher integrity, addresses, add-on configuration and rollback. They do not install Keystone or test camera hardware.

- [Keystone](https://github.com/seeARMS/keystone) by Colin Armstrong provides the AI Key, AI Port and ARM64 image.
- [sdona49’s CloudKey port](https://github.com/sdona49/keystone-cloudkey/tree/4c6d2d1d0a12bfc442b80844edbfbf0043cfdfbd) provides the lightweight MobileCLIP2 application code. The installer lists source hashes and the ARM64 manifest digest.
- Keystone credits [Olli0103’s unifi-protect-local-ai](https://github.com/Olli0103/unifi-protect-local-ai) for portions of the control, adoption, TLS, worker and AI Port code. See [Keystone’s original NOTICE](https://github.com/sdona49/keystone-cloudkey/blob/4c6d2d1d0a12bfc442b80844edbfbf0043cfdfbd/NOTICE) for the full acknowledgements.

| Function | Model and distribution credits |
| --- | --- |
| Visual search | [Apple MobileCLIP2](https://github.com/apple/ml-mobileclip) and [felixhrdyn’s ONNX export](https://huggingface.co/felixhrdyn/mobileclip2-s0-onnx) |
| Face detection and matching | [InsightFace](https://github.com/deepinsight/insightface) |
| Plate detection and reading | [faisalthaheem’s Open LPR models](https://huggingface.co/faisalthaheem/open-lpr-models) and [ankandrew’s fast-plate-ocr](https://github.com/ankandrew/fast-plate-ocr) |
| AI Port object detection | [Megvii YOLOX](https://github.com/Megvii-BaseDetection/YOLOX) Tiny and Nano |
| Transcription | [OpenAI Whisper](https://github.com/openai/whisper) and [ONNX Community’s Tiny export](https://huggingface.co/onnx-community/whisper-tiny) |

Third-party components retain their respective licences. This project is independent of Ubiquiti. No public distribution licence has been selected for these packaging scripts.
