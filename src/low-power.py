#!/usr/bin/env python3
"""Opt-in ONVIF substream analysis for the pinned Keystone CloudKey 0.1.15 port."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

BASE = Path('/data/keystone-arm64')
ROOT = BASE / 'root'
SOURCE = ROOT / 'usr/local/lib/python3.12/site-packages/keystone/aiport.py'
CONFIG = ROOT / 'data/config.yaml'
BACKUP = BASE / 'low-power-backup'
NANO = ROOT / 'opt/ks64-aiport/yolox_nano.onnx'
URL = 'https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_nano.onnx'
MODEL_HASH = 'c789161ed43c8269fcd4e67c67eeeb4e80c622da2eb296a20bc6007bd18a0b7d'
SOURCE_HASH = '9872e67cc22ae72b8f7f00537a2148f8e49bd7a6976c9de5642f724924ce82a9'
UNIT = 'ks64-app.service'

def require(ok, message):
    if not ok:
        raise ValueError(message)

def replace_one(text, old, new):
    require(text.count(old) == 1, 'Unexpected source or configuration. No patch applied.')
    return text.replace(old, new)

def configure(text):
    section = text.split('\naiport:\n', 1)[-1].split('\nvision:', 1)[0]
    for setting in ('enabled: true', 'detector_model_dir: /opt/ks64-aiport',
                    'analyze_keyframes_only: true', 'analyze_max_width: 640',
                    'detect_fps: 1.0', 'snapshot_max_width: 0'):
        require('  '+setting in section.splitlines(), 'Expected the stock AI Port profile: '+setting)
    return replace_one(text, '  detector_variant: yolox_tiny\n', '  detector_variant: yolox_nano\n')

def patch(raw):
    require(hashlib.sha256(raw).hexdigest() == SOURCE_HASH, 'Unknown aiport.py revision. Refusing to overwrite.')
    text = raw.decode()
    text = replace_one(text, '    substream_url: str = ""', '''    # Optional direct decode if the camera advertises AVC but returns HEVC.
    analysis_only: tuple[str, int, int] | None = field(default=None, repr=False)
    analysis_input: str = "starting"
    substream_url: str = ""''')
    text = replace_one(text, '        cam.substream_url = ""', '''        cam.analysis_only = None
        cam.substream_url = ""''')
    text = replace_one(text, '                    cam.substream_url = sub.url', '''                    cam.analysis_only = None
                    cam.substream_url = sub.url''')
    text = replace_one(text, '''                        self._clear_substream_state(cam)
                        return False''', '''                        self._clear_substream_state(cam)
                        if probe_relay.avc_incompatible and sub.url != stream_url:
                            cam.analysis_only = (sub.url, sub.width, sub.height)
                        return False''')
    text = replace_one(text, '                    "framesAnalyzed": cam.frames_analyzed,',
                       '                    "analysisInput": cam.analysis_input,\n                    "framesAnalyzed": cam.frames_analyzed,')
    mark = '    async def _analyze_camera_loop(self, cam: PairedCameraState) -> None:'
    text = replace_one(text, mark, '''    async def _low_power_source(self, cam):
        # Keep Protect video1 and all recording clocks untouched. Avoid a second
        # RTSP session when a compatible substream relay is available.
        async with self._cameras_lock:
            if self._stopping or cam.stopping_pipelines or self._cameras.get(cam.device_id) is not cam:
                return None
            if cam.substream_ready and cam.substream_url and cam.substream_url != cam.stream_url:
                relay = await self._ensure_substream_relay(cam)
                if relay is not None and not relay.unavailable and not relay.avc_incompatible:
                    return relay, cam.substream_url, cam.substream_width, cam.substream_height
            if cam.analysis_only:
                return (None, *cam.analysis_only)
        return None

''' + mark)
    start, loop = text.split(mark)
    loop = replace_one(loop, '''            relay = self._local_flv_relay(cam)
            local = relay.subscribe_local()''', '''            analysis_url, aw, ah = cam.stream_url, cam.width, cam.height
            relay = self._local_flv_relay(cam)
            selected = "standard"
            if not cam.ui_stream and not cam.motion_uses_relay_clock and not use_camera_clock and replay is None:
                choice = await self._low_power_source(cam)
                if choice is None:
                    if cam.analysis_input != "waiting":
                        LOG.warning("Low-power: waiting for ONVIF substream for %s; object analysis paused", cam.device_id)
                        cam.analysis_input = "waiting"
                    await asyncio.sleep(2)
                    continue
                relay, analysis_url, aw, ah = choice
                selected = ("substream-relay" if relay else "substream-rtsp") + f" {aw}x{ah}"
            if cam.analysis_input != selected:
                cam.analysis_input = selected
                LOG.info("Low-power analysis input for %s: %s", cam.device_id, selected)
            local = relay.subscribe_local()''')
    loop = replace_one(loop, 'stream_url="pipe:0" if replay else cam.stream_url,',
                       'stream_url="pipe:0" if replay else analysis_url,')
    loop = replace_one(loop, 'stream_width=cam.width,', 'stream_width=aw,')
    loop = replace_one(loop, 'stream_height=cam.height,', 'stream_height=ah,')
    loop = loop.replace('redact_stream_urls(failure, stream_url=cam.stream_url)',
                        'redact_stream_urls(failure, stream_url=analysis_url)')
    return (start + mark + loop).encode()

def status():
    data = subprocess.check_output(['ip','netns','exec','ks64lab','curl','-fsS','--max-time','5',
                                    'http://127.0.0.1:8088/api/status'])
    return json.loads(data)

def report(s):
    a = s['aiport']
    print('AI Key connected:', s['control']['connected'], 'Search:', s['search']['connected'])
    print('AI Port enabled:', a['enabled'], 'connected:', a.get('connected'), 'adopted:', a.get('adopted'))
    print('Profile:', 'Nano low power' if 'detector_variant: yolox_nano' in CONFIG.read_text() else 'standard')
    print('Host render devices:', [p.name for p in Path('/dev/dri').glob('renderD*')] or 'none')
    for i, cam in enumerate(a.get('pairedCameras', []), 1):
        print('Camera', i, {k:cam.get(k) for k in ('analysisInput','framesAnalyzed','detectorFrames',
              'framesDropped','analyzerStalled','avcIncompatible','eventsEmitted')})
        if cam.get('avcIncompatible'):
            print('Main relay incompatible. Select H.264 on camera for Protect recording.')

def atomic(path, data, mode, group=0):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fchown(f.fileno(), 0, group)
            os.fchmod(f.fileno(), mode)
            os.fsync(f.fileno())
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)

def progressing(cameras, expected):
    return expected.issubset({
        cam['deviceId'] for cam in cameras
        if cam.get('framesAnalyzed', 0) >= 2 and not cam.get('analyzerStalled')
        and (cam.get('analysisInput','').startswith('substream-') or cam.get('analysisInput')=='standard')
    })

def restart(expected):
    subprocess.run(['systemctl','restart',UNIT],check=True)
    for _ in range(36):
        time.sleep(5)
        if subprocess.run(['systemctl','is-active','--quiet',UNIT]).returncode:
            break
        try:
            s = status()
        except (subprocess.CalledProcessError,ValueError):
            continue
        a = s['aiport']
        if (s['control']['connected'] and s['search']['connected'] and a.get('connected')
                and a.get('detectorProvider') not in (None,'unloaded','unknown')
                and progressing(a.get('pairedCameras', []), expected)):
            report(s)
            return
    raise RuntimeError('Connection or camera frame checks timed out. Check journalctl -u ks64-app.')

def restore():
    for name, path in [('source',SOURCE),('config',CONFIG)]:
        require(path.read_bytes() in [(BACKUP / (name+suffix)).read_bytes() for suffix in ('','.new')],
                'Files changed since install. Refusing to overwrite edits.')
    atomic(SOURCE,(BACKUP/'source').read_bytes(),0o644)
    atomic(CONFIG,(BACKUP/'config').read_bytes(),0o640,10001)
    subprocess.run(['systemctl','restart',UNIT],check=True)
    BACKUP.rename(BASE / ('low-power-old-' + str(time.time_ns())))
    print('Original AI Port files restored. Allow 30 seconds for startup.')

def enable():
    require(not BACKUP.exists(), 'Already staged. Check low-power-status or use low-power-off.')
    a = status()['aiport']
    require(a.get('connected') and a.get('adopted'), 'Enable and adopt AI Port first.')
    src, cfg = SOURCE.read_bytes(), CONFIG.read_bytes()
    new = patch(src)
    newcfg = configure(cfg.decode()).encode()
    with tempfile.TemporaryDirectory(dir=BASE) as d:
        work = Path(d)
        subprocess.run(['chroot',str(ROOT),'/usr/local/bin/python3','-S','-c',
                        'import sys; compile(sys.stdin.buffer.read(), "aiport.py", "exec")'],input=new,check=True)
        print('Fetching YOLOX Nano...',flush=True)
        subprocess.run(['curl','-fsSL','--retry','3','--max-time','240','--proto','=https',
                        '-o',str(work/'nano'), URL],check=True)
        data = (work/'nano').read_bytes()
        require(hashlib.sha256(data).hexdigest()==MODEL_HASH, 'Detector checksum mismatch.')
        atomic(NANO,data,0o644)
        require(SOURCE.read_bytes()==src and CONFIG.read_bytes()==cfg, 'Files changed while staging.')
        saved=work/'backup'
        saved.mkdir(mode=0o700)
        for name, content in [('source',src),('source.new',new),('config',cfg),('config.new',newcfg)]:
            (saved/name).write_bytes(content)
        saved.rename(BACKUP)
    try:
        atomic(SOURCE,new,0o644)
        atomic(CONFIG,newcfg,0o640,10001)
        print('Waiting for reconnection and camera frames. Allow about three minutes.', flush=True)
        restart({cam['deviceId'] for cam in a.get('pairedCameras', [])})
    except BaseException:
        print('Activation failed. Restoring AI Port.',file=sys.stderr)
        restore()
        raise
    print('Check low-power-status twice, 30 seconds apart, to verify frame progress.')

def main(mode):
    require(os.geteuid()==0 and not BASE.is_symlink() and BASE.stat().st_uid==0 and
            BASE.stat().st_mode & 0o777 == 0o700 and (BASE/'ready').is_file(), 'Expected installed ARM64 system under /data.')
    if mode=='status':
        report(status())
        return
    with open('/run/ks64lab.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX | fcntl.LOCK_NB)
        require(not (BASE/"stt-before.yaml").exists(), "Use stt-off before changing low-power mode.")
        if mode=='enable':
            enable()
        elif mode=='disable' and BACKUP.is_dir():
            restore()
        else:
            raise ValueError('No active low-power backup or invalid command.')

if __name__=='__main__':
    try:
        main(sys.argv[1] if len(sys.argv)==2 else 'status')
    except (ValueError,RuntimeError,OSError,subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
