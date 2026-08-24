from collections import deque
from time import monotonic

class SpeedTracker:
    def __init__(self, window_seconds: float = 2.5):
        self.window_seconds = window_seconds
        self.samples = deque()
        self.started_at = monotonic()
        self.initial_bytes = 0

    def reset(self, current_bytes: int):
        now = monotonic(); self.started_at = now; self.initial_bytes = current_bytes; self.samples.clear(); self.samples.append((now, current_bytes))

    def sample(self, current_bytes: int) -> tuple[float, float]:
        now = monotonic(); self.samples.append((now, current_bytes)); cutoff = now - self.window_seconds
        while len(self.samples) > 1 and self.samples[0][0] < cutoff: self.samples.popleft()
        t0, b0 = self.samples[0]
        current = max(0.0, (current_bytes - b0) / max(now - t0, 1e-9))
        average = max(0.0, (current_bytes - self.initial_bytes) / max(now - self.started_at, 1e-9))
        return current, average
