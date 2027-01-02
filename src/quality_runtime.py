# CloudKey CPU-only extensions. Embedded into the pinned runtime by quality.py.
import threading as _ks_threading


class CloudKeyQuality:
    def __init__(self, mode):
        self.mode = mode
        self.lock = _ks_threading.Lock()
        self.session = None
        self.counts = dict.fromkeys((
            'frameComparisons','frameChanges','ocrRetries','ocrRecovered',
            'vadChecked','vadNegative','vadNegativeWithSegments','vadSkipped',
            'vadErrors','frameErrors','ocrErrors'),0)

    def count(self, key):
        with self.lock:
            self.counts[key] += 1

    def report(self):
        with self.lock:
            return dict(self.counts,mode=self.mode,vadLoaded=self.session is not None)

    @staticmethod
    def frame_score(data, boxes):
        from PIL import Image, ImageStat
        from io import BytesIO
        import numpy as np
        with Image.open(BytesIO(data)) as img:
            if img.width*img.height > 16000000:
                return 0
            img.draft('L',(480,270))
            x,y,r,b = max(boxes,key=lambda v:(v[2]-v[0])*(v[3]-v[1]))
            region = img.crop((int(x*img.width),int(y*img.height),int(r*img.width),int(b*img.height))).convert('L')
            if min(region.size)<8:
                return 0
            region.thumbnail((128,128))
            lum = ImageStat.Stat(region).mean[0]
            a = np.asarray(region,dtype=np.float32)
            edges = 4*a[1:-1,1:-1]-a[2:,1:-1]-a[:-2,1:-1]-a[1:-1,2:]-a[1:-1,:-2]
            return float(edges.var()) * max(.1,1-abs(lum-128)/135) * ((r-x)*(b-y))**.5

    def rank(self, cache, priority, boxes, regions):
        order = list(dict.fromkeys(t for t in [*priority,*sorted(cache)] if t in cache))[:3]
        if len(order)<2 or not boxes:
            return priority
        # Only compare the same subject. Never replace an earlier multi-person frame.
        if len({row[1] for row in boxes})!=1:
            return priority
        scores = [(self.frame_score(cache[t],rects),t) for t in order if (rects:=regions(boxes,t))]
        if len(scores)<2 or scores[0][1]!=order[0]:
            return priority
        self.count('frameComparisons')
        best,t = max(scores,key=lambda pair:pair[0])
        if best > 1.25*scores[0][0] and best>0:
            self.count('frameChanges')
            return [t,*priority]
        return priority

    @staticmethod
    def variants(crop):
        from PIL import Image, ImageFilter, ImageOps, ImageStat
        grey = crop.convert('L')
        grey.thumbnail((384,144))
        smooth = grey.filter(ImageFilter.GaussianBlur(.85))
        contrast = ImageOps.autocontrast(smooth,cutoff=1)
        if ImageStat.Stat(grey).mean[0]<95:
            contrast = contrast.point([round(255*(i/255)**.72) for i in range(256)])
        # Fit the slope of high-contrast strokes to correct mild camera roll only.
        import numpy as np
        import math
        a = np.asarray(contrast,dtype=np.float32)
        if min(a.shape)<8:
            return None
        y,x = np.nonzero(np.abs(np.diff(a,axis=1))>55)
        if len(x)>20 and x.std()>a.shape[1]*.14:
            slope = float(((x-x.mean())*(y-y.mean())).mean()/x.var())
            angle = math.degrees(math.atan(slope))
            if 1.5<=abs(angle)<=10:
                contrast = contrast.rotate(angle,Image.Resampling.BICUBIC,expand=True,
                                           fillcolor=int(np.median(a)))
        sharp = ImageOps.autocontrast(grey.filter(ImageFilter.MedianFilter(3)),cutoff=2)
        sharp = sharp.filter(ImageFilter.UnsharpMask(radius=2,percent=60,threshold=4))
        return [contrast.convert('RGB'),sharp.convert('RGB')]

    def retry(self, original, crops, reads, threshold, formats=()):
        # Bound extra CPU. Keep the original reading unless both transforms agree.
        budget = 2
        for i,read in enumerate(reads):
            if budget==0:
                break
            if read.candidates and read.candidates[0][1]>=threshold:
                continue
            images = self.variants(crops[i])
            if not images:
                continue
            budget -= 1
            self.count('ocrRetries')
            a,b = original(images)
            if not a.candidates or not b.candidates:
                continue
            text,score = a.candidates[0]
            floor = min(score,b.candidates[0][1])
            supported = any(t==text for t,_ in read.candidates[:3])
            au = any(fmt.key=='au' and fmt.matches(text) for fmt in formats)
            if (text==b.candidates[0][0] and floor>=threshold
                    and (supported or (au and floor>=.95))):
                reads[i] = min((a,b),key=lambda r:r.candidates[0][1])
                self.count('ocrRecovered')
        return reads

    def speech(self, audio):
        import numpy as np
        if self.session is None:
            import onnxruntime as ort
            opts = ort.SessionOptions()
            opts.intra_op_num_threads = opts.inter_op_num_threads = 1
            opts.add_session_config_entry('session.intra_op.allow_spinning','0')
            self.session = ort.InferenceSession('/opt/ks64-quality/silero.onnx',opts,
                                                providers=['CPUExecutionProvider'])
        state = np.zeros((2,1,128),dtype=np.float32)
        sr = np.array(16000,dtype=np.int64)
        samples = np.pad(np.asarray(audio,dtype=np.float32),(64,(-len(audio))%512))
        for start in range(0,len(audio),512):
            score,state = self.session.run(None,dict(input=samples[None,start:start+576],state=state,sr=sr))
            prob = float(score.item())
            if not 0<=prob<=1:
                raise ValueError('Invalid VAD result')
            if prob>=.20:
                return True
        return False

    def transcribe(self, original, audio):
        if len(audio)<8000 or len(audio)>480000:
            return original(audio)
        try:
            voiced = self.speech(audio)
            self.count('vadChecked')
        except Exception:
            self.count('vadErrors')
            return original(audio)
        if not voiced:
            self.count('vadNegative')
            if self.mode=='filter':
                self.count('vadSkipped')
                return []
        result = original(audio)
        if not voiced and result:
            self.count('vadNegativeWithSegments')
        return result

    def attach(self, runtime):
        import asyncio
        from .worker import collect_person_boxes, face_search_regions, event_may_contain_people
        if runtime.faces is not None:
            scan = runtime.worker._scan_faces
            async def select(body,frame_cache,*,clip_start,clip_end,priority_ts):
                try:
                    if len(frame_cache)>1 and event_may_contain_people(body):
                        boxes = collect_person_boxes(body,clip_start,clip_end)
                        priority_ts = await asyncio.to_thread(self.rank,frame_cache,priority_ts,boxes,face_search_regions)
                except Exception:
                    self.count('frameErrors')
                return await scan(body,frame_cache,clip_start=clip_start,clip_end=clip_end,priority_ts=priority_ts)
            runtime.worker._scan_faces = select
        if runtime.lpr is not None:
            ocr = runtime.lpr._ocr
            def refine(crops,*args,**kwargs):
                reads = ocr(crops,*args,**kwargs)
                try:
                    return self.retry(ocr,crops,list(reads),runtime.config.lpr.min_ocr_confidence,
                                      runtime.lpr.plate_formats)
                except Exception:
                    self.count('ocrErrors')
                    return reads
            runtime.lpr._ocr = refine
        if runtime.stt is not None and runtime.config.stt.backend=='onnx':
            transcribe = runtime.stt._transcribe_sync
            gate = _ks_threading.Lock()
            def check(audio):
                with gate:
                    return self.transcribe(transcribe,audio)
            runtime.stt._transcribe_sync = check
