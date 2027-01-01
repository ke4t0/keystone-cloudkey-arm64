"""No hardware, model files or network required."""
import hashlib
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1] / 'src'))
import vision as v

def refused(call):
    try:
        call()
    except ValueError:
        return
    raise AssertionError('Expected rejection')

raw = b'''def init(self):
        self._files = (tok_rel, text_rel, vision_rel)
        return {
            "visionModel": self._vision_model_name,
        }
        if len(batch) > 1 and (image_input.shape[0] == 1 or MIGRAPHX_EP in providers):
            pass
'''
refused(lambda:v.patch(raw))
refused(lambda:v.probe(b'bad',v.INT))
a = dict(vectors=[[1]+[0]*511]*4,medianMs=5)
assert v.compare(a,a)['cosineSimilarity']==[1]*4
refused(lambda:v.compare(a,dict(a,vectors=[])))
refused(lambda:v.compare(a,dict(a,vectors=[[float('nan')]*512]*4)))
with tempfile.TemporaryDirectory() as tmp:
    v.SOURCE = Path(tmp)/'embedder.py'
    v.BACKUP = Path(tmp)/'backup'
    v.SOURCE.write_bytes(raw)
    v.PIN = hashlib.sha256(raw).hexdigest()
    modified = v.patch(raw)
    compile(modified,'embedder.py','exec')
    assert b'self.allow_spinning = False' in modified
    def state():
        enabled = v.SOURCE.read_bytes()==modified
        return dict(embeddings=dict(modelProfile='mobileclip2-s0',visionModel='vision_model.onnx',
                    lazyTextModel=True,textModelIdleUnloadSeconds=120 if enabled else 0,
                    cloudkeyMemory=enabled),control=dict(connected=True),search=dict(connected=True))
    v.host.status = state
    v.host.atomic = lambda p,d,m:p.write_bytes(d)
    v.report = lambda s:None
    with patch.object(v.subprocess,'run'), patch.object(v.time,'sleep'), patch.object(v.host,'restart') as restart:
        v.change(True)
        assert v.SOURCE.read_bytes()==modified and v.BACKUP.read_bytes()==raw
        v.change(True)
        assert restart.call_count==1
        v.SOURCE.write_bytes(b'edited')
        refused(lambda:v.change(False))
        v.SOURCE.write_bytes(modified)
        v.change(False)
        assert v.SOURCE.read_bytes()==raw and not v.BACKUP.exists()
        with patch.object(v.time,'monotonic',side_effect=[0,181]):
            try:
                v.change(True)
            except RuntimeError:
                pass
            else:
                raise AssertionError('Missing timeout')
        assert v.SOURCE.read_bytes()==raw and restart.call_count==4
print('Vision probe validation, memory activation and rollback passed.')
