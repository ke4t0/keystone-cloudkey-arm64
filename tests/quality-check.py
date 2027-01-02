"""Offline, dependency-free runtime tests."""
import hashlib
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
import tempfile
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import quality as q
from quality_runtime import CloudKeyQuality

def refused(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError('Unexpected success')

a=CloudKeyQuality('observe')
a.speech=lambda data:False
data=bytes(16000)
decode=lambda data:['word']
assert a.transcribe(decode,data)==['word']
assert a.report()['vadNegativeWithSegments']==1
a.mode='filter'
assert a.transcribe(decode,data)==[] and a.report()['vadSkipped']==1
assert a.transcribe(decode,b'')==['word']
a.speech=lambda data:1/0
assert a.transcribe(decode,data)==['word'] and a.report()['vadErrors']==1

a.frame_score=lambda img,boxes:img
regions=lambda boxes,t:[(0,0,1,1)]
assert a.rank({1:10,2:11},[1],[(1,0)],regions)==[1]
assert a.rank({1:10,2:30},[1],[(1,0)],regions)[0]==2
assert a.rank({1:10,2:30},[1],[(1,1),(2,2)],regions)==[1]

def read(text,score):
    return NS(candidates=[(text,score)] if text else [])
a.variants=lambda crop:[crop,crop]
weak=read('ABC123',.55)
strong=read('ABC123',.8)
empty=read('',0)
other=read('XYZ123',.99)
fmt=NS(key='au',matches=lambda value:value=='XYZ123')
assert a.retry(lambda c:[strong,strong],[0],[weak],.65)==[strong]
assert a.retry(lambda c:[strong,other],[0],[weak],.65)==[weak]
assert a.retry(lambda c:[other,other],[0],[empty],.65)==[empty]
assert a.retry(lambda c:[other,other],[0],[empty],.65,[fmt])==[other]
assert a.retry(lambda c:[other,other],[0],[strong],.65,[fmt])==[strong]
assert a.retry(lambda c:[strong,strong],[0]*3,[weak]*3,.65)==[strong,strong,weak]

raw=b'''class KeystoneRuntime:
    def init(self,config):
        self.config = config.resolve_defaults()
        if True:
            self.search = SearchService(
            )
        return {
            "lpr": self._lpr_status(),
        }
'''
refused(lambda:q.patch(raw,'observe'))
with tempfile.TemporaryDirectory() as tmp:
    q.SOURCE=Path(tmp)/'app.py'
    q.SOURCE.write_bytes(raw)
    q.PIN=hashlib.sha256(raw).hexdigest()
    q.BACKUP=Path(tmp)/'backup'
    q.host.atomic=lambda p,d,m:p.write_bytes(d)
    q.backport.check_compile=lambda files:compile(files['app'],'app','exec')
    q.install=lambda name:None
    q.report=lambda s:None
    q.host.status=lambda:dict(control={'connected':True},search={'connected':True},
                              stt={'ready':True},cloudkeyQuality={'vadChecked':1})
    with patch.object(q.host,'restart') as restart, patch.object(q,'verify') as verify:
        refused(lambda:q.change('filter'))
        q.change('observe')
        assert q.BACKUP.read_bytes()==raw
        q.change('filter')
        q.SOURCE.write_bytes(b'custom')
        refused(lambda:q.change('off'))
        assert q.SOURCE.read_bytes()==b'custom'
        q.SOURCE.write_bytes(q.patch(raw,'filter'))
        q.change('off')
        assert not q.BACKUP.exists() and q.SOURCE.read_bytes()==raw
        verify.side_effect=[RuntimeError('timeout'),None]
        try:
            q.change('observe')
        except RuntimeError as error:
            assert str(error)=='timeout'
        else:
            raise AssertionError('Expected rollback')
        assert q.SOURCE.read_bytes()==raw and restart.call_count==5 and not q.BACKUP.exists()
print('Quality selection, OCR constraints, speech gating, file drift and rollback passed.')
