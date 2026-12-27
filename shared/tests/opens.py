"""Opens a finished app, waits until its first page is there, and closes it:  python opens.py "dist/MathLab GUI.exe"

This is what the release on GitHub is checked with, on a computer that has never seen the app.
"""
import ctypes
import json
import os
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes
from pathlib import Path

user32 = ctypes.WinDLL("user32")
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
WM_CLOSE = 0x10


def windows_of(pid):
    """The visible windows of this program and of what it has started, with their titles."""
    found, children = [], {pid}
    listed = subprocess.run(["powershell", "-NoProfile", "-Command", f"(Get-CimInstance Win32_Process -Filter 'ParentProcessId={pid}').ProcessId"], capture_output=True, text=True)
    children.update(int(one) for one in listed.stdout.split())

    def one(hwnd, _):
        owner, title = wintypes.DWORD(), ctypes.create_unicode_buffer(200)
        user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(owner))
        if owner.value in children and user32.IsWindowVisible(wintypes.HWND(hwnd)):
            user32.GetWindowTextW(wintypes.HWND(hwnd), title, 200)
            found.append((hwnd, title.value))
        return True

    user32.EnumWindows(ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(one), 0)
    return found


def main(exe):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as place:
        told = Path(place) / "times.json"
        env = {**os.environ, "ENHANCED_DATA": place, "ENHANCED_TIMES": str(told), "ENHANCED_DIALOG": "none"}
        start = time.perf_counter()
        app = subprocess.Popen([str(Path(exe).resolve())], env=env, cwd=place)
        times = {}
        while "page" not in times and app.poll() is None and time.perf_counter() - start < 90:
            time.sleep(0.05)
            try:
                times = json.loads(told.read_text("utf-8"))
            except (OSError, ValueError):
                pass  # it has not said anything yet, or is writing just now
        took = time.perf_counter() - start
        there = windows_of(app.pid)
        problems = []
        if "page" not in times:
            problems.append(f"no page after {took:.0f} s, said {times}, windows {[title for _, title in there]}, ended with {app.poll()}")
        time.sleep(2)
        for hwnd, _ in there:
            user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
        try:
            if app.wait(20):
                problems.append(f"it ended with {app.returncode}")
        except subprocess.TimeoutExpired:
            problems.append("it did not close")
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(app.pid)], capture_output=True)
        for log in Path(place).glob("*/log.txt"):
            problems.append(log.read_text("utf-8")[-1500:])
    if problems:
        raise SystemExit("\n".join(problems))
    print(f"{Path(exe).name}: the first page was there after {took:.1f} s, and it closed by itself")


if __name__ == "__main__":
    main(sys.argv[1])
