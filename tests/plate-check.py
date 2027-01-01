"""Offline lifecycle checks. No model downloads, installed runtime or root needed."""
import contextlib
import io
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1] / 'src'))
import plates as p
from plate_patch import HASHES, patch as instrument

def refused(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("Unexpected acceptance")

original={k:'original '+k for k in HASHES}
refused(lambda:instrument(original,True,True))
def fixture(src,enhanced,au):
    assert src==original
    return {k: v+' monitor'+(str((enhanced,au)) if k=='lpr' else '') for k,v in src.items()}

def sample(flags):
    return dict(control=dict(connected=True),search=dict(connected=True),
                aiport=dict(connected=True,pairedCameras=[
                    dict(deviceId='private',framesAnalyzed=7,analyzerStalled=False),
                    dict(deviceId='offline',framesAnalyzed=0,analyzerStalled=True)]),
                lpr=dict(ready=True,ocrProvider='CPUExecutionProvider',
                         ocr='cct_s_v2 (model)' if flags[0] else 'cct_xs_v2 (model)',
                         lastError=None,plateDiagnostics=dict(enhanced=flags[0],australian=flags[1])))

before=sample((False,False))
bad=sample((False,False))
bad['aiport']['pairedCameras'][0]['framesAnalyzed']=0
assert p.healthy(before,before,(False,False)) and not p.healthy(before,bad,(False,False))
with TemporaryDirectory() as tmp, patch.object(p.os,'fchown'), patch.object(p,'patch',fixture), \
     patch.object(p.host,'restart') as restart,patch.object(p.host,'status') as status, \
     patch.object(p.subprocess,'run'),patch.object(p.time,'sleep'),contextlib.redirect_stdout(io.StringIO()) as out:
    p.SITE=p.BASE=Path(tmp).resolve()
    p.MODEL=p.SITE/'ocr.onnx'
    p.MODEL.write_bytes(b'bad')
    refused(p.install_model)
    p.BACKUP=p.SITE/'backup'
    for k,v in original.items(): (p.SITE/(k+'.py')).write_text(v)
    status.return_value=before
    p.change('monitor')
    assert p.snapshot()==fixture(original,False,False)
    p.change('monitor')
    assert restart.call_count==1
    with patch.object(p,'install_model'):
        restart.side_effect=[RuntimeError('startup'),None]
        try: p.change('enable')
        except RuntimeError as exc: assert str(exc)=='startup'
        else: raise AssertionError('Missing rollback')
        assert p.snapshot()==fixture(original,False,False)
        restart.side_effect=None
        status.return_value=sample((True,False))
        p.change('enable')
        status.return_value=sample((True,True))
        p.change('au')
    assert p.snapshot()==fixture(original,True,True)
    w=p.SITE/'worker.py'
    w.write_text('edit')
    refused(lambda:p.change('off'))
    assert w.read_text()=='edit'
    w.write_text(original['worker'])
    p.change('off')
    assert p.snapshot()==original and not p.BACKUP.exists()
    assert 'private' not in out.getvalue()
print('LPR lifecycle checks passed.')
