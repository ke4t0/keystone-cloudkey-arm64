"""Offline observer, privacy and rollback tests."""
import asyncio
import hashlib
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace as NS
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import quality as q
from reid_runtime import CloudKeyObserver

class Vector:
    def copy(self):
        return self
    def __matmul__(self,other):
        return .83

o = CloudKeyObserver()
o.best = lambda choices:b'crop'
o.available = lambda:True
o.infer = lambda crops:[Vector() for c in crops]
boxes = [(1,5,(1,1,250,500),'person'),(2,5,(1,1,250,500),'person')]
frames = {1:b'image',2:b'image'}
o.offer('private-camera','event',[(1,3,(),'face')],frames,[])
assert o.pending.empty()
o.offer('private-camera','event',boxes,frames,[])
_,camera,event,tracks = o.pending.get()
assert len(tracks)==1 and len(tracks[5])==2
o.process((0,camera,event,tracks))
o.process((1,camera,event,tracks))
o.process((2,camera,'another',tracks))
assert o.report()['duplicates']==1 and o.report()['pairs']==0
o.process((3,'different',event,tracks))
o.process((310,'third',event,tracks))
s = o.report()
assert s['pairs']==2 and s['from75']==s['crossCameraQueries']==1
assert 'private-camera' not in str(s) and 'event' not in str(s)
o.available = lambda:False
o.process((312,'third','another',tracks))
assert o.report()['lowMemory']==1
compile(o.child,'child','exec')

async def original(*args,**kwargs):
    return frames
worker = NS(_queue=o.pending,live_active=1,_scan_faces=original)
stub = NS(collect_person_boxes=lambda *args:boxes)
with patch.dict(sys.modules,{'stub.worker':stub}),patch.dict(CloudKeyObserver.attach.__globals__,{'__package__':'stub'}),patch('threading.Thread.start'):
    o.attach(worker)
    async def invoke():
        return await worker._scan_faces(dict(camera='cam',event='evt'),frames,
                            clip_start=0,clip_end=3,priority_ts=[1])
    assert asyncio.run(invoke()) is frames and o.pending.qsize()==1
    assert asyncio.run(invoke()) is frames and o.report()['busy']==1

raw = b'''class KeystoneRuntime:
    def init(self,config):
        self.config = config.resolve_defaults()
        if True:
            self.search = SearchService(
            )
        return {
            "lpr": self._lpr_status(),
        }
'''
q.PIN = hashlib.sha256(raw).hexdigest()
with tempfile.TemporaryDirectory() as folder:
    q.SOURCE = Path(folder)/'app.py'
    q.BACKUP = Path(folder)/'quality'
    q.OBSERVER = Path(folder)/'observer'
    q.host.atomic = lambda p,d,m:p.write_bytes(d)
    q.backport.check_compile = lambda files:compile(files['app'],'app','exec')
    q.host.memory = lambda:512
    q.host.status = lambda:dict(control={'connected':True},search={'connected':True})
    q.host.restart = lambda:None
    q.install = lambda name:None
    q.observation_status = lambda s:None
    for mode in ('off','observe','filter'):
        original = raw
        if mode!='off':
            original = q.patch(raw,mode)
            q.BACKUP.write_bytes(raw)
        q.SOURCE.write_bytes(original)
        with patch.object(q,'wait_observer') as verify:
            q.observation(True)
            assert q.OBSERVER.read_bytes()==original
            assert q.SOURCE.read_bytes()==q.observe_patch(original)
            q.observation(False)
            assert q.SOURCE.read_bytes()==original and not q.OBSERVER.exists()
            verify.side_effect = [RuntimeError('timeout'),None]
            try:
                q.observation(True)
            except RuntimeError as exc:
                assert str(exc)=='timeout'
            else:
                raise AssertionError('missing rollback')
            assert q.SOURCE.read_bytes()==original and not q.OBSERVER.exists()
print('Observer, camera separation, expiry, deduplication and rollback checks passed.')
