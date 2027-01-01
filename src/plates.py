"""Private aggregate diagnostics and reversible CloudKey LPR options."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import adaptive as host
from plate_patch import HASHES, patch

BASE, ROOT, atomic, require = host.BASE, host.ROOT, host.atomic, host.require
SITE = host.WORKER.parent
BACKUP = BASE / 'lpr-original.json'
MODEL = ROOT / 'data/state/models/lpr/cct_s_v2_global.onnx'
URL = 'https://github.com/ankandrew/fast-plate-ocr/releases/download/arg-plates/cct_s_v2_global.onnx'
DIGEST = '384bbbd2cea3ef54761d3df70822ef3a349ee1a112aeafddbe0e3ba06bc6e47b'


def install_model():
    require(MODEL.parent.resolve()==MODEL.parent and MODEL.parent.is_dir() and
            not MODEL.is_symlink(), 'Unexpected LPR model path.')
    if MODEL.exists():
        require(MODEL.is_file() and MODEL.stat().st_size==5262230 and
                hashlib.sha256(MODEL.read_bytes()).hexdigest()==DIGEST,'Existing OCR model differs.')
        return
    with tempfile.TemporaryDirectory(dir=BASE) as tmp:
        dest = Path(tmp)/'model'
        subprocess.run(['curl','--proto','=https','-fsSL','--retry','3','--max-time','240',
                        '--max-filesize','5262230','-o',str(dest),URL],check=True)
        data = dest.read_bytes()
        require(hashlib.sha256(data).hexdigest()==DIGEST,'OCR checksum mismatch.')
        atomic(MODEL,data,0o644)


def snapshot():
    require(SITE.resolve()==SITE and all(not (SITE/(k+'.py')).is_symlink() for k in HASHES),
            'Unexpected source path.')
    return {k:(SITE/(k+'.py')).read_bytes().decode() for k in HASHES}


def apply_files(target, current):
    require(snapshot()==current,'Files changed during preflight.')
    for k in HASHES:
        if current[k]!=target[k]:
            atomic(SITE/(k+'.py'),target[k].encode(),0o644)


def report(s):
    lpr = s['lpr']
    port = s.get('aiport',{})
    output = {k:lpr.get(k) for k in ('ready','framesScanned','platesDetected','platesRecognized',
                'aiKeyEvents','aiKeyPlates','aiKeyUploads','lastInferMs','plateDiagnostics')}
    output['ocrModel'] = str(lpr.get('ocr','')).split(' ')[0]
    output['aiPortRecorded'] = port.get('totalPlates',0)
    output['hasError'] = bool(lpr.get('lastError'))
    print(json.dumps(output,indent=2))
    if not lpr.get('plateDiagnostics'):
        print('Detailed counters inactive. Use lpr-monitor for a baseline.',file=sys.stderr)


def healthy(before, current, flags):
    lpr = current.get('lpr',{})
    diag = lpr.get('plateDiagnostics') or {}
    return (lpr.get('ready') and not lpr.get('lastError') and
            lpr.get('ocrProvider')=='CPUExecutionProvider' and
            (diag.get('enhanced'),diag.get('australian'))==flags and
            (not flags[0] or lpr.get('ocr','').startswith('cct_s_v2 ')) and
            (not before.get('worker',{}).get('adaptive') or current.get('worker',{}).get('adaptive')) and
            host.connections_ready(before,current))


def variants(original):
    return {(enhanced,au):patch(original,enhanced,au)
            for enhanced in (False,True) for au in (False,True)}


def change(mode):
    require(not BACKUP.is_symlink(),'Unexpected backup path.')
    existing = BACKUP.exists()
    current = snapshot()
    original = json.loads(BACKUP.read_bytes()) if existing else current
    require(set(original)==set(HASHES),'Invalid backup.')
    choices = variants(original)
    if existing and current['lpr'] not in [v['lpr'] for v in choices.values()] and current['lpr']!=original['lpr']:
        for key in choices:
            previous=patch(original,*key,legacy=True)
            if current['lpr']==previous['lpr']:
                choices[key]=previous
                break
    if mode=='off':
        require(existing,'No LPR backup found.')
        for k in HASHES:
            require(current[k] in [v[k] for v in [original,*choices.values()]],
                    'Unexpected edits in '+k+'.py. Refusing to overwrite.')
        apply_files(original,current)
        host.restart()
        BACKUP.unlink()
        print('Original sources restored. Allow time for reconnection. OCR model retained.')
        return
    flags = next((key for key,value in choices.items() if value==current),None)
    require(not existing or flags is not None,'Unexpected or partial changes. Check lpr-off first.')
    enhanced,au = flags or (False,False)
    if mode=='enable':
        enhanced=True
    elif mode=='au':
        au=True
    elif mode=='monitor':
        require(not existing or flags==(False,False),'Restore with lpr-off before a fresh baseline.')
    else:
        raise ValueError('Unknown mode.')
    target = patch(original,enhanced,au)
    before = host.status()
    require(before['control']['connected'] and before['search']['connected'] and before['lpr']['ready'],
            'Connect AI Key, search and LPR first.')
    if current==target:
        require(healthy(before,before,(enhanced,au)), 'Files staged but service not ready. Check status.')
        print('Already enabled. No restart.')
        return
    if enhanced:
        install_model()
    for k,data in target.items():
        subprocess.run(['chroot',str(ROOT),'/usr/local/bin/python3','-S','-c',
                        'import sys;compile(sys.stdin.buffer.read(),"module","exec")'],
                        input=data.encode(),check=True)
    require(snapshot()==current,'Sources changed during checks.')
    if not existing:
        atomic(BACKUP,json.dumps(original).encode(),0o600)
    try:
        apply_files(target,current)
        print('Restarting Keystone and checking active cameras, LPR and connections.',flush=True)
        host.restart()
        deadline=time.monotonic()+180
        while time.monotonic()<deadline:
            time.sleep(5)
            try:
                after=host.status()
                if healthy(before,after,(enhanced,au)):
                    report(after)
                    return
            except (ValueError,KeyError,subprocess.CalledProcessError):
                continue
        raise RuntimeError('LPR startup checks timed out.')
    except BaseException:
        partial=snapshot()
        require(all(partial[k] in (current[k],target[k]) for k in HASHES),
                'Unexpected source edits. Automatic restore refused.')
        apply_files(current,partial)
        host.restart()
        if not existing:
            BACKUP.unlink()
        print('Reverted the attempted change. Check lpr-status after startup.',file=sys.stderr)
        raise


def main(mode):
    require(os.geteuid()==0 and not BASE.is_symlink() and BASE.stat().st_uid==0 and
            BASE.stat().st_mode & 0o777==0o700 and (BASE/'ready').is_file(),'Expected installed system.')
    if mode=='status':
        report(host.status())
        return
    with open('/run/ks64lab.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX | fcntl.LOCK_NB)
        change(mode)


if __name__=='__main__':
    try:
        main(sys.argv[1])
    except (ValueError,KeyError,OSError,RuntimeError,subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
