"""Run a CPU probe with private mounts independent of the service."""
import signal
import subprocess
import sys

SETUP = r'''
set -eu
ulimit -c 0
cd "$1"
shift
echo '[probe] private mounts' >&2
mount -t proc -o ro,nodev,nosuid,noexec proc proc
mount -t tmpfs -o nosuid,noexec,mode=755,size=2m tmpfs dev
mkdir dev/shm
mount -t tmpfs -o nodev,nosuid,noexec,size=32m,mode=1777 tmpfs dev/shm
for n in null zero full random urandom; do
    touch "dev/$n"
    mount --bind "/dev/$n" "dev/$n"
done
ln -s /proc/self/fd dev/fd
streams=(stdin stdout stderr)
for n in 0 1 2; do ln -s "/proc/self/fd/$n" "dev/${streams[$n]}"; done
mount --bind /sys/devices/system/cpu sys/devices/system/cpu
mount -o remount,bind,ro sys/devices/system/cpu
mount -t tmpfs -o nosuid,nodev,noexec,mode=1777,size=64m tmpfs tmp
echo '[probe] starting embedded Python' >&2
exec chroot --userspec=10001:10001 --groups=10001 . /usr/bin/env -i \
    PATH=/usr/local/bin:/usr/bin:/bin LANG=C.UTF-8 HOME=/tmp TMPDIR=/tmp \
    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 MALLOC_ARENA_MAX=2 \
    /usr/local/bin/python3 -I -B -u -X faulthandler -c "$@"
'''


def run(root, code, args, payload, timeout, capture=False):
    for name in ('proc', 'dev', 'sys/devices/system/cpu', 'tmp'):
        path = root / name
        if path.resolve() != path or not path.is_dir():
            raise RuntimeError('Missing or unsafe probe mount point: ' + name)
    print('[probe] creating private mount and network namespaces', file=sys.stderr, flush=True)
    command = ['unshare', '--mount', '--net', '--propagation', 'private', '--',
               '/bin/bash', '-c', SETUP, 'probe', str(root), code, *args]
    try:
        result = subprocess.run(command, input=payload, timeout=timeout,
                                stdout=subprocess.PIPE if capture else None)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f'Probe timed out after {timeout}s. Check last stage above.') from None
    rc = result.returncode
    if rc < 0:
        hint = {-9: ' Check memory and kernel OOM logs.', -4: ' Check CPU instruction support.'}
        raise RuntimeError('Probe stopped by ' + signal.Signals(-rc).name + hint.get(rc, ''))
    if rc:
        raise RuntimeError(f'Probe exited with status {rc}. Check last stage above.')
    return result.stdout
