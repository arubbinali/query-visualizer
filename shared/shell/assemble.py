"""Puts the page of an app and the parts it shares with the others into one folder.

The finished .exe files contain exactly this folder.
"""
import os
import shutil
from pathlib import Path


def _files(root):
    for place, folders, names in os.walk(root):
        folders[:] = [f for f in folders if f != "__pycache__"]
        for name in names:
            path = Path(place) / name
            yield path.relative_to(root), path


def assemble(app, shared):
    out = app / "build" / "ui"
    wanted = {Path("shared") / name: path for name, path in _files(shared / "ui")}
    wanted.update(_files(app / "ui"))
    out.mkdir(parents=True, exist_ok=True)
    for name, path in list(_files(out)):
        if name not in wanted:
            path.unlink()
    for name, path in wanted.items():
        target = out / name
        there = target.stat() if target.exists() else None
        now = path.stat()
        if there and there.st_size == now.st_size and int(there.st_mtime) == int(now.st_mtime):
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
    return out
