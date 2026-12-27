"""Small files the apps remember things in. A file is always either the old or the new one, never half of one."""
import json
import os
import threading
import time
from pathlib import Path


def folder_of(name):
    """Where this app keeps its things. The tests give it another place."""
    told = os.environ.get("ENHANCED_DATA")
    base = Path(told) if told else Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "Arub bin Ali"
    place = base / name
    place.mkdir(parents=True, exist_ok=True)
    return place


def write(path, data):
    """Writes the whole file next to the old one first, and then puts it in its place."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    half = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        with open(half, "wb") as file:
            file.write(data if isinstance(data, bytes) else data.encode("utf-8"))
            file.flush()
            os.fsync(file.fileno())
        os.replace(half, path)
    finally:
        half.unlink(missing_ok=True)


class Store:
    """A little dictionary in a file. A file that cannot be understood is put aside and never written
    over, and one that cannot be opened at all stays as it is."""

    def __init__(self, path, first=None):
        self.path = Path(path)
        self._lock = threading.RLock()
        self._held = dict(first or {})
        self._writes = True
        try:
            self._held.update(self._read())
        except FileNotFoundError:
            pass
        except (ValueError, TypeError):
            self._put_aside()
        except OSError:
            self._writes = False

    def _read(self):
        for wait in (0.05, 0.1, 0.2, None):
            try:
                read = json.loads(self.path.read_text("utf-8"))
                return read if isinstance(read, dict) else dict(None)
            except PermissionError:  # something else is reading it at this moment
                if wait is None:
                    raise
                time.sleep(wait)

    def _put_aside(self):
        try:
            os.replace(self.path, self.path.with_name(f"{self.path.stem}.{int(time.time())}.broken{self.path.suffix}"))
        except OSError:
            self._writes = False

    def get(self, name, other=None):
        with self._lock:
            return self._held.get(name, other)

    def put(self, **values):
        with self._lock:
            if all(self._held.get(name, ...) == value for name, value in values.items()):
                return
            self._held.update(values)
            if self._writes:
                write(self.path, json.dumps(self._held, ensure_ascii=False, indent=1))

    def all(self):
        with self._lock:
            return dict(self._held)
