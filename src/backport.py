"""Optional, hash-locked CloudKey backport of selected seeARMS/Keystone changes.
See upstream/NOTICE, upstream/LICENSE and GUIDE.md. No model or database edits.
"""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

import adaptive as host
from adaptive import BASE, ROOT, require

DATA = json.loads(Path(__file__).with_name('backport.json').read_bytes())
SITE = host.WORKER.parent
BACKUP = BASE / 'backport-original.json'


def path(key):
    if key == 'perception':
        return SITE.parent / 'keystone_perception/__init__.py'
    return SITE / (key + '.py')


def snapshot():
    result = {}
    for key in DATA:
        f = path(key)
        require(f.resolve() == f and f.is_file(), 'Unexpected source path for ' + key)
        result[key] = f.read_bytes().decode()
    return result


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def transform(key, source):
    spec = DATA[key]
    variant = spec['inputs'].get(digest(source))
    require(variant, 'Unsupported ' + key + ' source. No change. Check installed add-ons.')
    expected, offsets = variant
    lines = source.splitlines(keepends=True)
    require(len(spec['edits']) == len(offsets), 'Incomplete patch.')
    for pos, (count, replacement) in reversed(list(zip(offsets, spec['edits']))):
        if isinstance(pos, list):  # OCR counters enumerate reads in the enhanced profile
            pos, replacement = pos
        lines[pos:pos+count] = [replacement]
    output = ''.join(lines)
    require(digest(output) == expected, 'Output checksum mismatch for ' + key)
    return output + '\n# Modified for CloudKey ARM64 with selected seeARMS/Keystone backports.\n'


def prepare(original, stationary, cameras):
    require(set(original) == set(DATA) and type(stationary) is bool and isinstance(cameras,list)
            and all(re.fullmatch('[A-Fa-f0-9]{12}', c) for c in cameras), 'Invalid backup or camera selection.')
    target = {k:transform(k,source) for k,source in original.items()}
    # Keep local settings out of config.yaml so earlier add-on backups remain valid.
    anchor = '    if not use_env:\n        return cfg.resolve_defaults()'
    options = ''
    if stationary:
        options += '    cfg.lpr.stationary_apply_to_protect = True\n'
    if cameras:
        options += f'''    for device in {cameras!r}:
        context = lookup_camera_config(cfg.cameras, device)
        if context is None:
            context = cfg.cameras[device] = CameraContextConfig()
        context.face_scan_interval_until_face = 0.75
'''
    target['config'] = host.lib['replace_one'](target['config'],anchor,options+anchor)
    return target


def choose(before):
    cameras = []
    with open('/dev/tty','r') as tty:
        def ask(question):
            print(question,end=' ',file=sys.stderr,flush=True)
            answer = tty.readline()
            require(answer, 'Cancelled.')
            return answer.strip().lower()
        stationary = ask('Filter parked vehicle names using same-event evidence? [y/N]') in ('y','yes')
        for num,c in enumerate(before.get('aiport',{}).get('pairedCameras',[]),1):
            device = c.get('deviceId','')
            if not re.fullmatch('[A-Fa-f0-9]{12}',device) or c.get('analyzerStalled'):
                continue
            if ask(f'Faster face scans on camera {num} (ending {device[-4:]})? Extra CPU use. [y/N]') in ('y','yes'):
                cameras.append(device)
    return stationary,cameras


def healthy(before,current):
    if not host.connections_ready(before,current):
        return False
    for section,key in [('lpr','ready'), ('faces','ready'), ('worker','adaptive'),
                        ('embeddings','cloudkeyMemory'), ('aiport','adopted')]:
        if before.get(section,{}).get(key) and not current.get(section,{}).get(key):
            return False
    for key in ('visionModel','modelProfile'):
        old = before.get('embeddings',{}).get(key)
        if old and current.get('embeddings',{}).get(key) != old:
            return False
    diag = before.get('lpr',{}).get('plateDiagnostics') or {}
    new = current.get('lpr',{}).get('plateDiagnostics') or {}
    return all(diag.get(k)==new.get(k) for k in ('enhanced','australian'))


def check_compile(files):
    subprocess.run(['chroot',str(ROOT),'/usr/local/bin/python3','-I','-B','-S','-c',
                    'import json,sys\nfor k,v in json.load(sys.stdin).items(): compile(v,k,"exec")'],
                   input=json.dumps(files).encode(),check=True,timeout=60)


def write_files(old,new):
    for k in DATA:
        if old[k] != new[k]:
            require(path(k).read_bytes()==old[k].encode(), 'Concurrent edit to '+k)
            host.atomic(path(k),new[k].encode(),0o644)


def verify(before):
    deadline = time.monotonic()+180
    while time.monotonic()<deadline:
        time.sleep(5)
        try:
            if healthy(before,host.status()):
                return
        except (KeyError,ValueError,OSError,subprocess.SubprocessError):
            continue
    raise RuntimeError('Keystone did not pass the post-restart health checks.')


def apply(mode):
    require(not BACKUP.is_symlink(),'Unexpected backup path.')
    current = snapshot()
    saved = BACKUP.exists()
    if saved:
        obj = json.loads(BACKUP.read_bytes())
        original,stationary,cameras = obj['source'],obj['stationary'],obj['cameras']
    else:
        original,stationary,cameras = current,False,[]
    target = prepare(original,stationary,cameras)
    require(all(current[k] in (original[k],target[k]) for k in DATA),'Unrecognised edit. Refusing overwrite.')
    if mode=='status':
        state = 'installed' if current==target else 'restore needed' if saved else 'compatible'
        print('Backport files:',state,'| modules checked:',len(DATA))
        if saved:
            print('Stationary filter requested:',stationary,'| faster face scans requested:',len(cameras))
        return
    require((mode=='off' and saved) or (mode=='on' and not saved),
            'Use backport-status to check the current installation.')
    try:
        before = host.status()
    except (OSError,ValueError,subprocess.SubprocessError):
        if not saved:
            raise
        before = {}
    if not saved:
        require(before['control']['connected'] and before['search']['connected'], 'Reconnect Keystone first.')
        stationary,cameras = choose(before)
        target = prepare(original,stationary,cameras)
    desired = original if saved else target
    check_compile(desired)
    require(snapshot()==current,'Source changed during checks.')
    if not saved:
        host.atomic(BACKUP,json.dumps(dict(source=original,stationary=stationary,cameras=cameras)).encode(),0o600)
    print('Restarting Keystone and checking connections and active cameras.',flush=True)
    try:
        write_files(current,desired)
        host.restart()
        verify(before)
    except BaseException:
        if not saved:
            print('Activation failed. Restoring original files.',file=sys.stderr)
            partial = snapshot()
            require(all(partial[k] in (original[k],target[k]) for k in DATA),'Concurrent edits. Backup retained.')
            write_files(partial,original)
            host.restart()
            verify(before)
            BACKUP.unlink()
            print('Original service restored.',file=sys.stderr)
        else:
            print('Backup retained. Retry backport-off after checking Keystone.',file=sys.stderr)
        raise
    if saved:
        BACKUP.unlink()
    print('Restored original sources.' if saved else 'Backport installed. Health checks passed.')


if __name__=='__main__':
    try:
        require(os.geteuid()==0 and BASE.resolve()==BASE and BASE.stat().st_uid==0 and
                BASE.stat().st_mode & 0o777==0o700 and (BASE/'ready').is_file(),'Expected installed system.')
        with open('/run/ks64lab.lock','a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX | fcntl.LOCK_NB)
            apply(sys.argv[1])
    except (OSError,ValueError,KeyError,RuntimeError,subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
