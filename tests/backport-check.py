"""Offline tests for the opt-in backport. No root, network or real services."""
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import backport as b

assert len(b.DATA)==12
for spec in b.DATA.values():
    for source,(result,offsets) in spec['inputs'].items():
        assert len(source)==len(result)==64 and len(offsets)==len(spec['edits'])
        assert all(n>=0 for n in (x[0] if isinstance(x,list) else x for x in offsets))
assert 'ORT_DISABLE_TELEMETRY' in str(b.DATA['perception'])
assert 'raw_path_qs' in str(b.DATA['onvif_substream'])
assert 'allowed_media_types' in str(b.DATA['aiport_flv'])

def rejects(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError('Expected refusal')

status={'control':{'connected':True},'search':{'connected':True},'aiport':{'connected':True},
        'worker':{'adaptive':True},'embeddings':{'cloudkeyMemory':True},
        'lpr':{'ready':True,'plateDiagnostics':{'enhanced':True,'australian':True}}}
assert b.healthy(status,status)
for key in status:
    assert not b.healthy(status,{**status,key:{'connected':False}})

with tempfile.TemporaryDirectory() as temp:
    root=Path(temp).resolve()
    b.SITE=root/'keystone'
    b.BACKUP=root/'backup'
    b.SITE.mkdir()
    (root/'keystone_perception').mkdir()
    cfg='def load(use_env):\n    if not use_env:\n        return cfg.resolve_defaults()\n'
    original={'config':cfg,'perception':'x = 1\n','aiport':'y = 1\n'}
    b.DATA={}
    for k,s in original.items():
        b.path(k).write_text(s)
        b.DATA[k]={'edits':[[0,'# new\n']],'inputs':{b.digest(s):[b.digest('# new\n'+s),[0]]}}
    rejects(lambda:b.prepare(original,False,["bad input"]))
    rejects(lambda:b.transform('aiport','custom'))
    target=b.prepare(original,True,['AABBCCDDEEFF'])
    for k,s in target.items():
        compile(s,k,'exec')
    assert '0.75' in target['config'] and 'stationary_apply_to_protect' in target['config']
    b.choose=lambda s:(True,['AABBCCDDEEFF'])
    b.host.status=lambda:status
    b.host.atomic=lambda p,d,m:p.write_bytes(d)
    b.check_compile=lambda files:None
    with patch.object(b.host,'restart') as restart,patch.object(b,'verify') as verify:
        b.apply('status')
        assert not restart.called and not b.BACKUP.exists()
        b.apply('on')
        assert b.snapshot()==target
        rejects(lambda:b.apply('on'))
        b.path('aiport').write_text('custom')
        rejects(lambda:b.apply('off'))
        assert b.path('aiport').read_text()=='custom'
        b.path('aiport').write_text(original['aiport'])
        b.apply('off')
        assert b.snapshot()==original and not b.BACKUP.exists()
        verify.side_effect=[RuntimeError('timeout'),None]
        try:
            b.apply('on')
        except RuntimeError as exc:
            assert str(exc)=='timeout'
        else:
            raise AssertionError('Missing activation failure')
        assert b.snapshot()==original and not b.BACKUP.exists() and restart.call_count==4
print('Backport preflight, drift rejection, partial restore and rollback passed.')
