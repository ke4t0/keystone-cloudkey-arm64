"""CloudKey scheduling policy. Inlined into the verified worker by adaptive.py."""
import time
from pathlib import Path


class CloudKeyPolicy:
    def __init__(self):
        self.mode = "balanced"
        self.limit = 1
        self.next_sample = 0.0
        self.last_cpu = None
        self.cool_samples = 0
        self.refused = 0
        self.live_holds = self.delay = 0
        self.speech_timeouts = 0

    def observe(self, busy, available, capped):
        self.delay = 10 if available < 256 else 4 if (capped or busy >= 90 or available < 400) else 0
        self.cool_samples = (self.cool_samples + 1 if busy < 55 and available >= 640
                             and capped is False else 0)
        if available < 256:
            self.mode, self.limit = "memory-pause", 0
        elif capped or busy >= 85 or available < 400:
            self.mode, self.limit = "paced", 1
        elif self.cool_samples >= 3:
            self.mode, self.limit = "spare-capacity", 2
        else:
            self.mode, self.limit = "balanced", 1

    def sample(self):
        now = time.monotonic()
        if now < self.next_sample:
            return
        self.next_sample = now + 2
        try:
            with open('/proc/stat') as f:
                ticks = list(map(int, f.readline().split()[1:9]))
            total, idle = sum(ticks), ticks[3]
            previous, self.last_cpu = self.last_cpu, (total, idle)
            busy = 0
            if previous and total > previous[0]:
                busy = 100 * (1 - (idle - previous[1]) / (total - previous[0]))
            with open('/proc/meminfo') as f:
                available = next(int(x.split()[1]) for x in f if x.startswith('MemAvailable:')) / 1024
            freq = Path('/sys/devices/system/cpu/cpu0/cpufreq')
            try:
                capped = int((freq/'scaling_max_freq').read_text()) < int((freq/'cpuinfo_max_freq').read_text())
            except (OSError, ValueError):
                capped = None
            self.observe(busy, available, capped)
            if not previous:
                self.cool_samples = 0
        except (OSError, ValueError, StopIteration, IndexError):
            self.cool_samples = self.delay = 0
            self.mode, self.limit = "balanced", 1

    def defer_second(self, job):
        now = time.monotonic()
        if (self.delay and job.priority >= 2 and job.deadline-now > 30
                and now-job.admitted_at < self.delay):
            self.live_holds += 1
            return True
        return False

    def report(self):
        return dict(liveHolds=self.live_holds, holdSeconds=self.delay, mode=self.mode, backfillLimit=self.limit,
                    backfillRejected=self.refused, speechTimeouts=self.speech_timeouts)
