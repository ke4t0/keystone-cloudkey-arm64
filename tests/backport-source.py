"""Optional full verification against the pinned CloudKey source checkout (Python 3.12)."""
import ast
import itertools
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import adaptive
import backport
import plate_patch

root = Path(sys.argv[1])
def read(key):
    if key == 'perception':
        return (root/'packages/keystone-perception/src/keystone_perception/__init__.py').read_text()
    return (root/'src/keystone'/(key+'.py')).read_text()

stock = {k:read(k) for k in backport.DATA}
checked = {k:set() for k in stock}
for low, adaptive_on in itertools.product([False,True],repeat=2):
    base = {k:stock[k] for k in plate_patch.HASHES}
    if low:
        base['aiport'] = adaptive.lib['patch'](base['aiport'].encode()).decode()
    if adaptive_on:
        base['worker'] = adaptive.patch(base['worker'].encode()).decode()
    profiles = [base] + [plate_patch.patch(base,e,a,legacy=l)
                         for e,a,l in itertools.product([False,True],repeat=3)]
    for variant in profiles:
        for k,source in {**stock,**variant}.items():
            h = backport.digest(source)
            if h in checked[k]:
                continue
            output = backport.transform(k,source)
            compile(output,k,'exec')
            if k=='aiport':
                assert 'keyframes_only=self.config.aiport.analyze_keyframes_only' in output
                assert ('_low_power_source' in output)==low
            if k=='worker':
                assert ('self.cloudkey = CloudKeyPolicy()' in output)==adaptive_on
            if k=='lpr':
                assert 'score, tid, trackers)' in output
                assert ('self.ks_counts' in source)==('self.ks_counts' in output)
            checked[k].add(h)
assert all(hashes==set(backport.DATA[k]['inputs']) for k,hashes in checked.items())
for enabled in (True,False):
    output = backport.prepare(stock,enabled,['AABBCCDDEEFF'] if enabled else [])
    compile(output['config'],'config','exec')
    assert ('context.face_scan_interval_until_face = 0.75' in output['config'])==enabled
    assert ('cfg.lpr.stationary_apply_to_protect = True' in output['config'])==enabled
    for k,source in output.items():
        if k=='perception':
            continue
        for node in ast.walk(ast.parse(source)):
            if isinstance(node,ast.ImportFrom) and node.level==1 and node.module in output:
                for symbol in node.names:
                    assert symbol.name in output[node.module],(node.module,symbol.name)
print('Verified all 36 stock, Nano, adaptive and LPR combinations against pinned sources.')
