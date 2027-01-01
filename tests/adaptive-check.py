import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1] / 'src'))
import adaptive as a
from scheduler import CloudKeyPolicy

p = CloudKeyPolicy()
for i in range(3):
    p.observe(20,700,False)
    assert p.limit == (2 if i==2 else 1)
p.observe(20,700,True)
assert p.mode=='paced'
p.observe(30,250,False)
assert p.limit==0
p.observe(20,800,None)
assert p.limit==1

w = dict.fromkeys(a.COUNTERS,0)
w.update(liveQueued=0,retroactiveQueued=0,sttQueued=0,adaptive=p.report())
s = dict(worker=w,control=dict(connected=True),search=dict(connected=True),
         aiport=dict(pairedCameras=[dict(deviceId='private',analyzerStalled=True)]))
assert a.healthy(s,s)
out = io.StringIO()
with patch.object(a,'invocation',return_value='id'), patch.object(a,'status',side_effect=[
        s,dict(s,worker=dict(w,captionCount=2,captionTotalMs=500,completed=2))]), \
     patch.object(a.time,'monotonic',side_effect=[0,0,5,10,10]), patch.object(a.time,'sleep'), \
     patch.object(a,'ticks',side_effect=[(0,0),(10,4),(20,10)]),contextlib.redirect_stdout(out):
    a.benchmark(10)
r = json.loads(out.getvalue())
assert 'private' not in out.getvalue() and r['meanNonIdlePercent']==50
assert r['changes']['meanCaptionMs']==250 and r['changes']['completedPerMinute']==12
with tempfile.TemporaryDirectory() as tmp:
    a.BACKUP=Path(tmp)/'backup'
    a.WORKER=Path(tmp)/'worker'
    a.WORKER.write_bytes(b'original')
    with patch.object(a.os,'fchown'),patch.object(a,'status',return_value=s),patch.object(a,'patch',return_value=b'new'), \
         patch.object(a.subprocess,'run'),patch.object(a,'restart',side_effect=[RuntimeError('test'),None]):
        try:
            a.activate()
        except RuntimeError as e:
            assert str(e)=='test'
        else:
            raise AssertionError()
        assert a.WORKER.read_bytes()==b'original' and not a.BACKUP.exists()
print('Adaptive checks passed.')

from plate_patch import EVENTS, STAGES
diag=dict(enhanced=True,australian=False,events=dict.fromkeys(EVENTS,0),
          sources={k:dict.fromkeys(STAGES,0) for k in ('aiKey','aiPort')})
sample=dict(s,lpr=dict(plateDiagnostics=diag,aiKeyUploads=0,lastError='private'))
first=a.aggregate(sample)
diag['sources']['aiKey']['small']=3
diag['sources']['aiPort']['accepted']=1
diag['events']['uploadSucceeded']=1
last=a.aggregate(sample)
changes=a.delta(first['counters'],last['counters'],10)
assert changes['lpr.aiKey.small']==3 and changes['lpr.aiPort.accepted']==1
assert changes['lpr.events.uploadSucceeded']==1 and 'private' not in json.dumps(last)
print('LPR interval checks passed.')

from types import SimpleNamespace
import dashboard
p=CloudKeyPolicy()
def holds(priority,age,remaining):
    with patch.object(a.time,'monotonic',return_value=100):
        return p.defer_second(SimpleNamespace(priority=priority,deadline=100+remaining,admitted_at=100-age))
p.observe(25,800,False)
assert not holds(2,0,100)
for conditions in [(25,800,True),(95,800,False),(40,380,False)]:
    p.observe(*conditions)
    assert holds(2,2,100) and not holds(2,4,100)
    assert not holds(0,0,100) and not holds(3,0,20)
p.observe(55,200,False)
assert holds(2,8,100) and not holds(2,10,100)
out=io.StringIO()
with contextlib.redirect_stdout(out):
    dashboard.show(sample)
assert 'private' not in out.getvalue() and 'Confidence' in out.getvalue()
print('Dashboard and live scheduling checks passed.')
