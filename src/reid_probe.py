"""Standalone OSNet comparison. No database, network, camera or live model access."""
from io import BytesIO
import json
import sys
import time
print('[probe] NumPy', file=sys.stderr, flush=True)
import numpy as np
print('[probe] ONNX Runtime', file=sys.stderr, flush=True)
import onnxruntime as ort

ort.disable_telemetry_events()
opts = ort.SessionOptions()
opts.intra_op_num_threads = 2
opts.inter_op_num_threads = 1
opts.enable_cpu_mem_arena = False
opts.enable_mem_pattern = False
opts.add_session_config_entry('session.intra_op.allow_spinning','0')
print('[probe] loading model', file=sys.stderr, flush=True)
session = ort.InferenceSession(sys.argv[1],opts,providers=['CPUExecutionProvider'])
if session.get_inputs()[0].shape != [16,3,256,128]:
    raise ValueError('Unexpected OSNet shape')
batch = np.zeros((16,3,256,128),dtype=np.float32)
real = len(sys.argv)>2
if real:
    from PIL import Image, ImageOps
    for i in range(3):
        size = int.from_bytes(sys.stdin.buffer.read(4),'big')
        if not 0<size<=4194304:
            raise ValueError('Invalid crop')
        with Image.open(BytesIO(sys.stdin.buffer.read(size)),formats=['JPEG','PNG']) as im:
            if im.width*im.height>4096000:
                raise ValueError('Crop too large')
            rgb = ImageOps.exif_transpose(im).convert('RGB').resize((128,256),Image.Resampling.BILINEAR)
            pixels = np.asarray(rgb,dtype=np.float32)/255
            batch[i] = ((pixels-[.485,.456,.406])/[.229,.224,.225]).transpose(2,0,1)
else:
    batch[:3] = np.random.default_rng(42).standard_normal((3,3,256,128))
batch[3] = batch[0]
print('[probe] inference', file=sys.stderr, flush=True)
start = time.monotonic()
out = session.run(None,{'input':batch})[0]
elapsed = int((time.monotonic()-start)*1000)
if out.shape!=(16,512) or not np.isfinite(out).all() or not np.allclose(out[0],out[3],atol=1e-5):
    raise ValueError('Invalid output or repeatability failure')
norm = np.linalg.norm(out[:3],axis=1,keepdims=True)
if (norm<1e-7).any():
    raise ValueError('Empty embedding')
a,b,c = out[:3]/norm
report = dict(input='local crops' if real else 'synthetic',batchMs=elapsed,
              batchSize=16,dimensions=512,repeatable=True,liveIndexChanged=False)
if real:
    report.update(samePairCosine=round(float(a@b),4),differentPairCosine=round(float(a@c),4))
print(json.dumps(report,indent=2))
