"""The window: a real Windows window whose title bar is part of the page.

It keeps everything Windows gives to a normal window (the shadow, the round corners, resizing at
every edge, snapping, Win and the arrow keys, the snap layouts at the maximise button). Only the
strip at the top that Windows would fill with its own title bar is given to the page.
"""
import ctypes
import json
import time
from ctypes import POINTER, byref, c_int, c_void_p, c_wchar_p, sizeof, wintypes

from .webview2 import Engine, ole32

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32")
dwmapi = ctypes.WinDLL("dwmapi")
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT), ("style", wintypes.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", c_int),
        ("cbWndExtra", c_int), ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON), ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH), ("lpszMenuName", c_wchar_p), ("lpszClassName", c_wchar_p), ("hIconSm", wintypes.HICON),
    ]


class MINMAXINFO(ctypes.Structure):
    _fields_ = [(name, wintypes.POINT) for name in ("reserved", "size", "position", "least", "most")]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("monitor", wintypes.RECT), ("work", wintypes.RECT), ("flags", wintypes.DWORD)]


class WINDOWPLACEMENT(ctypes.Structure):
    _fields_ = [("length", wintypes.UINT), ("flags", wintypes.UINT), ("show", wintypes.UINT), ("least", wintypes.POINT), ("most", wintypes.POINT), ("normal", wintypes.RECT)]


class TRACKMOUSEEVENT(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("flags", wintypes.DWORD), ("hwnd", wintypes.HWND), ("time", wintypes.DWORD)]


class MARGINS(ctypes.Structure):
    _fields_ = [("left", c_int), ("right", c_int), ("top", c_int), ("bottom", c_int)]


class TITLEBARINFOEX(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("title", wintypes.RECT), ("states", wintypes.DWORD * 6), ("rects", wintypes.RECT * 6)]


class FLASHWINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("hwnd", wintypes.HWND), ("flags", wintypes.DWORD), ("count", wintypes.UINT), ("timeout", wintypes.DWORD)]


def _declare(library, name, restype, *argtypes):
    function = getattr(library, name)
    function.restype = restype
    function.argtypes = argtypes
    return function


H, U, W, L, B = wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM, wintypes.BOOL
DefWindowProcW = _declare(user32, "DefWindowProcW", LRESULT, H, U, W, L)
CreateWindowExW = _declare(user32, "CreateWindowExW", H, wintypes.DWORD, c_wchar_p, c_wchar_p, wintypes.DWORD, c_int, c_int, c_int, c_int, H, wintypes.HMENU, wintypes.HINSTANCE, c_void_p)
RegisterClassExW = _declare(user32, "RegisterClassExW", wintypes.ATOM, POINTER(WNDCLASSEXW))
SetWindowPos = _declare(user32, "SetWindowPos", B, H, H, c_int, c_int, c_int, c_int, U)
ShowWindow = _declare(user32, "ShowWindow", B, H, c_int)
PostMessageW = _declare(user32, "PostMessageW", B, H, U, W, L)
SendMessageW = _declare(user32, "SendMessageW", LRESULT, H, U, W, L)
GetClientRect = _declare(user32, "GetClientRect", B, H, POINTER(wintypes.RECT))
GetWindowRect = _declare(user32, "GetWindowRect", B, H, POINTER(wintypes.RECT))
GetDpiForWindow = _declare(user32, "GetDpiForWindow", U, H)
GetSystemMetricsForDpi = _declare(user32, "GetSystemMetricsForDpi", c_int, c_int, U)
IsZoomed = _declare(user32, "IsZoomed", B, H)
IsIconic = _declare(user32, "IsIconic", B, H)
MonitorFromWindow = _declare(user32, "MonitorFromWindow", wintypes.HMONITOR, H, wintypes.DWORD)
MonitorFromPoint = _declare(user32, "MonitorFromPoint", wintypes.HMONITOR, wintypes.POINT, wintypes.DWORD)
MonitorFromRect = _declare(user32, "MonitorFromRect", wintypes.HMONITOR, POINTER(wintypes.RECT), wintypes.DWORD)
GetMonitorInfoW = _declare(user32, "GetMonitorInfoW", B, wintypes.HMONITOR, POINTER(MONITORINFO))
GetWindowPlacement = _declare(user32, "GetWindowPlacement", B, H, POINTER(WINDOWPLACEMENT))
SetWindowPlacement = _declare(user32, "SetWindowPlacement", B, H, POINTER(WINDOWPLACEMENT))
GetWindowLongW = _declare(user32, "GetWindowLongW", wintypes.LONG, H, c_int)
SetWindowLongW = _declare(user32, "SetWindowLongW", wintypes.LONG, H, c_int, wintypes.LONG)
LoadImageW = _declare(user32, "LoadImageW", wintypes.HANDLE, wintypes.HINSTANCE, c_wchar_p, U, c_int, c_int, U)
LoadCursorW = _declare(user32, "LoadCursorW", wintypes.HANDLE, wintypes.HINSTANCE, c_void_p)
TrackMouseEvent = _declare(user32, "TrackMouseEvent", B, POINTER(TRACKMOUSEEVENT))
FillRect = _declare(user32, "FillRect", c_int, wintypes.HDC, POINTER(wintypes.RECT), wintypes.HBRUSH)
SetForegroundWindow = _declare(user32, "SetForegroundWindow", B, H)
CreateSolidBrush = _declare(gdi32, "CreateSolidBrush", wintypes.HBRUSH, wintypes.COLORREF)
DeleteObject = _declare(gdi32, "DeleteObject", B, wintypes.HANDLE)
DwmSetWindowAttribute = _declare(dwmapi, "DwmSetWindowAttribute", ctypes.c_long, H, wintypes.DWORD, c_void_p, wintypes.DWORD)
DwmExtendFrameIntoClientArea = _declare(dwmapi, "DwmExtendFrameIntoClientArea", ctypes.c_long, H, POINTER(MARGINS))
SetLayeredWindowAttributes = _declare(user32, "SetLayeredWindowAttributes", B, H, wintypes.COLORREF, wintypes.BYTE, wintypes.DWORD)
GetModuleHandleW = _declare(kernel32, "GetModuleHandleW", wintypes.HMODULE, c_wchar_p)
GetSystemMenu = _declare(user32, "GetSystemMenu", wintypes.HMENU, H, B)
EnableMenuItem = _declare(user32, "EnableMenuItem", B, wintypes.HMENU, U, U)
TrackPopupMenu = _declare(user32, "TrackPopupMenu", c_int, wintypes.HMENU, U, c_int, c_int, c_int, H, c_void_p)
FlashWindowEx = _declare(user32, "FlashWindowEx", B, POINTER(FLASHWINFO))
SetTimer = _declare(user32, "SetTimer", ctypes.c_size_t, H, ctypes.c_size_t, U, c_void_p)
KillTimer = _declare(user32, "KillTimer", B, H, ctypes.c_size_t)
FindWindowW = _declare(user32, "FindWindowW", H, c_wchar_p, c_wchar_p)
AllowSetForegroundWindow = _declare(user32, "AllowSetForegroundWindow", B, wintypes.DWORD)

WM_DESTROY, WM_MOVE, WM_SIZE, WM_ACTIVATE, WM_SETFOCUS, WM_CLOSE, WM_ERASEBKGND = 0x2, 0x3, 0x5, 0x6, 0x7, 0x10, 0x14
WM_GETMINMAXINFO, WM_NCCALCSIZE, WM_NCHITTEST, WM_NCACTIVATE, WM_ENDSESSION, WM_SETCURSOR = 0x24, 0x83, 0x84, 0x86, 0x16, 0x20
WM_NCMOUSEMOVE, WM_NCLBUTTONDOWN, WM_NCLBUTTONUP, WM_NCLBUTTONDBLCLK, WM_NCRBUTTONUP, WM_NCMOUSELEAVE = 0xA0, 0xA1, 0xA2, 0xA3, 0xA5, 0x2A2
WM_SYSCOMMAND, WM_DPICHANGED, WM_APP, WM_ENTERSIZEMOVE, WM_EXITSIZEMOVE, WM_MOVING, WM_NCPAINT = 0x112, 0x2E0, 0x8000, 0x231, 0x232, 0x216, 0x85
WM_GETTITLEBARINFOEX, WM_QUERYENDSESSION = 0x33F, 0x11
HTCLIENT, HTCAPTION, HTTOP, HTTOPLEFT, HTTOPRIGHT, HTMAXBUTTON = 1, 2, 12, 13, 14, 9
SW_NORMAL, SW_MAXIMIZE, SW_MINIMIZE, SW_RESTORE = 1, 3, 6, 9
WS_OVERLAPPEDWINDOW, WS_CLIPCHILDREN, WS_CLIPSIBLINGS, WS_CHILD, WS_VISIBLE, WS_POPUP = 0xCF0000, 0x2000000, 0x4000000, 0x40000000, 0x10000000, 0x80000000
SWP_NOSIZE, SWP_NOMOVE, SWP_NOZORDER, SWP_NOACTIVATE, SWP_FRAMECHANGED, SWP_SHOWWINDOW, SWP_HIDEWINDOW = 1, 2, 4, 0x10, 0x20, 0x40, 0x80
FLUSH, WAKE, WM_TIMER = WM_APP + 1, WM_APP + 2, 0x113
PATIENCE = 7000  # how long the engine may take before another one is tried, in a fresh folder


def scale_aware():
    """Every pixel is ours at every scaling, also when the window goes to another screen."""
    try:
        user32.SetProcessDpiAwarenessContext.argtypes = [c_void_p]
        user32.SetProcessDpiAwarenessContext(-4)
    except (AttributeError, OSError):
        pass


def ref(rgb):
    return rgb[0] | rgb[1] << 8 | rgb[2] << 16


def signed(value):
    value &= 0xFFFF
    return value - 0x10000 if value & 0x8000 else value


class Window:
    def __init__(self, name, title, icon, loader, data, ground, light, size=None, least=(900, 560), place=None, arguments="", on_ready=None, on_message=None, on_closing=None, on_failed=None):
        ole32.CoInitializeEx(None, 2)
        self.name, self.title = name, title
        self.least = least
        self.on_message, self.on_closing, self.on_ready, self.on_failed = on_message, on_closing, on_ready, on_failed
        self.ground, self.light = ground, light
        self.engine = None
        self.fullscreen = None
        self.maximise = None  # where the page has its maximise button, in pixels of the screen
        self.sinks = {}
        self.outbox = []
        self.outbox_calls = []
        self.over_maximise = False
        self.shown_at = 0
        self._state = None
        self.ask_page = None  # asks the page for what it still has to write down before the window closes
        self._closing = self._asked = False
        self._brush = CreateSolidBrush(ref(ground))
        self._procedure = WNDPROC(self._guarded)
        self._sink_procedure = WNDPROC(self._sink)
        instance = GetModuleHandleW(None)
        big, small = (LoadImageW(None, icon, 1, side, side, 0x10) if icon else None for side in (64, 32))
        cursor = LoadCursorW(None, 32512)
        self.kind = f"doaor.{name}"
        for kind, procedure in ((self.kind, self._procedure), (self.kind + ".edge", self._sink_procedure)):
            one = WNDCLASSEXW(sizeof(WNDCLASSEXW), 8, procedure, 0, 0, instance, big, cursor, None, None, kind, small)
            if not RegisterClassExW(byref(one)):
                raise ctypes.WinError(ctypes.get_last_error())
        self.hwnd = None
        left, top, width, height, zoomed = self._where(size, place)
        self.hwnd = CreateWindowExW(0, self.kind, title, WS_OVERLAPPEDWINDOW | WS_CLIPCHILDREN, left, top, width, height, None, None, instance, None)
        if not self.hwnd:
            raise ctypes.WinError(ctypes.get_last_error())
        self.dress()
        SetWindowPos(self.hwnd, None, 0, 0, 0, 0, SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_FRAMECHANGED | SWP_NOACTIVATE)
        ShowWindow(self.hwnd, SW_MAXIMIZE if zoomed else SW_NORMAL)
        self.shown_at = time.perf_counter()
        self._start_engine = lambda folder: Engine(self.hwnd, loader, folder, ground, arguments, on_ready=self._engine_ready, on_message=self._incoming, on_failed=self._failed)
        self._folders = [data + " 2", data + " 3"]
        self._given_up = []
        self.engine = self._start_engine(data)
        SetTimer(self.hwnd, 1, PATIENCE, None)

    # Size and place

    def _where(self, size, place):
        """Where it was the last time, if there is still a screen. Otherwise in the middle, and as
        large as suits the screen."""
        point = wintypes.POINT()
        user32.GetCursorPos(byref(point))
        if place:
            rect = wintypes.RECT(*place["rect"])
            monitor = MonitorFromRect(byref(rect), 0)
            if monitor:
                work = self._work(monitor)
                width = min(rect.right - rect.left, work.right - work.left)
                height = min(rect.bottom - rect.top, work.bottom - work.top)
                left = min(max(rect.left, work.left - 8), work.right - width + 8)
                top = min(max(rect.top, work.top), work.bottom - height + 8)
                return left, top, width, height, bool(place.get("zoomed"))
        monitor = MonitorFromPoint(point, 1)
        work = self._work(monitor)
        dpi = wintypes.UINT(96)
        other = wintypes.UINT(96)
        try:
            ctypes.WinDLL("shcore").GetDpiForMonitor(wintypes.HMONITOR(monitor), 0, byref(dpi), byref(other))
        except OSError:
            pass
        scale = dpi.value / 96
        room = work.right - work.left, work.bottom - work.top
        wide, high = size or (min(1800, max(1120, room[0] / scale * 0.68)), min(1180, max(700, room[1] / scale * 0.78)))
        width = min(int(wide * scale), int(room[0] * 0.94))
        height = min(int(high * scale), int(room[1] * 0.94))
        return work.left + (room[0] - width) // 2, work.top + (room[1] - height) // 2, width, height, False

    @staticmethod
    def _work(monitor, whole=False):
        info = MONITORINFO(cbSize=sizeof(MONITORINFO))
        GetMonitorInfoW(monitor, byref(info))
        return info.monitor if whole else info.work

    @property
    def dpi(self):
        return GetDpiForWindow(self.hwnd) or 96

    def client(self):
        rect = wintypes.RECT()
        GetClientRect(self.hwnd, byref(rect))
        return rect

    def placement(self):
        """What to remember for the next time."""
        place = WINDOWPLACEMENT(length=sizeof(WINDOWPLACEMENT))
        if self.fullscreen:
            place, zoomed = self.fullscreen[1], self.fullscreen[1].show == SW_MAXIMIZE
        else:
            if not GetWindowPlacement(self.hwnd, byref(place)):
                return None
            zoomed = place.show == SW_MAXIMIZE or bool(place.show == 2 and place.flags & 2)
        rect = place.normal
        # Windows counts this rectangle from the corner of the free area, not of the screen.
        monitor = MonitorFromWindow(self.hwnd, 2)
        work, whole = self._work(monitor), self._work(monitor, True)
        dx, dy = work.left - whole.left, work.top - whole.top
        return {"rect": [rect.left + dx, rect.top + dy, rect.right + dx, rect.bottom + dy], "zoomed": zoomed}

    # Looks

    def dress(self):
        """Colours of the frame that Windows draws: a fine line, a little lighter than the page."""
        def put(attribute, value):
            number = c_int(value)
            DwmSetWindowAttribute(self.hwnd, attribute, byref(number), 4)

        put(20, 0 if self.light else 1)
        put(33, 2)
        line = (196, 196, 196) if self.light else (44, 44, 44)
        put(34, ref(line))
        put(35, ref(self.ground))

    def paint(self, ground, light):
        self.ground, self.light = tuple(ground), bool(light)
        old, self._brush = self._brush, CreateSolidBrush(ref(self.ground))
        DeleteObject(old)
        self.dress()
        if self.engine:
            self.engine.color(self.ground)

    # The engine

    def _engine_ready(self):
        late = next((one for one in self._given_up if one.core), None)
        if late:
            self._given_up.remove(late)
            if self.engine.core:
                late.close()
                return
            self._given_up.append(self.engine)
            self.engine = late
        KillTimer(self.hwnd, 1)
        self._fit()
        if self.on_ready:
            self.on_ready(self)
        self._make_sinks()
        self.tell_state(force=True)
        self.engine.focus()

    def _failed(self, result):
        if self._folders and not self.engine.core:
            self._try_again()
        elif self.on_failed:
            self.on_failed(result)

    def _try_again(self):
        """After a crash the folder of the engine can stay locked for a while. Another one always works."""
        self._given_up.append(self.engine)
        self.engine = self._start_engine(self._folders.pop(0))
        SetTimer(self.hwnd, 1, PATIENCE * 2, None)

    def _fit(self):
        if self.engine and self.engine.controller:
            rect = self.client()
            self.engine.place(0, 0, rect.right, rect.bottom)

    def _incoming(self, text):
        if self.on_message:
            self.on_message(text)

    def send(self, message):
        """From any thread: a message for the page."""
        self.outbox.append(json.dumps(message, ensure_ascii=False, separators=(",", ":"), default=str))
        PostMessageW(self.hwnd, FLUSH, 0, 0)

    def wake_up(self):
        PostMessageW(self.hwnd, FLUSH, 0, 0)

    def _flush(self):
        calls, self.outbox_calls = self.outbox_calls, []
        for run in calls:
            run()
        if not (self.engine and self.engine.core):
            return
        waiting, self.outbox = self.outbox, []
        for text in waiting:
            self.engine.send(text)

    def tell_state(self, force=False):
        state = {
            "maximised": bool(IsZoomed(self.hwnd)),
            "active": user32.GetForegroundWindow() == self.hwnd,
            "fullscreen": bool(self.fullscreen),
        }
        if force or state != self._state:
            self._state = state
            self.send({"event": "window", "data": state})

    # What the page asks for

    def minimise(self):
        ShowWindow(self.hwnd, SW_MINIMIZE)

    def toggle(self):
        if self.fullscreen:
            self.set_fullscreen(False)
            return
        PostMessageW(self.hwnd, WM_SYSCOMMAND, 0xF120 if IsZoomed(self.hwnd) else 0xF030, 0)

    def close(self):
        PostMessageW(self.hwnd, WM_CLOSE, 0, 0)

    def finish(self):
        """Closes the window now."""
        if self._closing:
            return
        self._closing = True
        if self.on_closing:
            self.on_closing(self)
        user32.DestroyWindow(wintypes.HWND(self.hwnd))

    def set_fullscreen(self, yes):
        if yes == bool(self.fullscreen):
            return
        if yes:
            place = WINDOWPLACEMENT(length=sizeof(WINDOWPLACEMENT))
            GetWindowPlacement(self.hwnd, byref(place))
            style = GetWindowLongW(self.hwnd, -16)
            self.fullscreen = (style, place)
            whole = self._work(MonitorFromWindow(self.hwnd, 2), True)
            SetWindowLongW(self.hwnd, -16, ctypes.c_long((style & ~WS_OVERLAPPEDWINDOW & 0xFFFFFFFF) | WS_POPUP).value)
            SetWindowPos(self.hwnd, None, whole.left, whole.top, whole.right - whole.left, whole.bottom - whole.top, SWP_NOZORDER | SWP_FRAMECHANGED)
        else:
            style, place = self.fullscreen
            self.fullscreen = None
            SetWindowLongW(self.hwnd, -16, style)
            SetWindowPlacement(self.hwnd, byref(place))
            SetWindowPos(self.hwnd, None, 0, 0, 0, 0, SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_FRAMECHANGED)
        self._place_sinks()
        self.tell_state()

    def attention(self):
        """The button in the taskbar lights up until someone looks."""
        FlashWindowEx(byref(FLASHWINFO(sizeof(FLASHWINFO), self.hwnd, 0x3 | 0xC, 0, 0)))

    def front(self):
        if IsIconic(self.hwnd):
            ShowWindow(self.hwnd, SW_RESTORE)
        SetForegroundWindow(self.hwnd)

    def frame(self, maximise):
        """The page says where its maximise button is, in pixels of the screen: [left, top, width, height]."""
        self.maximise = maximise
        self._place_sinks()

    # The edge at the top and the maximise button. The page covers the whole window, so Windows
    # would never hear of the mouse there. Two windows nobody can see lie over them.

    def _make_sinks(self):
        instance = GetModuleHandleW(None)
        for name in ("edge", "maximise"):
            sink = CreateWindowExW(0x80000 | 0x200000 | 0x8000000, self.kind + ".edge", None, WS_CHILD | WS_CLIPSIBLINGS, 0, 0, 0, 0, self.hwnd, None, instance, None)
            SetLayeredWindowAttributes(sink, 0, 255, 2)
            self.sinks[sink] = name
        self._place_sinks()

    def _place_sinks(self):
        scale, width = self.dpi / 96, self.client().right
        for sink, name in self.sinks.items():
            if name == "edge":
                rect = (0, 0, width, max(4, round(5 * scale)))
                there = not IsZoomed(self.hwnd) and not self.fullscreen
            else:
                there = bool(self.maximise) and not self.fullscreen
                rect = tuple(self.maximise or (0, 0, 0, 0))
                if there and not IsZoomed(self.hwnd):  # the edge above it still resizes
                    edge = max(4, round(5 * scale))
                    rect = (rect[0], max(rect[1], edge), rect[2], rect[3] - max(0, edge - rect[1]))
            SetWindowPos(sink, None, *rect, SWP_NOACTIVATE | (SWP_SHOWWINDOW if there else SWP_HIDEWINDOW))

    def _sink(self, hwnd, message, wparam, lparam):
        try:
            name = self.sinks.get(hwnd)
            if message == WM_NCHITTEST and name:
                if name == "maximise":
                    return HTMAXBUTTON
                rect = wintypes.RECT()
                GetWindowRect(self.hwnd, byref(rect))
                corner = 18 * self.dpi // 96
                x = signed(lparam)
                return HTTOPLEFT if x < rect.left + corner else HTTOPRIGHT if x > rect.right - corner else HTTOP
            if name == "edge" and WM_NCMOUSEMOVE <= message <= WM_NCLBUTTONDBLCLK:
                return SendMessageW(self.hwnd, message, wparam, lparam)
            if name == "maximise":
                if message == WM_NCMOUSEMOVE:
                    if not self.over_maximise:
                        self.over_maximise = True
                        TrackMouseEvent(byref(TRACKMOUSEEVENT(sizeof(TRACKMOUSEEVENT), 0x12, hwnd, 0)))
                        self.send({"event": "maximise", "data": "over"})
                    return DefWindowProcW(hwnd, message, wparam, lparam)
                if message == WM_NCMOUSELEAVE:
                    self.over_maximise = False
                    self.send({"event": "maximise", "data": "out"})
                    return 0
                if message in (WM_NCLBUTTONDOWN, WM_NCLBUTTONDBLCLK):
                    self.send({"event": "maximise", "data": "down"})
                    return 0
                if message == WM_NCLBUTTONUP:
                    self.toggle()
                    return 0
            if message == WM_ERASEBKGND:
                return 1
        except Exception:
            import traceback

            traceback.print_exc()
        return DefWindowProcW(hwnd, message, wparam, lparam)

    # Messages of Windows

    def _guarded(self, hwnd, message, wparam, lparam):
        try:
            answer = self._on(hwnd, message, wparam, lparam)
            if answer is not None:
                return answer
        except Exception:
            import traceback

            traceback.print_exc()
        return DefWindowProcW(hwnd, message, wparam, lparam)

    def _on(self, hwnd, message, wparam, lparam):
        if message == WM_NCCALCSIZE and wparam:
            rect = wintypes.RECT.from_address(lparam)
            if self.fullscreen:
                return 0
            top = rect.top
            DefWindowProcW(hwnd, message, wparam, lparam)
            rect.top = top
            if IsZoomed(hwnd):
                dpi = GetDpiForWindow(hwnd) or 96
                rect.top += GetSystemMetricsForDpi(33, dpi) + GetSystemMetricsForDpi(92, dpi)
                self._leave_taskbar(rect, hwnd)
            return 0
        if message == FLUSH:
            self._flush()
            return 0
        if message == WM_ERASEBKGND:
            rect = self.client()
            FillRect(wparam, byref(rect), self._brush)
            return 1
        if message == WM_SIZE:
            if self.engine:
                self.engine.visible(wparam != 1)
                if wparam != 1:
                    self._fit()
                    self._place_sinks()
                    self.tell_state()
            return 0
        if message in (WM_MOVE, WM_MOVING):
            if self.engine:
                self.engine.moved()
            return None
        if message == WM_GETMINMAXINFO:
            info = MINMAXINFO.from_address(lparam)
            scale = (GetDpiForWindow(hwnd) or 96) / 96
            work = self._work(MonitorFromWindow(hwnd, 2))
            info.least.x = min(round(self.least[0] * scale), work.right - work.left)
            info.least.y = min(round(self.least[1] * scale), work.bottom - work.top)
            return 0
        if message == WM_ACTIVATE:
            if self.engine and self.engine.controller:
                self.tell_state()
                if wparam & 0xFFFF:
                    self.engine.focus()
            return None
        if message == WM_SETFOCUS:
            if self.engine:
                self.engine.focus()
            return 0
        if message == WM_DPICHANGED:
            rect = wintypes.RECT.from_address(lparam)
            SetWindowPos(hwnd, None, rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top, SWP_NOZORDER | SWP_NOACTIVATE)
            self._place_sinks()
            return 0
        if message == WM_CLOSE:
            if self.ask_page and not self._asked and not self._closing:
                self._asked = True
                self.ask_page()
                SetTimer(self.hwnd, 2, 600, None)
            else:
                self.finish()
            return 0
        if message == WM_QUERYENDSESSION:
            if self.ask_page and not self._asked:
                self.ask_page()
            return 1
        if message == WM_ENDSESSION and wparam and self.on_closing and not self._closing:
            self._closing = True
            self.on_closing(self)
            return 0
        if message == WM_GETTITLEBARINFOEX and self.maximise:
            # Windows opens its layouts for snapping under the button, so it has to know our own one.
            answer = DefWindowProcW(hwnd, message, wparam, lparam)
            corner = wintypes.POINT(0, 0)
            user32.ClientToScreen(wintypes.HWND(hwnd), byref(corner))
            left, top, width, height = self.maximise
            left, top = left + corner.x, top + corner.y
            info = TITLEBARINFOEX.from_address(lparam)
            info.rects[2] = wintypes.RECT(left - width, top, left, top + height)
            info.rects[3] = wintypes.RECT(left, top, left + width, top + height)
            info.rects[5] = wintypes.RECT(left + width, top, left + 2 * width, top + height)
            return answer
        if message == WAKE:
            self.front()
            return 0
        if message == WM_TIMER and wparam == 2:
            self.finish()
            return 0
        if message == WM_TIMER and wparam == 1:
            KillTimer(hwnd, 1)
            if self.engine and not self.engine.core and self._folders:
                self._try_again()
            return 0
        if message == WM_DESTROY:
            if self.engine:
                self.engine.close()
            user32.PostQuitMessage(0)
            return 0
        return None

    def _leave_taskbar(self, rect, hwnd):
        """A taskbar that hides itself must still find its edge when the window covers the screen."""
        shell32 = ctypes.WinDLL("shell32")

        class APPBARDATA(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("hwnd", H), ("message", U), ("edge", U), ("rect", wintypes.RECT), ("lparam", L)]

        data = APPBARDATA(cbSize=sizeof(APPBARDATA))
        shell32.SHAppBarMessage.restype = ctypes.c_size_t
        if not shell32.SHAppBarMessage(4, byref(data)) & 1:
            return
        data.rect = self._work(MonitorFromWindow(hwnd, 2), True)
        for edge, name, step in ((0, "left", 2), (1, "top", 2), (2, "right", -2), (3, "bottom", -2)):
            data.edge = edge
            if shell32.SHAppBarMessage(11, byref(data)):
                setattr(rect, name, getattr(rect, name) + step)

    def menu(self, x=None, y=None):
        """The menu Windows shows for Alt and Space."""
        menu = GetSystemMenu(self.hwnd, False)
        zoomed = bool(IsZoomed(self.hwnd))
        for item, on in ((0xF120, zoomed), (0xF010, not zoomed), (0xF000, not zoomed), (0xF020, True), (0xF030, not zoomed)):
            EnableMenuItem(menu, item, 0 if on else 1)
        rect = wintypes.RECT()
        GetWindowRect(self.hwnd, byref(rect))
        picked = TrackPopupMenu(menu, 0x100, rect.left + 12 if x is None else x, rect.top + 40 if y is None else y, 0, self.hwnd, None)
        if picked:
            PostMessageW(self.hwnd, WM_SYSCOMMAND, picked, 0)

    @staticmethod
    def loop():
        message = wintypes.MSG()
        while user32.GetMessageW(byref(message), None, 0, 0) > 0:
            user32.TranslateMessage(byref(message))
            user32.DispatchMessageW(byref(message))


def wake(name):
    """Is this app already open? Then that window comes to the front."""
    other = FindWindowW(f"doaor.{name}", None)
    if other:
        AllowSetForegroundWindow(0xFFFFFFFF)
        PostMessageW(other, WAKE, 0, 0)
    return bool(other)
