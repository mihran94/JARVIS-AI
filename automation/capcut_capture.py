"""Read a bounded visible desktop rectangle without Qt GUI-thread dispatch."""
import ctypes
from ctypes import wintypes
import sys


def visible_pixels(geometry):
    left, top, width, height = geometry
    if (any(type(v) is not int for v in geometry) or min(left, top) < 0
            or not 1 <= width <= 8192 or not 1 <= height <= 8192
            or width * height > 20_000_000):
        raise ValueError('The CapCut capture rectangle is invalid.')
    if sys.platform != 'win32':
        raise RuntimeError('CapCut capture requires Windows.')
    user, gdi = ctypes.windll.user32, ctypes.windll.gdi32
    if left + width > user.GetSystemMetrics(0) or top + height > user.GetSystemMetrics(1):
        raise ValueError('Keep the entire CapCut editor on the primary display.')

    class Header(ctypes.Structure):
        _fields_ = [('size', wintypes.DWORD), ('width', wintypes.LONG), ('height', wintypes.LONG),
                    ('planes', wintypes.WORD), ('bit_count', wintypes.WORD),
                    ('compression', wintypes.DWORD), ('image_size', wintypes.DWORD),
                    ('xppm', wintypes.LONG), ('yppm', wintypes.LONG),
                    ('used', wintypes.DWORD), ('important', wintypes.DWORD)]
    class Info(ctypes.Structure):
        _fields_ = [('header', Header), ('colors', wintypes.DWORD * 1)]

    user.GetDC.argtypes, user.GetDC.restype = [wintypes.HWND], wintypes.HDC
    user.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    gdi.CreateCompatibleDC.argtypes, gdi.CreateCompatibleDC.restype = [wintypes.HDC], wintypes.HDC
    gdi.CreateDIBSection.argtypes = [wintypes.HDC, ctypes.POINTER(Info), wintypes.UINT,
                                    ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD]
    gdi.CreateDIBSection.restype = wintypes.HBITMAP
    gdi.SelectObject.argtypes, gdi.SelectObject.restype = [wintypes.HDC, wintypes.HANDLE], wintypes.HANDLE
    gdi.BitBlt.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                          wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.DWORD]
    gdi.BitBlt.restype = wintypes.BOOL
    gdi.DeleteObject.argtypes = [wintypes.HANDLE]
    gdi.DeleteDC.argtypes = [wintypes.HDC]
    desktop = user.GetDC(None)
    memory = bitmap = previous = None
    try:
        if not desktop:
            raise RuntimeError('Windows did not provide the visible display.')
        memory = gdi.CreateCompatibleDC(desktop)
        info, bits = Info(), ctypes.c_void_p()
        info.header = Header(ctypes.sizeof(Header), width, -height, 1, 32, 0,
                             width * height * 4, 0, 0, 0, 0)
        bitmap = gdi.CreateDIBSection(desktop, ctypes.byref(info), 0, ctypes.byref(bits), None, 0)
        if not memory or not bitmap or not bits.value:
            raise RuntimeError('Windows could not allocate the bounded CapCut frame.')
        previous = gdi.SelectObject(memory, bitmap)
        if not previous or previous == ctypes.c_void_p(-1).value:
            raise RuntimeError('Windows could not select the CapCut frame.')
        if not gdi.BitBlt(memory, 0, 0, width, height, desktop, left, top, 0x40CC0020):
            raise RuntimeError('Windows did not capture the visible CapCut rectangle.')
        return ctypes.string_at(bits.value, width * height * 4)
    finally:
        if previous and previous != ctypes.c_void_p(-1).value:
            gdi.SelectObject(memory, previous)
        if bitmap:
            gdi.DeleteObject(bitmap)
        if memory:
            gdi.DeleteDC(memory)
        if desktop:
            user.ReleaseDC(None, desktop)
