from contextlib import contextmanager
import fcntl
from functools import wraps
from pathlib import Path
import hashlib
import threading
_local = threading.local()

@contextmanager
def guard(private_dir, name, exclusive=True):
    path = Path(private_dir) / ".handover-locks" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    key = str(path.resolve())
    held = getattr(_local, "held", None)
    if held is None:
        held = _local.held = {}
    if key in held:
        if exclusive and not held[key]:
            raise RuntimeError("Cannot upgrade a shared handover lock")
        yield
        return
    with path.open("a+b") as stream:
        fcntl.flock(stream.fileno(), fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH)
        held[key] = exclusive
        try:
            yield
        finally:
            held.pop(key, None)

def statistics_write(global_file=False):
    def decorate(func):
        @wraps(func)
        def wrapped(private_dir, device_id, *args, **kwargs):
            key = func.__module__ + ("" if global_file else ":" + str(device_id))
            with guard(private_dir, "authority", False), guard(private_dir, hashlib.sha256(key.encode()).hexdigest()):
                return func(private_dir, device_id, *args, **kwargs)
        return wrapped
    return decorate
