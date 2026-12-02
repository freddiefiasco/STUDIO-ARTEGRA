"""Windows settings the interface follows (v6 design system, motion).

Reduce motion follows Windows' "Animation effects" (SPI_GETCLIENTAREAANIMATION). Tests and captures never change a
Windows setting: in demo and smoke runs only, the environment variable AE_REDUCE_MOTION ("1" or "0") stands in for it. A production run ignores the variable.
"""
from __future__ import annotations

import os

SPI_GETCLIENTAREAANIMATION = 0x1042


def client_area_animation() -> bool | None:
    """Windows' Animation effects: True when on, False when off, None when it cannot be read (not Windows)."""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes

    value = wintypes.BOOL(1)
    if not ctypes.windll.user32.SystemParametersInfoW(SPI_GETCLIENTAREAANIMATION, 0, ctypes.byref(value), 0):
        return None
    return bool(value.value)


def reduce_motion(allow_injection: bool = False, environ=None) -> bool:
    """True when the interface should reduce motion."""
    environ = os.environ if environ is None else environ
    if allow_injection and environ.get("AE_REDUCE_MOTION") in ("0", "1"):
        return environ["AE_REDUCE_MOTION"] == "1"
    animation = client_area_animation()
    return animation is False
