"""USB-edge-triggered NFC window. No continuous reader polling.

Tick at least once per second. The first read happens on the connect edge;
then at most nine more reads at one-second intervals. Only a stable UID is
reported. A known dock is marked only after the master acknowledges mapping.
"""
class ChargeDockScanner:
    def __init__(self, attempts=10, interval_ms=1000, stable_reads=3):
        self.attempts = attempts
        self.interval_ms = interval_ms
        self.stable_reads = stable_reads
        self.connected = None
        self.next_read = None
        self.remaining = 0
        self.candidate = None
        self.count = 0
        self.reported = False
        self.known_dock = False

    def tick(self, connected, now_ms, read_uid):
        connected = bool(connected)
        if self.connected is None:
            self.connected = connected
            if connected:
                self._start(now_ms)
        elif connected != self.connected:
            self.connected = connected
            if not connected:
                was_known = self.known_dock
                self._reset()
                return ('undock', None) if was_known else None
            self._start(now_ms)
        if not connected or self.reported or not self.remaining:
            return None
        # ticks_diff handles MicroPython wraparound; injection keeps tests portable.
        try:
            import time
            due = time.ticks_diff(now_ms, self.next_read) >= 0
        except AttributeError:
            due = now_ms >= self.next_read
        if not due:
            return None
        self.remaining -= 1
        self.next_read = now_ms + self.interval_ms
        uid = read_uid()
        if uid:
            uid = str(uid).replace(':', '').replace('-', '').upper()
            if uid == self.candidate:
                self.count += 1
            else:
                self.candidate, self.count = uid, 1
            if self.count >= self.stable_reads:
                self.reported = True
                return ('dock', uid)
        else:
            self.candidate, self.count = None, 0
        return None

    def acknowledge(self, known):
        self.known_dock = bool(known)

    def _reset(self):
        self.remaining = 0
        self.next_read = None
        self.candidate = None
        self.count = 0
        self.reported = False
        self.known_dock = False

    def _start(self, now_ms):
        self._reset()
        self.remaining = self.attempts
        self.next_read = now_ms
