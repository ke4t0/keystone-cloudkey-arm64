"""Targeted edits to the pinned Keystone sources. No model weights or event data."""
import hashlib

HASHES = {
    'lpr': {'4260cdc5ef2c74ccbc17d6d015d06ef7e6c56eaa312d030d174318e424d31620'},
    'worker': {'1e03e881806d1509b5a9bef9a8f8dbcb2949d4662004bc3aa46d4c81013e4f26',
               'ab5974ac65c086c455bff722b02c2a2c76a3dfa2064fbe6136328688db5820f9',
               'dad0dc9494b2342a5ce0ff9f2677d1d641bec0e5fd7eeb4e0eeff403a7eeac83'},
    'aiport': {'9872e67cc22ae72b8f7f00537a2148f8e49bd7a6976c9de5642f724924ce82a9',
               '524ab9d0dde6fc8950b9ac9eb492e682be46b2fc03517ab10b274a616b66220d'}
}
AU = '''    # Optional AU hints. Incomplete layouts always require supporting OCR evidence.
    "au": PlateFormat(
        key="au", regions=frozenset({"Australia"}),
        patterns=(
            re.compile(r"[0-9]{3}(?:[A-Z]{3}|[A-Z][0-9][A-Z]|[A-Z]{2}[0-9])"),
            re.compile(r"[A-Z]{3}[0-9]{3}|[A-Z]{2}[0-9]{2}[A-Z]{2}"),
            re.compile(r"[A-Z]{2}[0-9]{3}|[A-Z]{3}[0-9]{2}"),
        ), complete=False,
    ),
'''
STAGES = ('frames candidates small aspect overlay duplicate ocrInputs invalidLength '
          'invalidText lowConfidence accepted frameErrors').split()
BASE_STAGES = STAGES.copy()
STAGES += ['below50','score50to55','score55to60','score60to65','score65plus']
EVENTS = ('zoneRejected trackRejected stationarySuppressed ineligible noImages '
          'uploadAttempts uploadFailed uploadSucceeded').split()


def patch(original, enhanced, au, *, legacy=False):
    result = dict(original)
    for key, hashes in HASHES.items():
        if hashlib.sha256(original[key].encode()).hexdigest() not in hashes:
            raise ValueError('Unsupported '+key+'.py. Original source or supported add-on required.')

    def edit(name, old, new):
        if result[name].count(old)!=1:
            raise ValueError('Unexpected patch location in '+name+" "+repr(old[:50]))
        result[name]=result[name].replace(old,new)

    def l(old,new):
        edit('lpr',old,new)

    l('    # Common US serial layouts.',AU+'    # Common US serial layouts.')
    if enhanced:
        l('normalize_ocr_model(getattr(config, "ocr_model", DEFAULT_OCR_MODEL))','"cct_s_v2"')
    if au:
        l('getattr(config, "plate_formats", DEFAULT_PLATE_FORMATS)','["au"]')
    l('        self.plates_detected = 0',f'''        self.ks_counts = {{k: 0 for k in {EVENTS!r}}}
        self.ks_sources = {{s: {{k: 0 for k in {(BASE_STAGES if legacy else STAGES)!r}}} for s in ("aiKey","aiPort")}}
        self.plates_detected = 0''')
    l('            "platesDetected": self.plates_detected,',f'''            "plateDiagnostics": {{
                "enhanced": {enhanced!r}, "australian": {au!r},
                "sources": {{s: dict(counts) for s,counts in self.ks_sources.items()}},
                "events": dict(self.ks_counts),
                "limits": {{k: getattr(self.config, k) for k in ("threads","min_det_score",
                    "min_plate_px","min_ocr_confidence","max_frames")}},
            }},
            "platesDetected": self.plates_detected,''')
    sig='    ) -> list[PlateDetection]:\n        """Detect + read plates inside'
    l(sig,'        ks_source: str = "aiPort",\n'+sig)
    l('        fw, fh = frame.size','''        counts = self.ks_sources[ks_source]
        counts["frames"] += 1
        fw, fh = frame.size''')
    l('                    vehicle_tracker_ids=[tid for tid, _box in todo],','''                    ks_source="aiKey",
                    vehicle_tracker_ids=[tid for tid, _box in todo],''')
    l('                LOG.debug("LPR frame failed: %s", exc)','''                self.ks_sources["aiKey"]["frameErrors"] += 1
                LOG.debug("LPR frame failed: %s", exc)''')
    l('                if min(pw, ph) < int(self.config.min_plate_px) or not _MIN_ASPECT <= pw / ph <= _MAX_ASPECT:', '''                counts["candidates"] += 1
                if min(pw, ph) < int(self.config.min_plate_px):
                    counts["small"] += 1
                    continue
                if not _MIN_ASPECT <= pw / ph <= _MAX_ASPECT:
                    counts["aspect"] += 1''')
    l('norm[1] >= 1.0 - _OVERLAY_BAND:', '''norm[1] >= 1.0 - _OVERLAY_BAND:
                    counts["overlay"] += 1''')
    l('        self.plates_detected += len(found)', '''        counts["ocrInputs"] += len(found)
        self.plates_detected += len(found)''')
    l('                if dup is not None:', '''                if dup is not None:
                    counts["duplicate"] += 1''')
    l('    max_chars: int = 10,\n) -> list[tuple[str, float]]:', '''    max_chars: int = 10,
    length_check: list[bool] | None = None,
) -> list[tuple[str, float]]:''')
    l('    merged: dict[str, float] = {}', '''    if length_check is not None:
        length_check.append(any(min_chars <= len(seq.replace(OCR_PAD_CHAR, "")) <= max_chars
                                for _, seq in beams))
    merged: dict[str, float] = {}''')
    l('        batch_reads = self._ocr(crops + enhanced)', '''        lengths = []
        batch_reads = self._ocr(crops + enhanced, lengths)
        for j, idx in enumerate(small):
            lengths[idx] |= lengths[len(crops)+j]''')
    l('def _ocr(self, crops: list[Image.Image])','def _ocr(self, crops: list[Image.Image], lengths=None)')
    l('                min_chars=int(self.config.min_plate_chars),','''                length_check=lengths,
                min_chars=int(self.config.min_plate_chars),''')
    l('        for (norm, score, tid), crop, read in zip(found, crops, reads, strict=True):',
      '        for i, ((norm, score, tid), crop, read) in enumerate(zip(found, crops, reads, strict=True)):')
    l('            if not cands or cands[0][1] < float(self.config.min_ocr_confidence):','''            if not cands:
                counts["invalidText" if lengths[i] else "invalidLength"] += 1
                continue
            if cands[0][1] < float(self.config.min_ocr_confidence):
                counts["lowConfidence"] += 1''')
    l('        self.plates_recognized += len(out)','''        counts["accepted"] += len(out)
        self.plates_recognized += len(out)''')
    edit('aiport','            self.lpr.last_error = f"{type(exc).__name__}: {exc}"','''            self.lpr.ks_sources["aiPort"]["frameErrors"] += 1
            self.lpr.last_error = f"{type(exc).__name__}: {exc}"''')
    edit('aiport','                                            await self._record_plate(cam, plate)','''                                            await self._record_plate(cam, plate)
                                        else:
                                            self.lpr.ks_counts["zoneRejected"] += 1''')
    edit('aiport','                await self._record_plate(cam, chosen)','''                await self._record_plate(cam, chosen)
            else:
                self.lpr.ks_counts["trackRejected"] += 1''')
    edit('worker','            self.lpr_plates += len(plate_result.plates)','''            self.lpr.ks_counts["stationarySuppressed"] += len(plate_result.suppressed_plates)
            self.lpr_plates += len(plate_result.plates)''')
    old='''        delivered = await self._deliver_event_caption(
            job, self._post_caption(job, ram_payload, animal_results, snapshot_images, extra_parts)
        )'''
    edit('worker',old,'''        plate_stats = self.lpr.ks_counts if self.lpr is not None else None
        sending_plate = plate_stats is not None and "lpr" in extra_parts
        if sending_plate:
            plate_stats["uploadAttempts"] += 1
        elif plate_stats is not None and plate_result and plate_result.plates:
            eligible = self.config.lpr.native_protect and self._can_record_plates(body)
            plate_stats["noImages" if eligible else "ineligible"] += 1
        try:
            delivered = await self._deliver_event_caption(
                job, self._post_caption(job, ram_payload, animal_results, snapshot_images, extra_parts)
            )
        except Exception:
            if sending_plate:
                plate_stats["uploadFailed"] += 1
            raise
        if sending_plate:
            plate_stats["uploadSucceeded" if delivered else "uploadFailed"] += 1''')
    if not legacy:
        old = "            if cands[0][1] < float(self.config.min_ocr_confidence):"
        l(old, """            score_band = float(cands[0][1])
            counts["below50" if score_band < .50 else "score50to55" if score_band < .55
                   else "score55to60" if score_band < .60 else "score60to65" if score_band < .65
                   else "score65plus"] += 1
""" + old)
    return result
