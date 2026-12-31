# CloudKey Gen2 Plus benchmarks

[Installation and configuration](README.md)

These measurements come from live camera workloads on CloudKey Gen2 Plus hardware with eight ARM64 CPU cores and 2.9 GiB of usable RAM per unit. Keystone ran locally on CPU, with Protect on a separate console. Each section describes a separate sample. Workload and camera activity varied between runs.

## Find Anything and live indexing

The four-thread MobileCLIP2-S0 run completed **453 jobs with zero reported job failures**. The caption timer recorded 445 samples totalling 3,718.865 seconds, averaging **8.36 seconds per sample**. Some optional index frames timed out even when the parent job succeeded. The timing includes events with empty captions and measures processing time, not caption quality.

| Measurement | Observed result |
| --- | ---: |
| Semantic tag index size | 5,375 tags |
| Resumed index build, starting at 736 tags | 17 min 7 s |
| Cached index load after restart | 0.29 s |
| First text query after restart, including cache load | 802 ms |
| Warm semantic query parsing, 9 queries | 417–437 ms |

The search timings cover Keystone's query parsing. The Protect interface may take longer to display results. With lazy loading enabled, the semantic index can report zero tags until the first text query.

## AI Port in low-power mode

One ONVIF camera supplied a 3840 × 2160 main stream at 20 fps and an 848 × 480 substream at 10 fps. The relay used H.264. YOLOX Nano ran on two CPU threads with a 416 × 416 model input. Keystone used the substream for analysis with a detection target of 1 fps.

| Counter | First reading | Second reading | Change |
| --- | ---: | ---: | ---: |
| Frames analysed | 138 | 321 | +183 |
| Detector frames | 3 | 21 | +18 |
| Frames dropped | 0 | 10 | +10 |
| Events emitted | 0 | 10 | +10 |

The analyser reported no stall at either reading. Logs showed person and face events. Event counts include updates to existing detections. The sampling interval was unrecorded, so these counts cannot establish sustained frame rate or the number of unique subjects.

A separate 45-second host sample averaged **18.9% non-idle CPU** and peaked at **63%** across nine five-second intervals. This includes all host activity. No matched main-stream baseline was collected, so CPU savings remain unquantified.

## Local speech transcription

Whisper Tiny ran in English with INT8 quantisation, two ONNX threads and a 30-second audio limit per request. Both the encoder and decoder used the CPU.

| Audio length | Worker processing time | Transcript segments |
| --- | ---: | ---: |
| 24 s | 48.73 s | 5 |
| 14 s | 9.11 s | 0 |

The clip that produced text took about twice its audio duration to process. The second clip returned an empty transcript. Two clips are insufficient to estimate typical latency or accuracy. Worker timings and model-only timings have different scopes.

## Historical indexing and remaining tests

Both units reported zero queued, active, completed and failed historical jobs in the observed snapshots. **Historical indexing throughput remains unmeasured.** The configured queue capacity of 50 per unit describes waiting slots, not events per second.

Other open measurements include sustained multi-camera throughput, recording continuity, face identification accuracy, plate recognition accuracy and performance under simultaneous transcription and indexing.

## Repeat the measurements

Run these read-only commands on the CloudKey. The first samples host CPU for one minute. Exclude the first data row, which summarises activity since boot.

```bash
vmstat 5 13
```

Capture the following counters before and after a fixed interval on the same unit. A Keystone restart resets the counters.

```bash
date -u
ip netns exec ks64lab curl -fsS http://127.0.0.1:8088/metrics |
  grep -E '^keystone_(jobs_|caption_duration_|retroactive_|stt_|search_semantic_index_ready|inference_failures_)'
```

- For mean caption processing time, divide the change in the duration sum by the change in the sample count. Skip intervals with no new samples.
- For historical images per minute, divide the increase in indexed images by elapsed minutes while historical work is available. Record skipped images and failed jobs separately.
- For a thread-count comparison, keep camera count, stream settings and workload as similar as possible. Record live queue depth, available RAM and swap activity alongside throughput.
- Share aggregate results only. Keep raw logs, device identifiers, build details and transcripts private.
