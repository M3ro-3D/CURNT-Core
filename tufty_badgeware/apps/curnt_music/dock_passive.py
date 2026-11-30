"""Passive NFC docks for ROOM CONTROL (no powered dock required).

A successful ISO14443-A UID is already checked by the reader; one read is
sufficient to switch without imposing a 15-second 3-sample delay.  The same
UID is only reported again after two missed polls or a different UID.
"""
INTERVAL_MS = 5000

class PassiveDockScanner:
    def __init__(self):
        self.next_read = None
        self.active = None
        self.misses = 0

    def pause(self):
        # On waking the Tufty may be docked somewhere else.
        self.next_read = None
        self.active = None
        self.misses = 0

    def tick(self, now_ms, read_uid):
        import time
        if self.next_read is not None and time.ticks_diff(now_ms, self.next_read) < 0:
            return None
        # At most one reader call per 5 seconds, even on reader failure.
        self.next_read = time.ticks_add(now_ms, INTERVAL_MS)
        uid = read_uid()
        if uid:
            uid = str(uid).replace(':', '').replace('-', '').upper()
            self.misses = 0
            if uid != self.active:
                self.active = uid
                return uid
        elif self.active is not None:
            self.misses += 1
            if self.misses >= 2:
                self.active = None
                self.misses = 0
        return None
