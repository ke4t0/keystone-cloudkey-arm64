# Local observation only. No Protect writes, named identities or persistence.
class CloudKeyObserver:
    # Keep native inference failures outside the service process.
    child = """
import os, resource, sys
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
os.nice(5)
import numpy as np
import onnxruntime as ort
ort.disable_telemetry_events()
opts = ort.SessionOptions()
opts.intra_op_num_threads = 2
opts.inter_op_num_threads = 1
opts.enable_cpu_mem_arena = False
opts.enable_mem_pattern = False
opts.add_session_config_entry('session.intra_op.allow_spinning','0')
session = ort.InferenceSession('/opt/ks64-quality/osnet.onnx',opts,providers=['CPUExecutionProvider'])
images = np.frombuffer(sys.stdin.buffer.read(),dtype=np.uint8).reshape(-1,256,128,3)
batch = np.zeros((16,3,256,128),dtype=np.float32)
batch[:len(images)] = ((images.astype(np.float32)/255-[.485,.456,.406])/[.229,.224,.225]).transpose(0,3,1,2)
out = session.run(None,{'input':batch})[0][:len(images)]
norm = np.linalg.norm(out,axis=1,keepdims=True)
if not np.isfinite(out).all() or (norm<1e-7).any():
    raise ValueError('Invalid output')
sys.stdout.buffer.write((out/norm).astype(np.float32).tobytes())
"""

    def __init__(self):
        import queue, threading
        self.pending = queue.Queue(maxsize=2)
        self.lock = threading.Lock()
        self.gallery = []
        self.last_error = None
        self.counts = dict.fromkeys(('scans','queued','noBoxes','busy','lowMemory','duplicates',
            'poorCrop','embedded','crossCameraQueries','pairs','below60','from60','from75',
            'from90','errors','lastBatchMs'),0)

    def report(self):
        with self.lock:
            return dict(self.counts,mode='observe',pending=self.pending.qsize(),lastError=self.last_error)

    def add(self,key,n=1):
        with self.lock:
            self.counts[key] += n

    def failure(self,exc):
        with self.lock:
            self.counts['errors'] += 1
            code = getattr(exc,'returncode',None)
            self.last_error = type(exc).__name__ if code is None else f'child exit {code}'

    def attach(self,worker):
        import threading
        from .worker import collect_person_boxes
        original = worker._scan_faces
        async def scan(body, frame_cache, *, clip_start, clip_end, priority_ts):
            result = await original(body,frame_cache,clip_start=clip_start,clip_end=clip_end,
                                    priority_ts=priority_ts)
            try:
                self.add('scans')
                if worker._queue.qsize() or worker.live_active>1 or self.pending.full():
                    self.add('busy')
                elif body.get('camera') and body.get('event') and frame_cache:
                    boxes = collect_person_boxes(body,clip_start,clip_end)
                    self.offer(str(body['camera']),str(body['event']),boxes,frame_cache,priority_ts)
                else:
                    self.add('noBoxes')
            except Exception as exc:
                self.failure(exc)
            return result
        threading.Thread(target=self.loop,args=(worker,),daemon=True,name='ks-observe').start()
        worker._scan_faces = scan

    def offer(self,camera,event,boxes,frames,priority):
        import time
        tracks = {}
        times = list(dict.fromkeys(t for t in [*priority,*frames] if t in frames))[:3]
        for ts,track,box,kind in boxes:
            if kind!='person' or not times:
                continue
            t = min(times,key=lambda t:abs(t-ts))
            if abs(t-ts)>500 or len(frames[t])>4194304:
                continue
            if track not in tracks and len(tracks)>=4:
                continue
            choices = tracks.setdefault(track,{})
            if t not in choices or abs(ts-t)<choices[t][0]:
                choices[t] = (abs(ts-t),tuple(box),frames[t])
        if not tracks:
            self.add('noBoxes')
            return
        self.pending.put_nowait((time.monotonic(),camera,event,tracks))
        self.add('queued')

    @staticmethod
    def best(choices):
        from PIL import Image
        from io import BytesIO
        import numpy as np
        best = None
        score = 0
        for _,box,data in choices.values():
            x,y,w,h = [v/1000 for v in box]
            if not (0<=x<x+w<=1.001 and 0<=y<y+h<=1.001):
                continue
            with Image.open(BytesIO(data),formats=['JPEG','PNG']) as im:
                if im.width*im.height>10000000:
                    continue
                width,height = w*im.width,h*im.height
                if width<32 or height<80 or not .18<=width/height<=1.1:
                    continue
                im.draft('RGB',(960,540))
                rect = (round(x*im.width),round(y*im.height),
                        round((x+w)*im.width),round((y+h)*im.height))
                rgb = im.crop(rect).convert('RGB').resize((128,256),Image.Resampling.BILINEAR)
                grey = np.asarray(rgb.convert('L'),dtype=np.float32)
                sharp = np.diff(grey,axis=0).var()+np.diff(grey,axis=1).var()
                quality = sharp*min(height,400)*max(0,1-abs(grey.mean()-128)/120)
                if quality>score:
                    best,score = rgb.tobytes(),quality
        return best

    @staticmethod
    def available():
        with open('/proc/meminfo') as f:
            return any(line.startswith('MemAvailable:') and int(line.split()[1])>=320*1024 for line in f)

    @classmethod
    def infer(cls,crops):
        import subprocess, sys
        import numpy as np
        out = subprocess.run([sys.executable,'-I','-B','-c',cls.child],
            input=b''.join(crops),stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
            env={'OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'2','MALLOC_ARENA_MAX':'2'},
            check=True,timeout=15)
        return np.frombuffer(out.stdout,dtype=np.float32).reshape(len(crops),512)

    def process(self,item):
        import time
        stamp,camera,event,tracks = item
        if not self.available():
            self.add('lowMemory')
            return
        keys,images = [],[]
        for track,choices in tracks.items():
            key = (camera,event,track)
            if any(old==key for _,old,_ in self.gallery):
                self.add('duplicates')
                continue
            image = self.best(choices)
            if image is None:
                self.add('poorCrop')
                continue
            keys.append(key)
            images.append(image)
        if not images:
            return False
        start = time.monotonic()
        vectors = self.infer(images)
        with self.lock:
            self.counts['lastBatchMs'] = round((time.monotonic()-start)*1000)
        for key,vector in zip(keys,vectors):
            scores = [float(vector@v) for t,k,v in self.gallery if k[0]!=camera and 0<=stamp-t<=300]
            if scores:
                self.add('pairs',len(scores))
                self.add('crossCameraQueries')
                high = max(scores)
                self.add('from90' if high>=.90 else 'from75' if high>=.75 else
                         'from60' if high>=.60 else 'below60')
            self.gallery.append((stamp,key,vector.copy()))
            self.gallery = self.gallery[-64:]
            self.add('embedded')
        return True

    def loop(self,worker):
        import time,queue
        until = 0
        while True:
            self.gallery = [row for row in self.gallery if time.monotonic()-row[0]<300]
            try:
                item = self.pending.get(timeout=1)
            except queue.Empty:
                continue
            try:
                now = time.monotonic()
                if now<until or now-item[0]>8 or worker.live_active>1 or worker._queue.qsize():
                    self.add('busy')
                elif self.process(item):
                    until = time.monotonic()+3
            except Exception as exc:
                self.failure(exc)
                until = time.monotonic()+30
            finally:
                del item
                self.pending.task_done()
