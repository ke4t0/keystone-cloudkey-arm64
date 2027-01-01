"""Read-only local console. Display aggregate counters without identifiers."""
import time
from pathlib import Path
import adaptive as host


def cap():
    root=Path('/sys/devices/system/cpu/cpu0/cpufreq')
    try:
        limit,maximum=(int((root/k).read_text()) for k in ('scaling_max_freq','cpuinfo_max_freq'))
        return f'{limit/1000:.0f} MHz' + (' (limited)' if limit<maximum else '')
    except (ValueError,OSError):
        return 'unknown'


def show(data):
    worker=data['worker']
    port=data.get('aiport') or {}
    policy=worker.get('adaptive') or {}
    diag=(data.get('lpr') or {}).get('plateDiagnostics') or {}
    print('KEYSTONE   '+time.strftime('%H:%M:%S'))
    for label,k in [('AI Key','control'),('Search','search'),('AI Port','aiport')]:
        print(f'{label:<9}', 'connected' if (data.get(k) or {}).get('connected') else 'offline or disabled')
    print('Available memory',host.memory(),'MiB    CPU0 ceiling',cap())
    print('Scheduler',policy.get('mode','stock'),'   Second job hold checks',policy.get('liveHolds','-'))
    print('Queue            Waiting   Active')
    for k in ('live','stt','retroactive'):
        print(f"{k:<16} {worker.get(k+'Queued',0):>7} {worker.get(k+'Active',0):>8}")
    for label,key in [('Jobs','completed'),('Failures','failed'),('STT empty','sttEmpty'),
                      ('STT completed','sttCompleted'),('Backfill images','retroactiveImagesIndexed')]:
        print(f'{label:<19}',worker.get(key,0))
    print('Camera          Analysed    Dropped    Events   Status')
    for i,c in enumerate(port.get('pairedCameras',[]),1):
        n=c.get('framesAnalyzed',0)
        flag='no frames' if not n else 'stalled' if c.get('analyzerStalled') else 'started'
        print(f"{i:<12}{n:>12}{c.get('framesDropped',0):>11}{c.get('eventsEmitted',0):>10}   {flag}")
    for source,counts in diag.get('sources',{}).items():
        print(f"{source} OCR accepted {counts['accepted']}/{counts['ocrInputs']}   Low confidence {counts['lowConfidence']}")
        if 'score55to60' in counts:
            print('  Confidence   <50   50-55   55-60   60-65   >=65')
            print(' '*12+''.join(f'{counts[key]:7}' for key in
                   ('below50','score50to55','score55to60','score60to65','score65plus')))
    print('AI Key upload callbacks', (data.get('lpr') or {}).get('aiKeyUploads',0))
    print('Counts since service start. Press Ctrl+C to exit.',flush=True)


if __name__=='__main__':
    try:
        while True:
            data=host.status()
            print('\033[2J\033[H',end='')
            show(data)
            time.sleep(5)
    except KeyboardInterrupt:
        pass
