"""Local MobileCLIP memory controls and isolated, synthetic model comparison."""
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time

import adaptive as host
from adaptive import BASE, ROOT, require

SOURCE = host.WORKER.with_name('embedder.py')
BACKUP = BASE / 'embedder-before-memory.py'
PIN = '2befd42511f78efde29c5fbcc001d85287c7e5c5475c2b1d9b1b5de57e207362'
FP = '13d20ebfa8a8f63890eb2727fe4dc63009ff970f43e0f7d9d2ed999659f70c8a'
INT = '8ec2d4cd7caef777ab863f2b3ad34624a5416dcc9d4571eedeec70d491eb3c5d'
URL = ('https://huggingface.co/felixhrdyn/mobileclip2-s0-onnx/resolve/'
       '99ca0cde6c76c0c56fcfeace07eb3a340ba17fc0/vision_model_quantized.onnx')


def patch(raw):
    require(hashlib.sha256(raw).hexdigest() == PIN, 'Unrecognised embedder. No changes made.')
    replace = host.lib['replace_one']
    anchor = '        self._files = (tok_rel, text_rel, vision_rel)'
    text = replace(raw.decode(), anchor, '''        if self.clip_model == MOBILECLIP_MODEL:
            self.allow_spinning = False
            self.lazy_text_model = True
            self.text_idle_unload_seconds = min(self.text_idle_unload_seconds or 120, 120)
            self.index_batch = 8
''' + anchor)
    anchor = '            "visionModel": self._vision_model_name,'
    text = replace(text, anchor, anchor + '\n            "cloudkeyMemory": self.clip_model == MOBILECLIP_MODEL,')
    text = replace(text, 'if len(batch) > 1 and (image_input.shape[0] == 1',
                   'if len(batch) > 1 and (self.clip_model == MOBILECLIP_MODEL or image_input.shape[0] == 1')
    return text.encode()


def change(enable):
    require(SOURCE.resolve() == SOURCE and not BACKUP.is_symlink(), 'Unexpected source or backup path.')
    old = SOURCE.read_bytes()
    original = BACKUP.read_bytes() if BACKUP.exists() else old
    modified = patch(original)
    require(old in (modified, original), 'Embedder has changed. Refusing overwrite.')
    target = modified if enable else original
    try:
        before = host.status()
    except (OSError, ValueError, subprocess.SubprocessError):
        if enable:
            raise
        before = {}
    if enable:
        require(before['embeddings'].get('modelProfile') == 'mobileclip2-s0',
                'Expected active MobileCLIP2-S0.')
    if old == target and before and bool(before['embeddings'].get('cloudkeyMemory')) == enable:
        print('Already in requested mode.')
        return
    subprocess.run(['chroot',str(ROOT),'/usr/local/bin/python3','-I','-S','-c',
                    'import sys; compile(sys.stdin.buffer.read(),"embedder.py","exec")'],
                   input=target,check=True)
    require(SOURCE.read_bytes() == old, 'Source changed during checks.')
    if not BACKUP.exists():
        host.atomic(BACKUP,original,0o600)
    try:
        host.atomic(SOURCE,target,0o644)
        host.restart()
        deadline = time.monotonic()+180
        while time.monotonic() < deadline:
            time.sleep(5)
            try:
                current = host.status()
                e = current['embeddings']
                if (host.connections_ready(before,current) and e.get('visionModel') == 'vision_model.onnx'
                        and bool(e.get('cloudkeyMemory')) == enable
                        and (not enable or (e['lazyTextModel'] and 0 < e['textModelIdleUnloadSeconds'] <= 120))
                        and (not before.get('lpr',{}).get('ready') or current['lpr']['ready'])):
                    break
            except (OSError, KeyError, ValueError, subprocess.SubprocessError):
                continue
        else:
            raise RuntimeError('Health check timed out.')
    except BaseException:
        print('Health check interrupted or failed. Restoring previous source and restarting.',file=sys.stderr)
        host.atomic(SOURCE,old,0o644)
        host.restart()
        raise
    if not enable:
        BACKUP.unlink()
    report(current)


def report(s):
    e = s['embeddings']
    result = {key:e.get(key) for key in ('modelProfile','provider','visionModel','textModel',
              'textModelLoaded','textModelLoads','textModelUnloads','textModelIdleUnloadSeconds')}
    result.update(memoryMode=bool(e.get('cloudkeyMemory')), availableMiB=host.memory(),
                  control=s['control']['connected'], search=s['search']['connected'])
    print(json.dumps(result,indent=2))


def probe(data,digest):
    require(hashlib.sha256(data).hexdigest() == digest, 'Unexpected model checksum.')
    require(host.memory() >= 320, 'Less than 320 MiB available. Retry when idle.')
    code = Path(__file__).with_name('vision_probe.py').read_text()
    result = subprocess.run(['unshare','--net','chroot','--userspec=10001:10001',str(ROOT),
        '/usr/bin/env','-i','OPENBLAS_NUM_THREADS=1','OMP_NUM_THREADS=2','MALLOC_ARENA_MAX=2',
        '/usr/local/bin/python3','-I','-B','-c',code,'-','4'],
        input=data,stdout=subprocess.PIPE,timeout=180,check=True)
    return json.loads(result.stdout)


def compare(a,b):
    scores = []
    for model in (a,b):
        require(len(model['vectors']) == 4 and 0 < model['medianMs'] < math.inf, 'Invalid probe.')
        for v in model['vectors']:
            require(len(v)==512 and abs(sum(x*x for x in v)-1)<0.001, 'Invalid embedding.')
    for u,v in zip(a['vectors'],b['vectors']):
        scores.append(round(sum(x*y for x,y in zip(u,v)),5))
    return dict(fp32MedianMs=a['medianMs'],int8MedianMs=b['medianMs'],
                cosineSimilarity=scores, liveModelUnchanged=True)


def benchmark():
    model = ROOT / 'data/state/models/mobileclip2-s0/vision_model.onnx'
    require(model.resolve()==model and model.stat().st_size==45555784, 'Unexpected FP32 file.')
    print('Testing FP32, then INT8 on synthetic inputs. Live search stays on FP32.',flush=True)
    a = probe(model.read_bytes(),FP)
    data = subprocess.check_output(['curl','-q','-fsSL','--proto','=https','--max-time','180',
                                    '--max-filesize','11866678',URL])
    b = probe(data,INT)
    print(json.dumps(compare(a,b),indent=2))


def main(action):
    require(os.geteuid()==0 and BASE.resolve()==BASE and BASE.stat().st_uid==0 and
            BASE.stat().st_mode & 0o777 == 0o700 and (BASE/'ready').is_file(),'Expected installed system.')
    if action=='vision-status':
        return report(host.status())
    with open('/run/ks64lab.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX | fcntl.LOCK_NB)
        if action=='vision-test':
            return benchmark()
        require(action in ('memory-on','memory-off'),'Invalid action.')
        change(action=='memory-on')


if __name__=='__main__':
    try:
        main(sys.argv[1])
    except subprocess.SubprocessError as exc:
        sys.exit('Subprocess failed or timed out ('+exc.cmd[0]+'). Check service or runtime support.')
    except (OSError, KeyError, ValueError, RuntimeError) as exc:
        sys.exit(str(exc))
