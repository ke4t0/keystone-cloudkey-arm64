"""Run with patched module prefix and directory of verified LPR models on ARM64."""
import importlib.util
import sys
from io import BytesIO
from collections import Counter
from PIL import Image
import onnxruntime as ort
ort.disable_telemetry_events()
import keystone
from keystone.config import LprConfig
for name in ('lpr','worker','aiport'):
    spec=importlib.util.spec_from_file_location('keystone.'+name,sys.argv[1]+name+'.py')
    m=importlib.util.module_from_spec(spec)
    sys.modules[spec.name]=m
    spec.loader.exec_module(m)
    setattr(keystone,name,m)
l=keystone.lpr
for frames,score,px,formats in [(1,.45,24,['us']),(3,.30,16,[])]:
    config=LprConfig(enabled=True,auto_download=False,ocr_model='cct_xs_v2',threads=2,
        max_frames=frames,min_det_score=score,min_plate_px=px,plate_formats=formats,model_dir=sys.argv[2])
    engine=l.LicensePlateRecognizer(config)
    engine._load_sync()
    assert engine.ready
    d=engine.status()['plateDiagnostics']
    assert d['limits']['max_frames']==frames and d['limits']['min_plate_px']==px
    assert engine.ocr_spec.key==('cct_s_v2' if d['enhanced'] else 'cct_xs_v2')
    if d['australian']:
        fmt=engine.plate_formats[0]
        assert all(fmt.matches(t) for t in ('123ABC','123AB4','123A4B','ABC123','AB123'))
        for raw,alt,expected in [('O23ABC','0','023ABC'),('I23ABC','1','123ABC'),('B23ABC','8','823ABC'),('S23ABC','5','523ABC')]:
            slots=[Counter({v:1}) for v in raw]
            assert l._disambiguate(raw,slots,None,[fmt],'Australia')[0]==raw
            slots[0][alt]=.9
            assert l._disambiguate(raw,slots,None,[fmt],'Australia')[0]==expected
        text='CUSTOM'
        assert l._disambiguate(text,[Counter({c:1}) for c in text],None,[fmt],'')[0]==text
    im=Image.new('RGB',(640,360),'white')
    data=BytesIO()
    im.save(data,format='JPEG')
    engine.detect_plates_in_frame_sync(data.getvalue())
    engine._detect_plates_raw=lambda _: [((5,60,50,65),.9),((10,100,130,130),.9)]
    engine.analyze_frames_sync([(1,data.getvalue(),[])])
    counts=engine.status()['plateDiagnostics']['sources']
    assert counts['aiKey']['small']==1 and counts['aiKey']['ocrInputs']==1
    assert counts['aiKey']['frameErrors']==0 and counts['aiPort']['frames']==1
    assert sum(counts['aiKey'][k] for k in ('invalidLength','invalidText','lowConfidence','accepted'))==1
    print('ARM plate checks passed',engine.ocr_spec.key,frames,flush=True)
