"""One Tufty-local optional NFC lease. No background task and no wall clock."""
import time

class DockContext:
    def __init__(self,clock=None):
        self.clock=clock or time
        self.minutes=0
        self.tag=None
        self.last_seen=None
        self.absent_at=None
        self.overrides=set()
        self.room_base=None
        self.generation=0

    def configure(self,data):
        value=data.get('nfc_retention_minutes',0)
        self.minutes=value if type(value) is int and 0 <= value <= 1440 else 0
        if not self.minutes and self.absent_at is not None:
            self.clear()

    def clear(self):
        self.tag=self.last_seen=self.absent_at=None
        self.overrides.clear()
        self.generation+=1

    def current(self,now=None):
        if now is None: now=self.clock.ticks_ms()
        if self.absent_at is not None and (not self.minutes or
                self.clock.ticks_diff(now,self.absent_at)<0 or
                self.clock.ticks_diff(now,self.absent_at)>=self.minutes*60000):
            self.clear()
        return self.tag if self.minutes else None

    def sample(self,uid,now=None):
        import curnt_power
        curnt_power.power.nfc(uid)
        if now is None: now=self.clock.ticks_ms()
        self.current(now)
        if uid:
            uid=str(uid).replace(':','').replace('-','').upper()
            if uid!=self.tag:
                self.overrides.clear()
                self.generation+=1
            self.tag=uid
            self.last_seen=now
            self.absent_at=None
        elif self.tag is not None and self.absent_at is None:
            self.absent_at=now
        return uid

    def suspend(self):
        # No reader during standby/transition. Never extend a known absence.
        if self.tag is not None and self.absent_at is None:
            self.absent_at=self.last_seen
        self.current()

    def physical(self):
        return self.tag if self.absent_at is None else None

    def for_app(self,name):
        uid=self.current()
        return None if name in self.overrides else uid

    def manual(self,name):
        if self.current(): self.overrides.add(name)

context=DockContext()
