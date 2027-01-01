# CloudKey Gen2 Plus benchmarks

[Installation and configuration](README.md)

These measurements come from live camera workloads on CloudKey Gen2 Plus hardware with eight ARM64 CPU cores and 2.9 GiB of usable RAM per unit. Keystone ran locally on CPU, with Protect on a separate console. Each section describes a separate sample. Workload and camera activity varied between runs.

## Endurance test • approximately 27 hours

**The two units completed 7,730 of 7,841 finished jobs (98.6%).** Both ran YOLOX Nano, local Whisper Tiny INT8 and historical indexing. Neither service reported an automatic restart. **All three connected cameras recorded analysed frames and none reported a stall at capture.** The other three paired cameras were disconnected.

Service age comes from the systemd activation time and the host clock at collection. Each unit contributed one cumulative snapshot, taken roughly 90 seconds apart. The combined average was approximately **287 completed jobs per hour** over the observed service lifetimes. This includes multiple kinds of work on the same events.

### Reliability and indexing

| Metric | CloudKey 1 | CloudKey 2 | Combined |
| --- | ---: | ---: | ---: |
| Service age, rounded | 26 h 58 min | 26 h 59 min | — |
| Automatic restarts | 0 | 0 | 0 |
| All jobs completed / failed | 3,606 / 63 | 4,124 / 48 | 7,730 / 111 |
| Historical jobs completed / failed | 1,293 / 0 | 1,427 / 0 | 2,720 / 0 |
| Historical images indexed / skipped | 1,916 / 154 | 2,065 / 198 | 3,981 / 352 |
| Caption samples | 1,838 | 2,131 | 3,969 |
| Mean caption processing time | 13.23 s | 6.98 s | 9.87 s |
| Speech jobs completed / failed | 475 / 61 | 566 / 48 | 1,041 / 109 |
| Speech failure rate | 11.4% | 7.8% | 9.5% |
| Empty transcripts / segments | 167 / 1,058 | 175 / 1,307 | 342 / 2,365 |
| Mean transcriber time | 27.50 s | 27.33 s | — |

Speech accounted for 109 of 111 failures. The speech failure rate fell from 25.9% in the earlier mixed-load sample to 9.5%. Different workloads and sample lengths prevent attributing the change to Nano. A completed request can return an empty transcript.

All three queues were empty at capture on each unit, with one live job active per unit. Both search databases were healthy and both semantic indexes ready. The historical counters average about 148 indexed images per hour combined across the full run, including idle periods. The snapshots cannot establish when the backlog drained or whether Protect has more eligible events.

### Camera and host health

| Metric | CloudKey 1 | CloudKey 2 |
| --- | ---: | ---: |
| AI Port mode | Standard stream selection, Nano override | Nano low power |
| Connected cameras with analysed frames / connected | 2 / 2 | 1 / 1 |
| Connected cameras reporting a stall | 0 | 0 |
| Disconnected cameras still paired | 2 | 1 |
| Frames analysed / dropped | 136,875 / 8,960 | 96,785 / 351 |
| Detector frames / emitted events | 3,740 / 321 | 1,959 / 184 |
| Face events scanned / matches | 742 / 0 | 836 / 0 |
| Plate events / plates / uploads | 1,168 / 0 / 0 | 1,376 / 1 / 1 |
| Host non-idle CPU, mean / peak over five minutes | 20.1% / 63% | 17.3% / 86% |
| Service memory at capture | 1,374 MiB | 874 MiB |
| Host available memory | 379 MiB | 703 MiB |
| Disk swap used | 98.4 MiB | 0 |

Each CPU sample uses 60 five-second intervals, excluding the boot average. Both thermal logs showed the CPU frequency ceiling moving between 1.805 and 2.016 GHz. The last 30 entries per host cannot establish time spent throttled over the full run. A single memory snapshot cannot establish a leak.

Keystone flagged the three disconnected cameras as stalled because no frames arrived. They are excluded from the connected-camera counts. This snapshot cannot establish continuous availability over the whole run. CloudKey 2’s connected camera used an 848 × 480 substream. CloudKey 1's configuration label still read standard, but its inference counters confirmed Nano. Both face galleries were empty. Plate accuracy was unverified.

### CPU inference runs

| Model or stage | CloudKey 1 | CloudKey 2 |
| --- | ---: | ---: |
| AI Port YOLOX Nano | 5,357 | 1,959 |
| CLIP vision | 4,545 | 5,267 |
| CLIP text | 33 | 33 |
| Face detection | 1,924 | 1,440 |
| Face embedding | 43 | 21 |
| Plate detection | 8,710 | 3,009 |
| Plate OCR | 286 | 55 |
| Whisper encoder | 1,558 | 1,841 |
| Whisper decoder | 48,982 | 58,825 |

All nine model failure counters on each unit were zero. Jobs can still fail elsewhere in the pipeline. A speech job may invoke the decoder many times.

## Earlier mixed-load test with two CloudKeys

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
| Raw stall flags across all paired cameras | 2 | 1 |
| Frames analysed / dropped | 3,524 / 2,275 | 2,889 / 80 |
| Detector frames / events emitted | 549 / 439 | 90 / 34 |
| Mean / peak host non-idle CPU | 52.8% / 85% | 50.5% / 82% |
| Available memory | 657 MiB | 503 MiB |
| ZRAM swap used | 822.3 MiB | 440.5 MiB |
| Disk swap used | 168 KiB | 0 |
| Sampled clock across eight cores | 1.805 GHz | 2.016 GHz |
| TSENS range, raw readings | 577–651 | 580–693 |

CPU figures use 11 five-second intervals per host, excluding the boot average. Memory, clocks and sensors are point readings. Sensor scaling was unverified. Both logs showed relay interruptions. The earlier sample did not independently track camera connectivity. A stall flag alone cannot distinguish a disconnected camera from an analyser fault. Different camera counts, clocks, workloads and observation periods prevent attributing the performance differences to detector choice alone.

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
