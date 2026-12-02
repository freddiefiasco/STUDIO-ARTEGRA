"""Where the first window opens: its frame inside the screen's own work area.

Main.qml sizes the window's client area (at most 1440 x 900, never past the desktop's available size). The native title
bar and the borders are added outside it, so a client area as tall as the work area put the window's foot,
the panel's commit band among it, under the taskbar at 1280 x 800, and at 1080p at 125 % and 150 %. One pure rule, so it
is tested without a window: a frame that fits is moved inside the work area when it is not; one that does not fit
opens maximised.
"""
from __future__ import annotations

# Windows 11's frame at 100 %, in device-independent px: the title bar and the borders (with their resize margins). Used
# when the frame is not known yet (no top margin), so a client area as tall as the work area is never taken to fit.
ASSUMED_FRAME = (8, 31, 8, 8)


def place(client, margins, work):
    """client: (x, y, w, h) of the area inside the frame; margins: (left, top, right, bottom) of the frame; work: (x, y, w,
    h) of the screen's available area, all in the same (device-independent) pixels. Returns ("keep",), ("move", x, y) with
    the client area's new top-left, or ("maximize",)."""
    cx, cy, cw, ch = client
    left, top, right, bottom = margins if margins and margins[1] > 0 else ASSUMED_FRAME
    wx, wy, ww, wh = work
    fw, fh = cw + left + right, ch + top + bottom
    if fw > ww or fh > wh:
        return ("maximize",)
    fx = min(max(cx - left, wx), wx + ww - fw)
    fy = min(max(cy - top, wy), wy + wh - fh)
    if (fx, fy) == (cx - left, cy - top):
        return ("keep",)
    return ("move", fx + left, fy + top)
