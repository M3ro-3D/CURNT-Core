"""Frequency-based manual timer adjustment, independent of hardware and Master."""
class TapAcceleration:
    def __init__(self, ticks_diff):
        self.ticks_diff = ticks_diff
        self.reset()

    def reset(self):
        self.last = None
        self.direction = 0
        self.count = 0

    def step(self, direction, now):
        if self.last is None or self.direction != direction or not 0 <= self.ticks_diff(now, self.last) <= 400:
            self.count = 1
        else:
            self.count = min(10, self.count + 1)
        self.last = now
        self.direction = direction
        return direction * (900 if self.count >= 10 else 300 if self.count >= 6 else 60 if self.count >= 3 else 30)

    def expire(self, now):
        if self.last is not None and self.ticks_diff(now, self.last) >= 600:
            self.reset()
