from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import probe_host as probe

subprocess.run(['bash','-n','-c',probe.SETUP],check=True)
with tempfile.TemporaryDirectory() as folder, patch.object(subprocess,'run') as execute:
    root = Path(folder).resolve()
    for item in ('dev','proc','tmp','sys/devices/system/cpu'):
        (root/item).mkdir(parents=True)
    def test():
        return probe.run(root,'private-code',['crops'],b'private-input',120,capture=True)
    execute.return_value = subprocess.CompletedProcess([],0,b'{}')
    assert test()==b'{}'
    cmd = execute.call_args.args[0]
    assert cmd[:5]==['unshare','--mount','--net','--propagation','private']
    assert 'exec chroot --userspec=10001:10001' in probe.SETUP
    assert cmd[-3:]==[str(root),'private-code','crops']
    assert execute.call_args.kwargs['input']==b'private-input'
    for result,message in [(-9,'SIGKILL'),(-4,'SIGILL'),(1,'status 1'),(None,'120s')]:
        execute.return_value = subprocess.CompletedProcess(cmd,result)
        execute.side_effect = subprocess.TimeoutExpired(cmd,120) if result is None else None
        try:
            test()
        except RuntimeError as exc:
            assert message in str(exc) and 'private-' not in str(exc)
        else:
            raise AssertionError('probe failure ignored')
    (root/'dev').rmdir()
    (root/'dev').symlink_to(root/'tmp')
    execute.reset_mock()
    try:
        test()
    except RuntimeError as exc:
        assert 'unsafe' in str(exc)
    else:
        raise AssertionError('symlink accepted')
    execute.assert_not_called()
print('Isolated probe command and failure checks passed.')
