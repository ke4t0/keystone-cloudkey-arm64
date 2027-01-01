"""Exercise successful activation and failed restart recovery without a CloudKey."""
import hashlib
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1] / 'src'))
import transcription as stt

old = Path(sys.argv[1]).read_bytes()
new = stt.configure(old)
assert b'detector_variant: yolox_tiny' in new
for invalid in (new, old+old, old.replace(b'stt:',b'other:')):
    try:
        stt.configure(invalid)
    except ValueError:
        continue
    raise AssertionError('Accepted non-stock STT')
cpu = 'CPUExecutionProvider'
speech = dict(enabled=True,ready=True,encoderProvider=cpu,decoderProvider=cpu,
              model='whisper-tiny',quantization='int8')
before = dict(control=dict(connected=True),search=dict(connected=True),stt=dict(enabled=False),
              aiport=dict(connected=True,pairedCameras=[dict(deviceId='demo',framesAnalyzed=3)]))
ready = dict(before,stt=speech)
assert stt.healthy(ready,{'demo'},True)
assert not stt.healthy(ready,{'missing'},True)
assert not stt.healthy(dict(ready,stt=dict(speech,ready=False)),{'demo'},True)
with tempfile.TemporaryDirectory() as tmp:
    stt.CONFIG = Path(tmp)/'config'
    stt.BACKUP = Path(tmp)/'backup'
    stt.MODEL = Path(tmp)/'model'
    stt.MODEL.mkdir()
    stt.FILES = {'fake':hashlib.sha256(b'test').hexdigest()}
    (stt.MODEL/'fake').write_bytes(b'bad')
    try:
        stt.install_model()
    except ValueError:
        pass
    else:
        raise AssertionError('Accepted corrupt model')
    (stt.MODEL/'fake').write_bytes(b'test')
    stt.CONFIG.write_bytes(old)
    with patch('os.fchown'), patch.object(stt.time,'sleep'), patch.object(stt,'restart') as restart:
        with patch.object(stt,'status',side_effect=[before,ready]):
            stt.enable()
        assert stt.CONFIG.read_bytes()==new and stt.BACKUP.read_bytes()==old
        stt.CONFIG.write_bytes(new+b'# edited')
        try:
            stt.restore()
        except ValueError:
            pass
        else:
            raise AssertionError('Overwrote manual edits')
        stt.CONFIG.write_bytes(new)
        stt.restore()
        assert stt.CONFIG.read_bytes()==old and not stt.BACKUP.exists()
        with patch.object(stt,'status',return_value=before), patch.object(stt.time,'monotonic',side_effect=[0,181]):
            try:
                stt.enable()
            except RuntimeError:
                pass
            else:
                raise AssertionError('Timeout ignored')
        assert restart.call_count==4 and stt.CONFIG.read_bytes()==old and not stt.BACKUP.exists()
print('Whisper configuration, checksum, recovery and rollback tests passed.')
