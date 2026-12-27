"""Windows' own dialogs for files, and the clipboard. All of it belongs to the window's thread."""
import ctypes
import os
from ctypes import byref, c_void_p, c_wchar_p, sizeof, wintypes

comdlg32 = ctypes.WinDLL("comdlg32")
user32 = ctypes.WinDLL("user32")
kernel32 = ctypes.WinDLL("kernel32")
kernel32.GlobalAlloc.restype = c_void_p
kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalLock.restype = c_void_p
kernel32.GlobalLock.argtypes = [c_void_p]
kernel32.GlobalUnlock.argtypes = [c_void_p]
kernel32.GlobalFree.argtypes = [c_void_p]
user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.SetClipboardData.argtypes = [wintypes.UINT, c_void_p]
user32.SetClipboardData.restype = c_void_p
user32.GetClipboardData.argtypes = [wintypes.UINT]
user32.GetClipboardData.restype = c_void_p


class OPENFILENAMEW(ctypes.Structure):
    _fields_ = [
        ("lStructSize", wintypes.DWORD), ("hwndOwner", wintypes.HWND), ("hInstance", wintypes.HINSTANCE),
        ("lpstrFilter", c_void_p), ("lpstrCustomFilter", c_void_p), ("nMaxCustFilter", wintypes.DWORD),
        ("nFilterIndex", wintypes.DWORD), ("lpstrFile", c_void_p), ("nMaxFile", wintypes.DWORD),
        ("lpstrFileTitle", c_void_p), ("nMaxFileTitle", wintypes.DWORD), ("lpstrInitialDir", c_wchar_p),
        ("lpstrTitle", c_wchar_p), ("Flags", wintypes.DWORD), ("nFileOffset", wintypes.WORD),
        ("nFileExtension", wintypes.WORD), ("lpstrDefExt", c_wchar_p), ("lCustData", wintypes.LPARAM),
        ("lpfnHook", c_void_p), ("lpTemplateName", c_wchar_p), ("pvReserved", c_void_p),
        ("dwReserved", wintypes.DWORD), ("FlagsEx", wintypes.DWORD),
    ]


def _ask(hwnd, save, title, name, kinds, folder):
    told = os.environ.get("ENHANCED_DIALOG")  # for the tests: the answer, without a dialog
    if told is not None or not hwnd:  # and without a window there is nothing a dialog could belong to
        return told or None
    names = ctypes.create_unicode_buffer(32768)
    names.value = name or ""
    choice = ctypes.create_unicode_buffer("".join(f"{label}\0{pattern}\0" for label, pattern in kinds) + "\0")
    data = OPENFILENAMEW(lStructSize=sizeof(OPENFILENAMEW), hwndOwner=hwnd, nFilterIndex=1, nMaxFile=32768)
    data.lpstrFilter = ctypes.addressof(choice)
    data.lpstrFile = ctypes.addressof(names)
    data.lpstrTitle = title
    data.lpstrInitialDir = folder
    first = kinds[0][1].split(";")[0].rpartition(".")[2] if kinds else ""
    data.lpstrDefExt = first if first.isalnum() else None
    # The new look, keep the folder the app runs in, only paths that exist, no "read only" box.
    data.Flags = 0x80000 | 0x8 | 0x800 | 0x4 | 0x800000 | (0x2 if save else 0x1000)
    ask = comdlg32.GetSaveFileNameW if save else comdlg32.GetOpenFileNameW
    return names.value if ask(byref(data)) else None


def ask_save(hwnd, title, name, kinds, folder=None):
    return _ask(hwnd, True, title, name, kinds, folder)


def ask_open(hwnd, title, kinds, folder=None):
    return _ask(hwnd, False, title, "", kinds, folder)


def open_file(path, folder=False):
    """Opens a file the app has just written, or shows it in its folder."""
    if not path or not os.path.exists(path):
        return
    if folder:
        import subprocess

        subprocess.Popen(f'explorer /select,"{os.path.normpath(path)}"')
    else:
        os.startfile(path)


def copy(hwnd, text):
    data = ctypes.create_unicode_buffer(text.replace("\r\n", "\n").replace("\n", "\r\n"))
    size = sizeof(data)
    for _ in range(10):  # another program may be holding it for a moment
        if user32.OpenClipboard(hwnd):
            break
        kernel32.Sleep(10)
    else:
        return False
    try:
        user32.EmptyClipboard()
        handle = kernel32.GlobalAlloc(0x2, size)
        place = kernel32.GlobalLock(handle)
        ctypes.memmove(place, data, size)
        kernel32.GlobalUnlock(handle)
        if not user32.SetClipboardData(13, handle):
            kernel32.GlobalFree(handle)
            return False
        return True
    finally:
        user32.CloseClipboard()


def paste(hwnd):
    if not user32.OpenClipboard(hwnd):
        return ""
    try:
        handle = user32.GetClipboardData(13)
        if not handle:
            return ""
        place = kernel32.GlobalLock(handle)
        try:
            return ctypes.wstring_at(place).replace("\r\n", "\n")
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def say(title, text):
    """For the one case in which there is no page to say it on."""
    user32.MessageBoxW(None, text, title, 0x10)
