"""Find the usable rectangle of one monitor in Tk window coordinates."""

from __future__ import annotations

import ctypes as ct
import sys
import tkinter as tk
from typing import NamedTuple


class Area(NamedTuple):
    """Work area in the coordinate space used by Tk geometry."""

    x: int
    y: int
    width: int
    height: int


def work_area(root: tk.Tk) -> Area:
    """Use the pointer's monitor, or the active application screen on macOS."""
    if sys.platform == "win32":
        from ctypes import wintypes

        class MonitorInfo(ct.Structure):
            _fields_ = [
                ("size", wintypes.DWORD),
                ("monitor", wintypes.RECT),
                ("work", wintypes.RECT),
                ("flags", wintypes.DWORD),
            ]

        user = ct.WinDLL("user32", use_last_error=True)
        user.MonitorFromPoint.restype = wintypes.HANDLE
        point = wintypes.POINT(*root.winfo_pointerxy())
        monitor = user.MonitorFromPoint(point, 2)  # MONITOR_DEFAULTTONEAREST
        info = MonitorInfo(ct.sizeof(MonitorInfo))
        if not user.GetMonitorInfoW(wintypes.HANDLE(monitor), ct.byref(info)):
            raise ct.WinError(ct.get_last_error())
        work = info.work
        return Area(work.left, work.top, work.right - work.left, work.bottom - work.top)

    screen = Area(0, 0, root.winfo_screenwidth(), root.winfo_screenheight())
    system = root.tk.call("tk", "windowingsystem")
    if system == "aqua":
        return _visible_frame(screen.height)
    if system == "x11" and sys.platform.startswith("linux"):
        return _x11_area(screen, root.winfo_pointerxy())
    return screen


def _visible_frame(primary_height: int) -> Area:
    """AppKit reports points from the lower left of the primary display."""
    import platform

    class Rect(ct.Structure):
        _fields_ = [(name, ct.c_double) for name in ("x", "y", "width", "height")]

    objc = ct.CDLL("/usr/lib/libobjc.A.dylib")
    objc.objc_getClass.restype = ct.c_void_p
    objc.sel_registerName.restype = ct.c_void_p
    send = ct.CFUNCTYPE(ct.c_void_p, ct.c_void_p, ct.c_void_p)(("objc_msgSend", objc))
    screen = send(objc.objc_getClass(b"NSScreen"), objc.sel_registerName(b"mainScreen"))
    # Intel uses the separate struct-return entry point for an NSRect.
    symbol = "objc_msgSend_stret" if platform.machine() == "x86_64" else "objc_msgSend"
    frame = ct.CFUNCTYPE(Rect, ct.c_void_p, ct.c_void_p)((symbol, objc))
    rect = frame(screen, objc.sel_registerName(b"visibleFrame"))
    return Area(
        round(rect.x),
        round(primary_height - rect.y - rect.height),
        round(rect.width),
        round(rect.height),
    )


def _x11_area(screen: Area, pointer: tuple[int, int]) -> Area:
    """Intersect the virtual desktop's work area with the selected X11 output."""
    try:
        x11 = ct.CDLL("libX11.so.6")
    except OSError:
        # Standalone Python can bundle X11 even on a system without libX11.
        return screen
    x11.XOpenDisplay.restype = ct.c_void_p
    display = ct.c_void_p(x11.XOpenDisplay(None))
    if not display:
        return screen
    try:
        x11.XDefaultRootWindow.restype = ct.c_ulong
        window = ct.c_ulong(x11.XDefaultRootWindow(display))
        x11.XInternAtom.restype = ct.c_ulong

        def cardinals(name: bytes, offset: int, count: int) -> list[int]:
            atom = x11.XInternAtom(display, name, 1)
            if not atom:
                return []
            kind, length, remaining = ct.c_ulong(), ct.c_ulong(), ct.c_ulong()
            bits = ct.c_int()
            values = ct.POINTER(ct.c_ulong)()
            # Xlib returns format-32 CARDINAL properties as native unsigned longs.
            status = x11.XGetWindowProperty(
                display,
                window,
                ct.c_ulong(atom),
                ct.c_long(offset),
                ct.c_long(count),
                0,
                ct.c_ulong(6),  # XA_CARDINAL
                ct.byref(kind),
                ct.byref(bits),
                ct.byref(length),
                ct.byref(remaining),
                ct.byref(values),
            )
            if status or not values:
                return []
            try:
                if bits.value != 32 or length.value != count:
                    return []
                return [int(values[i]) for i in range(count)]
            finally:
                x11.XFree(values)

        monitor = _x11_monitor(display, x11, pointer, screen)
        desktop = cardinals(b"_NET_CURRENT_DESKTOP", 0, 1)
        bounds = cardinals(b"_NET_WORKAREA", 4 * (desktop[0] if desktop else 0), 4)
        if not bounds:
            return monitor
        x, y, width, height = bounds
        left = max(x, monitor.x)
        top = max(y, monitor.y)
        right = min(x + width, monitor.x + monitor.width)
        bottom = min(y + height, monitor.y + monitor.height)
        if right <= left or bottom <= top:
            return monitor
        return Area(left, top, right - left, bottom - top)
    finally:
        x11.XCloseDisplay(display)


def _x11_monitor(
    display: ct.c_void_p, x11: ct.CDLL, pointer: tuple[int, int], screen: Area
) -> Area:
    """Xinerama splits a single Tk screen across physical monitors."""

    class Output(ct.Structure):
        _fields_ = [
            ("number", ct.c_int),
            ("x", ct.c_short),
            ("y", ct.c_short),
            ("width", ct.c_short),
            ("height", ct.c_short),
        ]

    try:
        extension = ct.CDLL("libXinerama.so.1")
    except OSError:
        return screen
    extension.XineramaQueryScreens.restype = ct.POINTER(Output)
    count = ct.c_int()
    outputs = extension.XineramaQueryScreens(display, ct.byref(count))
    if not outputs:
        return screen
    x, y = pointer
    try:
        for output in outputs[: count.value]:
            if (
                output.x <= x < output.x + output.width
                and output.y <= y < output.y + output.height
            ):
                return Area(output.x, output.y, output.width, output.height)
        return screen
    finally:
        x11.XFree(outputs)
