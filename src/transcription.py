"""Install the pinned, local Whisper Tiny INT8 profile alongside AI Key."""
import fcntl
import hashlib
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import time

shared = runpy.run_path(str(Path(__file__).with_name('low-power.py')))
BASE, ROOT, CONFIG, UNIT, require, atomic, status = (
    shared[k] for k in ('BASE','ROOT','CONFIG','UNIT','require','atomic','status'))
BACKUP = BASE / 'stt-before.yaml'
MODEL = ROOT / 'opt/ks64-whisper-tiny-int8'
URL = 'https://huggingface.co/onnx-community/whisper-tiny/resolve/ff4177021cc41f7db950912b73ea4fdf7d01d8e7/'
FILES = {
    'tokenizer.json': '27fc476bfe7f17299480be2273fc0608e4d5a99aba2ab5dec5374b4482d1a566',
    'generation_config.json': 'f5c67e5a4f7102f8cb4d058bc95da276bbc19eeec997267c3bb0f25ef68facd1',
    'onnx/encoder_model_int8.onnx': '03ff3c99ce804f79a42afd6212c9492eb75e55625926de66f8fc192e9567d336',
    'onnx/decoder_model_merged_int8.onnx': '25e807a962b6349356d0ea5d0dfe530b7e5bf0e2a484aeca0359d03143faddd3',
}
PROFILE = b"""stt:
  enabled: true
  backend: onnx
  model: whisper-tiny
  model_dir: /opt/ks64-whisper-tiny-int8
  auto_download: false
  quantization: int8
  language: en
  threads: 2
  timeout_seconds: 90
  max_audio_seconds: 30
  cuda_encoder: false
  after_captions: true
"""

def configure(data):
    old = b'\nstt:\n  enabled: false\nenhance:\n'
    require(data.count(b'\nstt:') == 1 and data.count(old) == 1 and not data.startswith(b'stt:'),
            'Expected the stock disabled STT section. Configuration unchanged.')
    return data.replace(old, b'\n' + PROFILE + b'enhance:\n')

def verify(folder):
    for name, digest in FILES.items():
        path = folder / name
        require(path.is_file() and not path.is_symlink() and
                hashlib.sha256(path.read_bytes()).hexdigest() == digest,
                'Missing or invalid Whisper file: '+name)

def install_model():
    require(not MODEL.is_symlink(), 'Unexpected model symlink.')
    if MODEL.exists():
        verify(MODEL)
        return
    with tempfile.TemporaryDirectory(dir=MODEL.parent) as tmp:
        folder = Path(tmp) / 'model'
        (folder / 'onnx').mkdir(parents=True)
        for name in FILES:
            print('Downloading',name,flush=True)
            subprocess.run(['curl','-fsSL','--proto','=https','--retry','3','--max-time','300',
                            '-o',str(folder / name),URL + name],check=True)
            (folder / name).chmod(0o644)
        verify(folder)
        for d in (folder, folder / 'onnx'):
            d.chmod(0o755)
        folder.rename(MODEL)

def report(s):
    speech = s['stt']
    print('AI Key:',s['control']['connected'],'Search:',s['search']['connected'],
          'AI Port:',s.get('aiport',{}).get('connected'))
    for keys in ('enabled protectEnabled ready backend model quantization',
                 'encoderProvider decoderProvider', 'queued active completed failed empty segments',
                 'transcriptions lastElapsedMs avgElapsedMs'):
        print(' '.join(f'{k}={speech[k]}' for k in keys.split() if k in speech))
    if speech.get('lastError'):
        print('Whisper reported an error. Inspect journalctl -u ks64-app locally.')
    if speech.get('protectEnabled') is False:
        print('Protect reports transcription disabled. Check its AI settings.')

def healthy(s, expected, port):
    t = s['stt']
    if not (s['control']['connected'] and s['search']['connected'] and t.get('enabled')
            and t.get('ready') and t.get('model') == 'whisper-tiny' and t.get('quantization') == 'int8'
            and t.get('encoderProvider') == t.get('decoderProvider') == 'CPUExecutionProvider'):
        return False
    if not port:
        return True
    a = s['aiport']
    return a.get('connected') and expected.issubset({
        c['deviceId'] for c in a.get('pairedCameras',[])
        if c.get('framesAnalyzed',0) >= 2 and not c.get('analyzerStalled')})

def restart():
    subprocess.run(['systemctl','restart',UNIT],check=True)

def restore():
    old = BACKUP.read_bytes()
    require(CONFIG.read_bytes() in (old,configure(old)), 'Configuration changed. Refusing to overwrite edits.')
    atomic(CONFIG,old,0o640,10001)
    restart()
    BACKUP.unlink()
    print('Previous configuration restored. Allow 30 seconds for startup. Verified model files retained.')

def enable():
    require(not BACKUP.exists(), 'STT already staged. Use stt-status or stt-off.')
    old = CONFIG.read_bytes()
    new = configure(old)
    install_model()
    before = status()
    require(not before['stt']['enabled'] and before['control']['connected'] and before['search']['connected'],
            'Expected a connected AI Key with transcription disabled.')
    port = before.get('aiport',{})
    expected = {c['deviceId'] for c in port.get('pairedCameras',[]) if c.get('framesAnalyzed',0)>0}
    require(CONFIG.read_bytes()==old, 'Config changed while downloading.')
    atomic(BACKUP,old,0o600)
    try:
        atomic(CONFIG,new,0o640,10001)
        print('Restarting Keystone. Waiting up to three minutes for Whisper and existing streams.',flush=True)
        restart()
        deadline = time.monotonic()+180
        while time.monotonic()<deadline:
            time.sleep(4)
            try:
                current = status()
            except (subprocess.CalledProcessError,ValueError):
                continue
            if healthy(current,expected,port.get('connected')):
                report(current)
                return
        raise RuntimeError('Readiness timeout. Check journalctl -u ks64-app.')
    except BaseException:
        print('Activation failed. Restoring the previous configuration.',file=sys.stderr)
        restore()
        raise

def main(mode):
    require(os.geteuid()==0 and not BASE.is_symlink() and BASE.stat().st_uid==0 and
            BASE.stat().st_mode & 0o777 == 0o700 and (BASE/'ready').is_file(),
            'Expected installed ARM64 system under /data.')
    if mode=='status':
        report(status())
        return
    with open('/run/ks64lab.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX | fcntl.LOCK_NB)
        if mode=='enable':
            enable()
        elif mode=='disable' and BACKUP.is_file():
            restore()
        else:
            raise ValueError('No STT backup or invalid command.')

if __name__=='__main__':
    try:
        main(sys.argv[1])
    except (ValueError,RuntimeError,OSError,KeyError,subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
