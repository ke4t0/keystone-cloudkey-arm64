"""Run against a patched worker inside the ARM64 Python environment."""
import asyncio
import importlib.util
import sys
import time
from types import SimpleNamespace as NS
import keystone

spec = importlib.util.spec_from_file_location("keystone.worker", sys.argv[1])
m = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = m
spec.loader.exec_module(m)

async def run():
    w = object.__new__(m.WorkerService)
    w._queue = m._LiveJobQueue()
    w._retro_queue = asyncio.Queue()
    w._live_queue_empty = asyncio.Event()
    w._work_ready = asyncio.Event()
    w._active_by_category = {'stt':0}
    w.config = NS(stt=NS(after_captions=True,max_audio_seconds=30),vision=NS(max_concurrency=1,process_past_deadline=False))
    w.cloudkey = m.CloudKeyPolicy()
    w.cloudkey.next_sample = float('inf')
    w._speech_timer = None
    w.live_active = w.retro_active = w._active_captions = 0
    def job(op,age=0):
        return m._QueuedJob(m._PRIORITY_ORDER[op],0,op,{},'',time.monotonic()-age,time.monotonic()+80)
    w._retro_queue.put_nowait(job('indexImages'))
    w._queue.put_nowait(job('speechToText',25))
    w._queue.put_nowait(job('describeImage'))
    w._queue.put_nowait(job('on_demand'))
    assert w._take_job()[0].operation=='on_demand'
    assert w._take_job()[0].operation=='speechToText'
    w._active_by_category['stt']=1
    w._queue.put_nowait(job('speechToText',30))
    assert w._take_job()[0].operation=='describeImage'
    assert w._take_job() is None
    w._active_by_category['stt']=0
    assert w._take_job()[0].operation=='speechToText'
    w._active_captions=w.live_active=1
    w._queue.put_nowait(job('speechToText'))
    assert w._take_job() is None
    w._speech_timer.cancel()
    w._end_speech_wait()
    w._active_captions=0
    assert w._take_job()[0].operation=='speechToText'
    assert w._take_job() is None
    w.live_active=0
    w.cloudkey.observe(10,200,False)
    assert w._take_job() is None and w._speech_timer
    w._speech_timer.cancel()
    w._end_speech_wait()
    for _ in range(3):
        w.cloudkey.observe(10,800,False)
    w.retro_active=1
    assert w._take_job()[1]
    print('Worker dispatch passed')
asyncio.run(run())
