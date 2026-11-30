"""Hardware-neutral NFC sampling/debounce for a Tufty 2350 PN532 reader.

A driver supplies a UID (hex string) or None. No hardware assumptions here.
Only a stable UID is sent; removal is emitted once after a grace interval.
"""
class DockDebouncer:
    def __init__(self, reads=3, loss_ms=1800):
        self.reads = reads
        self.loss_ms = loss_ms
        self.candidate = None
        self.count = 0
        self.active = None
        self.last_seen = None

    def sample(self, uid, now_ms):
        if uid:
            uid = str(uid).replace(':', '').replace('-', '').upper()
            self.last_seen = now_ms if uid == self.active else self.last_seen
            if uid != self.candidate:
                self.candidate, self.count = uid, 1
            else:
                self.count += 1
            if self.count >= self.reads and uid != self.active:
                self.active, self.last_seen = uid, now_ms
                return uid
            return False
        self.candidate, self.count = None, 0
        if self.active is not None and self.last_seen is not None and now_ms - self.last_seen >= self.loss_ms:
            self.active, self.last_seen = None, None
            return None
        return False
