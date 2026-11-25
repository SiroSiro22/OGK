"""Bounded per-peer token buckets; no raw IPs are persisted for this limiter."""
import hashlib
import threading
import time
from collections import OrderedDict


class RequestLimiter:
    def __init__(self,capacity=300,refill=5,clock=time.monotonic):
        self.capacity=capacity;self.refill=refill;self.clock=clock
        self.buckets=OrderedDict();self.lock=threading.Lock()

    def allow(self,peer):
        key=hashlib.sha256(peer.encode()).digest();now=self.clock()
        with self.lock:
            tokens,last=self.buckets.pop(key,(self.capacity,now))
            tokens=min(self.capacity,tokens+max(0,now-last)*self.refill)
            allowed=tokens>=1
            self.buckets[key]=(tokens-1 if allowed else tokens,now)
            if len(self.buckets)>2048:self.buckets.popitem(last=False)
            return allowed
