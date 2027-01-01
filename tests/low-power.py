from pathlib import Path
import runpy
m=runpy.run_path('src/low-power.py')
conf=Path('keystone-aiport.sh').read_text().split('block="""')[1].split('"""')[0]
cfg='device: {}\n'+conf+'vision: {}\n'
assert m['configure'](cfg)==cfg.replace('yolox_tiny','yolox_nano')
for func,arg in [('patch',b'unknown'),('configure',cfg.replace('640','1920'))]:
    try:
        m[func](arg)
    except ValueError:
        continue
    raise AssertionError(func)
c=dict(deviceId='camera',framesAnalyzed=2,analysisInput='substream-relay 848x480')
for updates,expected in [({},True),({'framesAnalyzed':1},False),({'analysisInput':'waiting'},False),
                         ({'analysisInput':'substream-rtsp 848x480'},True),({'analyzerStalled':True},False)]:
    assert m['progressing']([{**c,**updates}],{'camera'})==expected
assert not m['progressing']([c],{'camera','other'})
print('Low-power guard and camera tests passed.')
