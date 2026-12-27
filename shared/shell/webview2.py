"""WebView2, the browser engine that is part of Windows 11, spoken to directly.

Only ctypes is used. The usual way (pywebview) goes through .NET, and loading .NET takes longer
than everything else an app of this size does before its window is there.

The numbers in `slot(...)` are places in the tables of the COM interfaces, in the order in which
Microsoft's own library declares them.
"""
import ctypes
import os
from ctypes import POINTER, byref, c_int32, c_uint32, c_void_p, c_wchar_p, wintypes

HRESULT = ctypes.c_long
S_OK = 0
E_NOINTERFACE = -2147467262
E_POINTER = -2147467261

ole32 = ctypes.WinDLL("ole32")
ole32.CoTaskMemAlloc.restype = c_void_p
ole32.CoTaskMemAlloc.argtypes = [ctypes.c_size_t]
ole32.CoTaskMemFree.argtypes = [c_void_p]
ole32.CoInitializeEx.argtypes = [c_void_p, wintypes.DWORD]


class GUID(ctypes.Structure):
    _fields_ = [("a", c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16), ("d", ctypes.c_ubyte * 8)]

    @classmethod
    def of(cls, text):
        a, b, c, *rest = text.strip("{}").split("-")
        return cls(int(a, 16), int(b, 16), int(c, 16), (ctypes.c_ubyte * 8)(*bytes.fromhex("".join(rest))))


class Color(ctypes.Structure):
    _fields_ = [("a", ctypes.c_ubyte), ("r", ctypes.c_ubyte), ("g", ctypes.c_ubyte), ("b", ctypes.c_ubyte)]


class Failed(OSError):
    """A call to the engine that did not work out."""


def check(result, what):
    if result < 0:
        raise Failed(f"{what} failed (0x{result & 0xFFFFFFFF:08X})")
    return result


class Com:
    """Something the engine gave us. Holds one reference to it."""

    __slots__ = ("pointer", "_calls")

    def __init__(self, pointer, add=False):
        self.pointer = int(pointer)
        self._calls = {}
        if add:
            self.slot(1, restype=ctypes.c_ulong)()

    def slot(self, index, *argtypes, restype=HRESULT):
        """The function at this place in the object's table, ready to be called."""
        key = (index, argtypes)
        call = self._calls.get(key)
        if call is None:
            table = c_void_p.from_address(self.pointer).value
            address = c_void_p.from_address(table + index * ctypes.sizeof(c_void_p)).value
            function = ctypes.WINFUNCTYPE(restype, c_void_p, *argtypes)(address)
            pointer = self.pointer
            call = self._calls[key] = lambda *args: function(pointer, *args)
        return call

    def cast(self, guid):
        """The same thing seen through another interface, or None if it does not have that one."""
        out = c_void_p()
        result = self.slot(0, POINTER(GUID), POINTER(c_void_p))(byref(GUID.of(guid)), byref(out))
        return Com(out.value) if result == S_OK and out.value else None

    def release(self):
        if self.pointer:
            self.slot(2, restype=ctypes.c_ulong)()
            self.pointer = 0


def take_text(pointer):
    """A text the engine allocated: read it and give the memory back."""
    if not pointer:
        return ""
    text = ctypes.wstring_at(pointer)
    ole32.CoTaskMemFree(pointer)
    return text


def give_text(text):
    data = ctypes.create_unicode_buffer(text)
    size = ctypes.sizeof(data)
    pointer = ole32.CoTaskMemAlloc(size)
    ctypes.memmove(pointer, data, size)
    return pointer


_IUNKNOWN = "00000000-0000-0000-c000-000000000046"
_alive = {}  # our objects, for as long as the engine holds them


class Mine:
    """An object of ours that the engine calls. `faces` maps interface ids to their methods."""

    def __init__(self, faces):
        self._count = 1
        self._keep = []
        self._faces = {}
        first = None
        for guid, methods in faces.items():
            functions = [
                ctypes.WINFUNCTYPE(HRESULT, c_void_p, POINTER(GUID), POINTER(c_void_p))(self._query),
                ctypes.WINFUNCTYPE(ctypes.c_ulong, c_void_p)(self._add),
                ctypes.WINFUNCTYPE(ctypes.c_ulong, c_void_p)(self._release),
            ]
            for argtypes, method in methods:
                functions.append(ctypes.WINFUNCTYPE(HRESULT, c_void_p, *argtypes)(self._guard(method)))
            table = (c_void_p * len(functions))(*[ctypes.cast(f, c_void_p).value for f in functions])
            head = (c_void_p * 1)(ctypes.addressof(table))
            self._keep += [functions, table, head]
            address = ctypes.addressof(head)
            self._faces[bytes(GUID.of(guid))] = address
            first = first or address
        self._faces[bytes(GUID.of(_IUNKNOWN))] = first
        self.pointer = first
        _alive[first] = self

    @staticmethod
    def _guard(method):
        def call(_this, *args):
            try:
                result = method(*args)
                return S_OK if result is None else result
            except Exception:  # nothing may travel through the engine
                import traceback

                traceback.print_exc()
                return -2147467259

        return call

    def _query(self, _this, guid, out):
        if not out:
            return E_POINTER
        address = self._faces.get(bytes(guid.contents))
        out[0] = address
        if not address:
            return E_NOINTERFACE
        self._count += 1
        return S_OK

    def _add(self, _this):
        self._count += 1
        return self._count

    def _release(self, _this):
        self._count -= 1
        return max(self._count, 0)


def handler(guid, argtypes, call):
    return Mine({guid: [(argtypes, call)]})


def _options(arguments, language):
    held = {"arguments": arguments, "language": language, "version": "120.0.2210.55"}

    def get(name):
        def read(out):
            out[0] = give_text(held[name])

        return ([POINTER(c_void_p)], read)

    def ignore(kind):
        return ([kind], lambda _value: None)

    def number(value):
        def read(out):
            out[0] = value

        return ([POINTER(c_int32)], read)

    return Mine({
        "2fde08a8-1e9a-4766-8c05-95a9ceb9d1c5": [
            get("arguments"), ignore(c_wchar_p), get("language"), ignore(c_wchar_p),
            get("version"), ignore(c_wchar_p), number(0), ignore(c_int32),
        ],
        # No tracking prevention: nothing is ever loaded that could track anyone.
        "0ae35d64-c47f-4464-814e-259c345d1501": [number(0), ignore(c_int32)],
    })


class Engine:
    """One page in one window.

    Everything here belongs to the thread of the window. `on_ready` is called once the engine is
    there, `on_message` with every message of the page as JSON text.
    """

    def __init__(self, hwnd, loader, data, ground, arguments="", language="en", on_ready=None, on_message=None, on_failed=None):
        self.hwnd = hwnd
        self.on_ready = on_ready
        self.on_message = on_message
        self.on_failed = on_failed
        self.environment = self.controller = self.core = self.settings = None
        self.allowed = ""
        self._ground = ground
        self._handlers = []
        # Even the very first picture has the right colour.
        os.environ["WEBVIEW2_DEFAULT_BACKGROUND_COLOR"] = "0xFF%02X%02X%02X" % ground
        dll = ctypes.WinDLL(loader)
        create = dll.CreateCoreWebView2EnvironmentWithOptions
        create.restype = HRESULT
        create.argtypes = [c_wchar_p, c_wchar_p, c_void_p, c_void_p]
        self._options = _options(arguments, language)
        done = self._own(handler("4e8a3389-c9d8-4bd2-b6b5-124fee6cc14d", [HRESULT, c_void_p], self._environment_ready))
        check(create(None, data, self._options.pointer, done.pointer), "Starting the engine")

    def _own(self, one):
        self._handlers.append(one)
        return one

    def _fail(self, result):
        if self.on_failed:
            self.on_failed(result)

    def _environment_ready(self, result, environment):
        if result < 0 or not environment:
            self._fail(result)
            return
        self.environment = Com(environment, add=True)
        done = self._own(handler("6c4819f3-c9b7-4260-8127-c9f5bde7f68c", [HRESULT, c_void_p], self._controller_ready))
        check(self.environment.slot(3, wintypes.HWND, c_void_p)(self.hwnd, done.pointer), "Opening the page")

    def _controller_ready(self, result, controller):
        if result < 0 or not controller:
            self._fail(result)
            return
        self.controller = Com(controller, add=True)
        self.color(self._ground)
        core = c_void_p()
        check(self.controller.slot(25, POINTER(c_void_p))(byref(core)), "Reading the page")
        self.core = Com(core.value)
        settings = c_void_p()
        check(self.core.slot(3, POINTER(c_void_p))(byref(settings)), "Reading the settings")
        self.settings = Com(settings.value)
        self._set_up()
        if self.on_ready:
            self.on_ready()

    def _set_up(self):
        base = self.settings
        # Everything that would show that there is a browser below: off.
        for index, value in ((10, 0), (12, 0), (14, 0), (16, 0), (18, 0), (20, 0)):
            base.slot(index, c_int32)(value)  # status bar, tools, context menu, host objects, zoom, error page
        for guid, places in (
            ("fdb5ab74-af33-4854-84f0-0a631deb5eba", ((24, 0),)),  # keys like F5 and Ctrl+P
            ("cb56846c-4168-4d53-b04f-03b6d6796ff2", ((26, 0), (28, 0))),  # saving passwords and forms
            ("183e7052-1d03-43a0-ab99-98e043b66b39", ((30, 0),)),  # zooming with two fingers
            ("11cb3acd-9bc8-43b8-83bf-f40753714f87", ((32, 0),)),  # swiping back
            ("9e6b0e8f-86ad-4e81-8147-a9b5edb68650", ((36, 0),)),  # asking Microsoft about each page
            ("0528a73b-e92d-49f4-927a-e547dddaa37d", ((38, 1),)),  # parts of the page that move the window
        ):
            face = base.cast(guid)
            if face:
                for index, value in places:
                    face.slot(index, c_int32)(value)
        token = ctypes.c_int64()
        core = self.core
        message = self._own(handler("57213f19-00e6-49fa-8e07-898ea01ecbd2", [c_void_p, c_void_p], self._message))
        core.slot(34, c_void_p, c_void_p)(message.pointer, byref(token))
        leaving = self._own(handler("9adbe429-f36d-432b-9ddc-f8881fbd76e3", [c_void_p, c_void_p], self._leaving))
        core.slot(7, c_void_p, c_void_p)(leaving.pointer, byref(token))
        window = self._own(handler("d4c185fe-c81c-4989-97af-2d3fa7ab5651", [c_void_p, c_void_p], self._new_window))
        core.slot(44, c_void_p, c_void_p)(window.pointer, byref(token))
        crash = self._own(handler("79e0aea4-990b-42d9-aa1d-0fcc2e5bc7f1", [c_void_p, c_void_p], self._crash))
        core.slot(25, c_void_p, c_void_p)(crash.pointer, byref(token))

    # What the engine tells us

    def _message(self, _sender, args):
        text = c_void_p()
        Com(args).slot(4, POINTER(c_void_p))(byref(text))
        if self.on_message:
            self.on_message(take_text(text.value))

    def _leaving(self, _sender, args):
        """The page only ever shows its own files."""
        args = Com(args)
        text = c_void_p()
        args.slot(3, POINTER(c_void_p))(byref(text))
        if not take_text(text.value).startswith(self.allowed):
            args.slot(8, c_int32)(1)

    def _new_window(self, _sender, args):
        Com(args).slot(6, c_int32)(1)

    def _crash(self, _sender, args):
        kind = c_int32()
        Com(args).slot(3, POINTER(c_int32))(byref(kind))
        if kind.value == 1:  # the page itself ended: start it again
            self.reload()
        elif kind.value == 0:
            self._fail(-1)

    # What we tell the engine

    def color(self, rgb):
        face = self.controller and self.controller.cast("c979903e-d4ca-4228-92eb-47ee3fa96eab")
        if face:
            face.slot(27, Color)(Color(255, *rgb))
            face.release()

    def serve(self, host, folder):
        """Files in this folder are at https://host/…, without any server."""
        face = self.core.cast("a0d6df20-3b92-416d-aa0c-437a9c727857")
        if not face:
            raise Failed("This version of WebView2 is too old")
        check(face.slot(71, c_wchar_p, c_wchar_p, c_int32)(host, folder, 1), "Finding the files")
        self.allowed = f"https://{host}/"

    def before_page(self, script):
        nothing = self._own(handler("b99369f3-9b11-47b5-bc6f-8e7895fcea17", [HRESULT, c_wchar_p], lambda *_: None))
        self.core.slot(27, c_wchar_p, c_void_p)(script, nothing.pointer)

    def go(self, address):
        check(self.core.slot(5, c_wchar_p)(address), "Opening the page")

    def reload(self):
        self.core.slot(31)()

    def send(self, text):
        self.core.slot(32, c_wchar_p)(text)

    def place(self, left, top, right, bottom):
        if self.controller:
            self.controller.slot(6, wintypes.RECT)(wintypes.RECT(left, top, right, bottom))

    def visible(self, yes):
        if self.controller:
            self.controller.slot(4, c_int32)(1 if yes else 0)

    def moved(self):
        if self.controller:
            self.controller.slot(23)()

    def focus(self):
        if self.controller:
            self.controller.slot(12, c_int32)(0)

    def drops(self, yes):
        face = self.controller.cast("97d418d5-a426-4e49-a151-e1a10f327d9e")
        if face:
            face.slot(37, c_int32)(1 if yes else 0)

    def ask(self, method, parameters, done):
        """A command of the engine's own protocol. `done(ok, json)` gets the answer."""
        def answer(result, text):
            self._handlers.remove(one)
            done(result >= 0, text or "")

        one = self._own(handler("5c4889f0-5ef6-4c5a-952c-d8f1b92d0574", [HRESULT, c_wchar_p], answer))
        check(self.core.slot(36, c_wchar_p, c_wchar_p, c_void_p)(method, parameters, one.pointer), method)

    def close(self):
        if self.controller:
            self.controller.slot(24)()
            self.controller = None

