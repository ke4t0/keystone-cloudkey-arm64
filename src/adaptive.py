"""Opt-in CloudKey queue policy and local aggregate sampling."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import time

lib = runpy.run_path(str(Path(__file__).with_name('low-power.py')))
BASE, ROOT, UNIT, status, atomic, require = (
    lib[k] for k in ('BASE','ROOT','UNIT','status','atomic','require'))
WORKER = lib['SOURCE'].with_name('worker.py')
BACKUP = BASE / 'worker-before-adaptive.py'
DIGEST = 'ab5974ac65c086c455bff722b02c2a2c76a3dfa2064fbe6136328688db5820f9'


def patch(raw):
    require(hashlib.sha256(raw).hexdigest() == DIGEST, 'Unknown worker revision. No changes made.')
    text = raw.decode()
    def change(a,b):
        nonlocal text
        text = lib['replace_one'](text,a,b)

    policy = Path(__file__).with_name('scheduler.py').read_text()
    change('_SPEECH_HOLD_SECONDS = 75.0',policy+'\n_SPEECH_HOLD_SECONDS = 15.0')
    change('self._retro_concurrency = 1','self.cloudkey = CloudKeyPolicy()')
    change('worker_count = max(2, self.config.vision.max_concurrency + 1)',
           'worker_count = 3  # two foreground slots, plus capacity for backfill')
    change('speech_max_audio: float | None = None)', 'speech_max_audio: float | None = None, speech_busy=False)')
    change('            if job.operation in _EVENT_CAPTIONS:\n                return not allow_captions',
           '''            if speech_busy and job.operation == "speechToText":
                return True
            if job.operation in _EVENT_CAPTIONS:
                return not allow_captions''')
    change('        if not waits(self._queue[0]):','''        # Aged speech can pass normal captions. Keep interactive work first.
        if not speech_busy and self._queue[0].priority >= 2:
            now = time.monotonic()
            urgent = min((j for j in self._queue if j.operation == "speechToText"
                          and now - j.admitted_at >= 20), default=None)
            if urgent is not None:
                self._queue.remove(urgent)
                heapq.heapify(self._queue)
                return urgent
        if not waits(self._queue[0]):''')
    change('            # Leave excess captions queued', '''            self.cloudkey.sample()
            if self.live_active == 1 and self.cloudkey.defer_second(self._queue._queue[0]):
                if not self._speech_timer:
                    self._speech_timer = asyncio.get_running_loop().call_later(1, self._end_speech_wait)
                return None
            if self.live_active >= 2:
                return None
            # Leave excess captions queued''')
    change('            job = self._queue.get_runnable(', '''            job = self._queue.get_runnable(
                speech_busy=self._active_by_category["stt"] > 0,''')
    change('        if self.retro_active < self._retro_concurrency and not self._retro_queue.empty():',
           '''        if self._retro_queue.empty() or self.live_active:
            return None
        self.cloudkey.sample()
        if self.cloudkey.limit == 0 and not self._speech_timer:
            self._speech_timer = asyncio.get_running_loop().call_later(3, self._end_speech_wait)
        if self.retro_active < self.cloudkey.limit:''')
    change('                    self._queue.task_done()','''                    self._queue.task_done()
                    self._work_ready.set()''')
    change('                        if delay_ms > 0:', '''                        if self.cloudkey.mode == "paced":
                            delay_ms = max(750, delay_ms)
                        if delay_ms > 0:''')
    change('                raise RuntimeError("Retroactive queue is full")',
           '                self.cloudkey.refused += 1\n                raise RuntimeError("Retroactive queue is full")')
    change('                        self.stt_failed += 1\n                    self._record_job_failure',
           '                        self.stt_failed += 1\n                        self.cloudkey.speech_timeouts += 1\n                    self._record_job_failure')
    change('                    self.stt_failed += 1\n                cam_id, evt_id',
           '''                    self.stt_failed += 1
                    if isinstance(exc, TimeoutError) or "TimeoutError" in str(exc):
                        self.cloudkey.speech_timeouts += 1
                cam_id, evt_id''')
    change('            "retroactiveQueued": retro_queued,','''            "adaptive": self.cloudkey.report(),
            "retroactiveQueued": retro_queued,''')
    change('        for task in self._tasks:\n            task.cancel()', '''        if self._speech_timer:
            self._speech_timer.cancel()
            self._speech_timer = None
        for task in self._tasks:
            task.cancel()''')
    return text.encode()


def healthy(before, current):
    return bool(current['worker'].get('adaptive')) and connections_ready(before,current)


def connections_ready(before, current):
    if not (current['control']['connected'] and current['search']['connected']):
        return False
    if before.get('stt',{}).get('ready') and not current.get('stt',{}).get('ready'):
        return False
    old = before.get('aiport',{})
    port = current.get('aiport',{})
    if old.get('connected') and not port.get('connected'):
        return False
    expected = {c['deviceId'] for c in old.get('pairedCameras',[])
                if c.get('framesAnalyzed',0) and not c.get('analyzerStalled')}
    return expected.issubset({c['deviceId'] for c in port.get('pairedCameras',[])
                              if c.get('framesAnalyzed',0)>=2 and not c.get('analyzerStalled')})


def restart():
    subprocess.run(['systemctl','restart',UNIT],check=True)


def restore():
    old = BACKUP.read_bytes()
    current = WORKER.read_bytes()
    require(current in (old,patch(old)) or hashlib.sha256(current).hexdigest() ==
            'dad0dc9494b2342a5ce0ff9f2677d1d641bec0e5fd7eeb4e0eeff403a7eeac83',
            'Worker changed. Refusing overwrite.')
    atomic(WORKER,old,0o644)
    restart()
    BACKUP.unlink()
    print('Restored original worker. Allow time for reconnection.')


def activate():
    require(not BACKUP.exists(), 'Already staged. Use adaptive-status or adaptive-off.')
    before = status()
    require(before['control']['connected'] and before['search']['connected'], 'Connect AI Key first.')
    old = WORKER.read_bytes()
    new = patch(old)
    subprocess.run(['chroot',str(ROOT),'/usr/local/bin/python3','-S','-c',
                    'import sys;compile(sys.stdin.buffer.read(),"worker.py","exec")'],input=new,check=True)
    require(WORKER.read_bytes()==old, 'Worker changed during checks.')
    atomic(BACKUP,old,0o600)
    try:
        atomic(WORKER,new,0o644)
        print('Restarting. Checking connections, speech and previously active cameras.',flush=True)
        restart()
        deadline = time.monotonic()+180
        while time.monotonic()<deadline:
            time.sleep(5)
            try:
                current = status()
            except (subprocess.CalledProcessError,ValueError):
                continue
            if healthy(before,current):
                print('Adaptive scheduling enabled.')
                return
        raise RuntimeError('Startup checks timed out.')
    except BaseException:
        print('Restoring the original worker.',file=sys.stderr)
        restore()
        raise


COUNTERS = ('completed','failed','retroactiveCompleted','retroactiveFailed',
            'retroactiveImagesIndexed','retroactiveImagesSkipped','sttCompleted','sttFailed',
            'sttEmpty','sttSegments','captionCount','captionTotalMs')


def aggregate(s):
    w = s['worker']
    policy = w.get('adaptive',{})
    cameras = s.get('aiport',{}).get('pairedCameras',[])
    result = {k:int(w[k]) for k in COUNTERS}
    for k in ('speechTimeouts','backfillRejected','liveHolds'):
        if k in policy:
            result[k] = int(policy[k])
    lpr = s.get('lpr') or {}
    diag = lpr.get('plateDiagnostics') or {}
    for k in ('framesScanned','platesDetected','platesRecognized','aiKeyEvents','aiKeyPlates','aiKeyUploads'):
        if k in lpr:
            result['lpr.'+k] = int(lpr[k])
    if diag:
        from plate_patch import EVENTS, STAGES
        for source in ('aiKey','aiPort'):
            for key in STAGES:
                if key in diag['sources'][source]:
                    result['lpr.'+source+'.'+key] = int(diag['sources'][source][key])
        for key in EVENTS:
            result['lpr.events.'+key] = int(diag['events'][key])
    mode = policy.get('mode')
    return dict(counters=result,
                lprProfile=dict(enhanced=bool(diag.get('enhanced')),australian=bool(diag.get('australian')),
                                diagnostics=bool(diag)),
                mode=mode if mode in ('balanced','paced','spare-capacity','memory-pause') else 'stock',
                connected=bool(s['control']['connected'] and s['search']['connected']),
                queued={k:int(w[k]) for k in ('liveQueued','retroactiveQueued','sttQueued')},
                paired=len(cameras),
                stalledFlags=sum(bool(c.get('analyzerStalled')) for c in cameras))


def ticks():
    with open('/proc/stat') as f:
        v = list(map(int,f.readline().split()[1:9]))
    return sum(v), v[3]


def memory():
    with open('/proc/meminfo') as f:
        return next(int(l.split()[1])//1024 for l in f if l.startswith('MemAvailable:'))


def invocation():
    v = subprocess.check_output(['systemctl','show','-p','InvocationID','--value',UNIT],text=True).strip()
    require(v and v.strip('0'), 'Missing service invocation ID.')
    return v


def delta(a,b,seconds):
    d = {k:b[k]-v for k,v in a.items()}
    require(min(d.values())>=0,'Counters reset. Repeat the sample.')
    speech = d['sttCompleted']+d['sttFailed']
    d['speechFailurePercent'] = round(100*d['sttFailed']/speech,2) if speech else None
    d['meanCaptionMs'] = round(d['captionTotalMs']/d['captionCount']) if d['captionCount'] else None
    for k in ('retroactiveCompleted','retroactiveImagesIndexed','completed'):
        d[k+'PerMinute'] = round(60*d[k]/seconds,3)
    return d


def benchmark(duration):
    require(10<=duration<=604800,'Use 10 to 604800 seconds.')
    identity = invocation()
    first = aggregate(status())
    begin = time.monotonic()
    low = memory()
    initial = prev = ticks()
    peak = 0
    samples = 0
    print('Collecting aggregate benchmark for',duration,'seconds.',file=sys.stderr,flush=True)
    while True:
        remaining = begin+duration-time.monotonic()
        if remaining<=0:
            break
        time.sleep(min(5,remaining))
        last = ticks()
        low = min(low,memory())
        if last[0]>prev[0]:
            peak = max(peak,100*(1-(last[1]-prev[1])/(last[0]-prev[0])))
        prev = last
        samples += 1
    end = aggregate(status())
    elapsed = time.monotonic()-begin
    require(identity==invocation(),'Service restarted. Discarding interval.')
    result = dict(seconds=round(elapsed,2),samples=samples,minimumAvailableMiB=low,
                  meanNonIdlePercent=round(100*(1-(last[1]-initial[1])/(last[0]-initial[0])),2),
                  peakNonIdlePercent=round(peak,2),
                  changes=delta(first.pop('counters'),end.pop('counters'),elapsed),
                  start=first,finish=end)
    print(json.dumps(result,indent=2))


def main(mode):
    require(os.geteuid()==0 and not BASE.is_symlink() and BASE.stat().st_uid==0 and
            BASE.stat().st_mode & 0o777 == 0o700 and (BASE/'ready').is_file(),'Expected installed system.')
    if mode=='status':
        print(json.dumps(aggregate(status()),indent=2))
        return
    if mode=='benchmark':
        benchmark(int(sys.argv[2]))
        return
    with open('/run/ks64lab.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX | fcntl.LOCK_NB)
        if mode=='enable':
            activate()
        elif mode=='disable' and BACKUP.is_file():
            restore()
        else:
            raise ValueError('No active backup or invalid action.')


if __name__=='__main__':
    try:
        main(sys.argv[1])
    except (OSError,ValueError,KeyError,RuntimeError,subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
