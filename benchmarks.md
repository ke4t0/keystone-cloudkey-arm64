# CloudKey Gen2 Plus benchmarks

[Installation and configuration](README.md)

These measurements come from live camera workloads on CloudKey Gen2 Plus hardware with eight ARM64 CPU cores and 2.9 GiB of usable RAM per unit. Keystone ran locally on CPU, with Protect on a separate console. Each section describes a separate sample. Workload and camera activity varied between runs.

## Two CloudKeys under mixed load

**Both units processed historical events while also handling live work and speech requests.** Across the 434 seconds common to both log excerpts, the units logged 41 historical event completions and 66 indexed thumbnails. That works out to **5.67 events/min and 9.12 images/min combined**.

| Historical indexing during the shared interval | CloudKey 1 | CloudKey 2 | Combined |
| --- | ---: | ---: | ---: |
| Logged event completions | 24 | 17 | 41 |
| Indexed thumbnails | 36 | 30 | 66 |
| Events/min | 3.32 | 2.35 | 5.67 |
| Images/min | 4.98 | 4.15 | 9.12 |

Each log contained the last 30 historical completions. We counted entries after the later first timestamp through the earlier final timestamp, including gaps between batches. The calculation assumes aligned host clocks. It measures work logged across both processors and does not establish the number of unique events or maximum throughput.

### Workload and reliability

The following cumulative counters came from one snapshot per unit taken 68 seconds apart. The service start times differ. These totals cover longer periods than the shared interval above. Speech and historical jobs are already included in total jobs.

| Metric | CloudKey 1 | CloudKey 2 |
| --- | ---: | ---: |
| All jobs completed / failed | 817 / 42 | 959 / 40 |
| Historical jobs completed / failed | 370 / 0 | 449 / 0 |
| Historical images indexed / skipped | 496 / 52 | 601 / 33 |
| Historical jobs waiting at capture | 46 | 33 |
| Mean caption processing time | 12.56 s | 6.14 s |
| Caption samples | 359 | 363 |
| Speech jobs completed / failed | 88 / 42 | 147 / 40 |
| Speech failure rate among finished jobs | 32.3% | 21.4% |
| Empty transcripts / transcript segments | 39 / 145 | 61 / 213 |
| Mean transcriber time | 25.12 s | 27.38 s |
| CLIP vision inference runs | 1,075 | 1,048 |
| Face events scanned / matches | 231 / 0 | 275 / 0 |
| Plate events / plates / uploads | 144 / 1 / 1 | 111 / 0 / 0 |

Both historical workers were idle at capture while live jobs were active. Completed counters and log entries confirm earlier progress. Both logs also showed requests rejected when the historical queue filled. These rejections occur before admission, so zero failed historical jobs does not mean every request was accepted.

Speech accounted for all 82 recorded job failures across 317 finished speech requests (25.9%). Both logs contained speech timeouts. All reported model inference failure counters were zero. The logs do not establish a cause for every failed job. Both face galleries were empty, and the single plate upload was not checked for accuracy.

### AI Port and host resources

| Metric | CloudKey 1 | CloudKey 2 |
| --- | ---: | ---: |
| Detector profile | Standard, YOLOX Tiny | Low power, YOLOX Nano |
| Cameras reporting frames / paired | 2 / 4 | 1 / 2 |
| Stalled analysers | 2 | 1 |
| Frames analysed / dropped | 3,524 / 2,275 | 2,889 / 80 |
| Detector frames / events emitted | 549 / 439 | 90 / 34 |
| Mean / peak host non-idle CPU | 52.8% / 85% | 50.5% / 82% |
| Available memory | 657 MiB | 503 MiB |
| ZRAM swap used | 822.3 MiB | 440.5 MiB |
| Disk swap used | 168 KiB | 0 |
| Sampled clock across eight cores | 1.805 GHz | 2.016 GHz |
| TSENS range, raw readings | 577–651 | 580–693 |

CPU figures use 11 five-second intervals per host, excluding the boot average. Memory, clocks and sensors are point readings. Sensor scaling was unverified. Both logs showed relay interruptions. The stalled Nano camera was waiting for a substream. Different camera counts, clocks, workloads and observation periods prevent attributing the performance differences to detector choice alone.

## Earlier single-unit observations

### Find Anything and live indexing

The four-thread MobileCLIP2-S0 run completed **453 jobs with zero reported job failures**. The caption timer recorded 445 samples totalling 3,718.865 seconds, averaging **8.36 seconds per sample**. Some optional index frames timed out even when the parent job succeeded. The timing includes events with empty captions and measures processing time, not caption quality.

| Measurement | Observed result |
| --- | ---: |
| Semantic tag index size | 5,375 tags |
| Resumed index build, starting at 736 tags | 17 min 7 s |
| Cached index load after restart | 0.29 s |
| First text query after restart, including cache load | 802 ms |
| Warm semantic query parsing, 9 queries | 417–437 ms |

The search timings cover Keystone's query parsing. The Protect interface may take longer to display results. With lazy loading enabled, the semantic index can report zero tags until the first text query.

### AI Port in low-power mode

One ONVIF camera supplied a 3840 × 2160 main stream at 20 fps and an 848 × 480 substream at 10 fps. The relay used H.264. YOLOX Nano ran on two CPU threads with a 416 × 416 model input. Keystone used the substream for analysis with a detection target of 1 fps.

| Counter | First reading | Second reading | Change |
| --- | ---: | ---: | ---: |
| Frames analysed | 138 | 321 | +183 |
| Detector frames | 3 | 21 | +18 |
| Frames dropped | 0 | 10 | +10 |
| Events emitted | 0 | 10 | +10 |

The analyser reported no stall at either reading. Logs showed person and face events. Event counts include updates to existing detections. The sampling interval was unrecorded, so these counts cannot establish sustained frame rate or the number of unique subjects.

A separate 45-second host sample averaged **18.9% non-idle CPU** and peaked at **63%** across nine five-second intervals. This includes all host activity. No matched main-stream baseline was collected, so CPU savings remain unquantified.

### Local speech transcription

Whisper Tiny ran in English with INT8 quantisation, two ONNX threads and a 30-second audio limit per request. Both the encoder and decoder used the CPU.

| Audio length | Worker processing time | Transcript segments |
| --- | ---: | ---: |
| 24 s | 48.73 s | 5 |
| 14 s | 9.11 s | 0 |

The clip that produced text took about twice its audio duration to process. The second clip returned an empty transcript. Two clips are insufficient to estimate typical latency or accuracy. Worker timings and model-only timings have different scopes.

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
