"""Reversible quality settings for the pinned CloudKey runtime."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import adaptive as host
import backport
from adaptive import BASE, ROOT, require

SOURCE = host.WORKER.with_name('app.py')
BACKUP = BASE/'quality-before.py'
PIN = '9714e2c17539e0e06e5dbfb15a01c8e203d23a379818e868d4cfed42f3f584d2'
MODELS = ROOT/'opt/ks64-quality'
WEIGHTS = {
    'silero': (2204103,'f6f4407b41e05e277e7f5cfd9b9ae957b1dfe763c6076a934734c0b448e09b31',
        'https://raw.githubusercontent.com/snakers4/silero-vad/63d4a2a7bfce8cd9bb39ed8fa0afcb5236d73e01/src/silero_vad/data/silero_vad.onnx'),
    'osnet': (907169,'e78604f4ccda49b8f41cd0f8f7303800ce75d2361895ebb0729513c1bf53d277',
        'https://huggingface.co/anriha/osnet_x0_25_msmt17/resolve/1e22b925c70caa5591e9fab3f5540af8484bcad8/osnet_x0_25_msmt17.onnx')
}


def install(name):
    size,digest,url = WEIGHTS[name]
    require(MODELS.resolve()==MODELS,'Unexpected model path.')
    if not MODELS.exists():
        MODELS.mkdir(mode=0o755)
        MODELS.chmod(0o755)
    require(MODELS.stat().st_uid==0 and MODELS.stat().st_mode & 0o022==0,'Unsafe model directory.')
    path = MODELS/(name+'.onnx')
    require(not path.is_symlink(),'Unexpected model symlink.')
    if path.exists():
        require(path.is_file() and path.stat().st_size==size,'Unexpected model file.')
        data = path.read_bytes()
    else:
        data = subprocess.check_output(['curl','-q','-fsSL','--proto','=https','--max-time','150',
                                        '--max-filesize',str(size),url])
    require(len(data)==size and hashlib.sha256(data).hexdigest()==digest,'Model verification failed.')
    if not path.exists():
        host.atomic(path,data,0o644)


def patch(raw,mode):
    require(hashlib.sha256(raw).hexdigest()==PIN,'Unsupported app.py. No changes made.')
    require(mode in ('observe','filter'),'Unknown VAD mode.')
    edit = host.lib['replace_one']
    src = raw.decode()
    helper = Path(__file__).with_name('quality_runtime.py').read_text()
    src = edit(src,'class KeystoneRuntime:',helper+'\n\nclass KeystoneRuntime:')
    src = edit(src,'        self.config = config.resolve_defaults()',f'''        self.cloudkey_quality = CloudKeyQuality({mode!r})
        config.enhance.enabled = True
        config.enhance.backend = "pillow"
        config.enhance.auto_download = False
        config.enhance.preload = False
        self.config = config.resolve_defaults()''')
    src = edit(src,'            self.search = SearchService(','''            self.cloudkey_quality.attach(self)
            self.search = SearchService(''')
    src = edit(src,'            "lpr": self._lpr_status(),','''            "lpr": self._lpr_status(),
            "cloudkeyQuality": self.cloudkey_quality.report(),''')
    return src.encode()


def inspect():
    require(SOURCE.resolve()==SOURCE and not BACKUP.is_symlink(),'Unexpected filesystem layout.')
    current = SOURCE.read_bytes()
    original = BACKUP.read_bytes() if BACKUP.exists() else current
    variants = {mode:patch(original,mode) for mode in ('observe','filter')}
    variants['off'] = original
    require(current in variants.values(),'Unrecognised app.py edit. Backup preserved.')
    return current,variants


def report(s):
    info = s.get('cloudkeyQuality',{'mode':'off'})
    e = s.get('enhance',{})
    print(json.dumps(dict(quality=info, enhancement={k:e.get(k) for k in
        ('enabled','backend','enhanced','failed')},speechReady=s.get('stt',{}).get('ready',False),
        connected=s['control']['connected'],search=s['search']['connected'],
        availableMiB=host.memory(),backupPresent=BACKUP.exists()),indent=2))


def verify(before,mode):
    deadline = time.monotonic()+180
    while time.monotonic()<deadline:
        time.sleep(5)
        try:
            s = host.status()
            if (s.get('cloudkeyQuality',{}).get('mode','off')==mode and
                    (mode=='off' or s.get('enhance',{}).get('backend')=='pillow')
                    and backport.healthy(before,s)):
                return s
        except (KeyError,OSError,ValueError,subprocess.SubprocessError):
            continue
    raise RuntimeError('Quality restart check timed out.')


def change(mode):
    require(not OBSERVER.exists(),'Run reid-off before changing quality mode.')
    current,variants = inspect()
    previous = next(k for k,v in variants.items() if v==current)
    if mode=='off':
        require(BACKUP.exists(),'No quality backup.')
    try:
        before = host.status()
    except (OSError,ValueError,subprocess.SubprocessError):
        if mode!='off':
            raise
        before = {}
    if mode!='off':
        require(before['control']['connected'] and before['search']['connected'],'Reconnect first.')
        require(not (previous=='off' and before.get('enhance',{}).get('enabled')
                     and before['enhance'].get('backend')!='pillow'),'Custom enhancement already enabled.')
        if previous==mode and before.get('cloudkeyQuality',{}).get('mode')==mode:
            return report(before)
        if mode=='filter':
            require(previous=='observe' and before.get('stt',{}).get('ready') and
                    before.get('cloudkeyQuality',{}).get('vadChecked',0)>0,
                    'Run observation mode with speech events first.')
        install('silero')
    desired = variants[mode]
    backport.check_compile({'app':desired.decode()})
    require(SOURCE.read_bytes()==current,'Source changed during checks.')
    if not BACKUP.exists():
        host.atomic(BACKUP,current,0o600)
    print('Restarting Keystone and checking the active services.',flush=True)
    try:
        host.atomic(SOURCE,desired,0o644)
        host.restart()
        after = verify(before,mode)
    except BaseException:
        if mode!='off':
            require(SOURCE.read_bytes() in (current,desired),'Unexpected edit. Backup retained.')
            host.atomic(SOURCE,current,0o644)
            host.restart()
            verify(before,previous)
            if previous=='off':
                BACKUP.unlink()
            print('Previous mode restored.',file=sys.stderr)
        else:
            print('Backup retained. Check service and retry quality-off.',file=sys.stderr)
        raise
    if mode=='off':
        BACKUP.unlink()
    report(after)


OBSERVER = BASE/'reid-before.py'


def observe_patch(original):
    edit = host.lib['replace_one']
    helper = Path(__file__).with_name('reid_runtime.py').read_text()
    src = edit(original.decode(),'class KeystoneRuntime:',helper+'\n\nclass KeystoneRuntime:')
    src = edit(src,'            self.search = SearchService(','''            self.ks_observer = CloudKeyObserver()
            self.ks_observer.attach(self.worker)
            self.search = SearchService(''')
    return edit(src,'            "lpr": self._lpr_status(),','''            "lpr": self._lpr_status(),
            "cloudkeyReid": self.ks_observer.report() if hasattr(self,"ks_observer") else {},''').encode()


def observation_status(s):
    print(json.dumps(dict(observer=s.get('cloudkeyReid',{'mode':'off'}),
        connected=s['control']['connected'],search=s['search']['connected'],
        availableMiB=host.memory(),backupPresent=OBSERVER.exists()),indent=2))


def wait_observer(before,enabled):
    deadline = time.monotonic()+180
    while time.monotonic()<deadline:
        time.sleep(5)
        try:
            s = host.status()
            if ((s.get('cloudkeyReid',{}).get('mode')=='observe')==enabled
                    and backport.healthy(before,s)
                    and (not before or before.get('cloudkeyQuality',{}).get('mode')==s.get('cloudkeyQuality',{}).get('mode'))):
                return s
        except (KeyError,OSError,ValueError,subprocess.SubprocessError):
            continue
    raise RuntimeError('Observer health check timed out.')


def observation(enabled):
    require(not OBSERVER.is_symlink() and SOURCE.resolve()==SOURCE,'Unexpected observer path.')
    current = SOURCE.read_bytes()
    if enabled:
        require(not OBSERVER.exists(),'Observer backup exists. Check reid-status or use reid-off.')
        original,_ = inspect()
        require(original==current,'Source changed.')
        desired = observe_patch(original)
        before = host.status()
        require(before['control']['connected'] and before['search']['connected'],'Reconnect first.')
        require(host.memory()>=320,'Retry when at least 320 MiB is available.')
        install('osnet')
    else:
        require(OBSERVER.is_file(),'No observer backup.')
        desired = OBSERVER.read_bytes()
        require(current in (desired,observe_patch(desired)),'Source changed. Backup retained.')
        try:
            before = host.status()
        except (OSError,ValueError,subprocess.SubprocessError):
            before = {}
    backport.check_compile({'app':desired.decode()})
    require(SOURCE.read_bytes()==current,'Source changed during checks.')
    if enabled:
        host.atomic(OBSERVER,current,0o600)
    print('Restarting Keystone and checking active cameras and services.',flush=True)
    try:
        host.atomic(SOURCE,desired,0o644)
        host.restart()
        after = wait_observer(before,enabled)
    except BaseException:
        if enabled:
            require(SOURCE.read_bytes() in (current,desired),'Unexpected edit. Backup retained.')
            host.atomic(SOURCE,current,0o644)
            host.restart()
            wait_observer(before,False)
            OBSERVER.unlink()
            print('Restored previous runtime.',file=sys.stderr)
        raise
    if not enabled:
        OBSERVER.unlink()
    observation_status(after)


def reid(paths):
    require(len(paths) in (0,3),'Provide no files or three cropped images: reference, same, different.')
    require(host.memory()>=320,'Retry when at least 320 MiB is available.')
    payload = bytearray()
    for name in paths:
        p = Path(name)
        require(not p.is_symlink() and p.is_file() and 0<p.stat().st_size<=4194304,'Invalid crop file.')
        data = p.read_bytes()
        payload.extend(len(data).to_bytes(4,'big'))
        payload.extend(data)
    install('osnet')
    code = Path(__file__).with_name('reid_probe.py').read_text()
    import probe_host
    args = ['/opt/ks64-quality/osnet.onnx'] + (['crops'] if paths else [])
    probe_host.run(ROOT, code, args, bytes(payload), 120)


if __name__=='__main__':
    try:
        require(os.geteuid()==0 and BASE.resolve()==BASE and BASE.stat().st_uid==0 and
                BASE.stat().st_mode & 0o777==0o700 and (BASE/'ready').is_file(),'Expected installed system.')
        with open('/run/ks64lab.lock','a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX | fcntl.LOCK_NB)
            action=sys.argv[1]
            if action=='reid-status':
                observation_status(host.status())
            elif action in ('reid-observe','reid-off'):
                observation(action=='reid-observe')
            elif action=='reid':
                reid(sys.argv[2:])
            elif action=='status':
                if not OBSERVER.exists():
                    inspect()
                report(host.status())
            else:
                change(action)
    except subprocess.SubprocessError as exc:
        sys.exit('Command failed or timed out: '+exc.cmd[0])
    except (OSError,ValueError,KeyError,RuntimeError) as exc:
        sys.exit(str(exc))
