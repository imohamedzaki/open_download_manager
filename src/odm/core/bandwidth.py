from __future__ import annotations
from threading import Lock
from time import monotonic, sleep

class BandwidthLimiter:
    """Thread-safe aggregate limiter shared by all segments of one download."""
    def __init__(self, bytes_per_second:int=0):
        self.limit=max(0,int(bytes_per_second)); self._lock=Lock(); self._next=monotonic()
    def consume(self,count:int)->None:
        if self.limit<=0 or count<=0:return
        with self._lock:
            now=monotonic()
            if self._next<now:self._next=now
            wait=max(0.0,self._next-now)
            self._next += count/self.limit
        if wait>0:sleep(wait)
