"""Standalone synthetic CPU probe. Runs inside the installed ARM64 filesystem."""
import json
import statistics
import sys
import time
print('[probe] NumPy', file=sys.stderr, flush=True)
import numpy as np
print('[probe] ONNX Runtime', file=sys.stderr, flush=True)
import onnxruntime as ort

ort.disable_telemetry_events()
options=ort.SessionOptions()
options.intra_op_num_threads=int(sys.argv[2])
options.inter_op_num_threads=1
options.add_session_config_entry('session.intra_op.allow_spinning','0')
print('[probe] loading model', file=sys.stderr, flush=True)
sess=ort.InferenceSession(sys.stdin.buffer.read() if sys.argv[1]=='-' else sys.argv[1],options,providers=['CPUExecutionProvider'])
inp=sess.get_inputs()[0]
assert inp.shape[1:]==[3,256,256]
y,x=np.mgrid[:256,:256].astype(np.float32)/255
samples=[np.stack([x,y,x*y]),np.stack([y,1-x,x**2]),
         np.stack([x, y, ((x-.5)**2+(y-.5)**2 < .07)]),
         np.random.default_rng(42).random((3,256,256),dtype=np.float32)]
def run(frame):
    result=sess.run(None,{inp.name:frame[None].astype(np.float32,copy=False)})[0]
    assert result.shape==(1,512) and np.all(np.isfinite(result))
    norm=float(np.linalg.norm(result))
    assert norm>0
    return (result[0]/norm).tolist()
print('[probe] inference', file=sys.stderr, flush=True)
run(samples[0])
times=[]
rows=[]
for image in samples*2:
    start=time.monotonic()
    rows.append(run(image))
    times.append((time.monotonic()-start)*1000)
print(json.dumps(dict(medianMs=round(statistics.median(times),2),vectors=rows[:4])))
