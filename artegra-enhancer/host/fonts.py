"""The bundled UI face, registered from bytes (v6 design system, type).

Instrument Sans is the one UI face, bundled at Regular (400), Medium (500) and SemiBold (600) under the SIL OFL 1.1
(ui/qml/creative/fonts/OFL-InstrumentSans.txt). Each file is registered from its bytes, because Qt's file font loader
can lose Unicode characters in an install path. The family name each file registers under is kept and handed to QML,
so every type role resolves by the name its own file loaded with, never by asking for "Instrument Sans" plus a weight:
on Windows the Medium file can register under its legacy family "Instrument Sans Medium", and asking for the typographic
family at 500 then draws Regular.
"""
from __future__ import annotations

from pathlib import Path

FACES = (
    (400, "InstrumentSans-Regular.ttf"),
    (500, "InstrumentSans-Medium.ttf"),
    (600, "InstrumentSans-SemiBold.ttf"),
)


def register(font_dir: Path) -> dict:
    """Register the three faces and return {"400": {"family", "style"}, ...} for QML (context property aeFontFamilies)."""
    from PySide6.QtGui import QFontDatabase

    loaded = {}
    for weight, name in FACES:
        data = (Path(font_dir) / name).read_bytes()
        font_id = QFontDatabase.addApplicationFontFromData(data)
        families = QFontDatabase.applicationFontFamilies(font_id) if font_id >= 0 else []
        if not families:
            raise RuntimeError(f"A bundled application font could not be loaded: {name}.")
        family = families[0]
        styles = QFontDatabase.styles(family)
        wanted = {400: "Regular", 500: "Medium", 600: "SemiBold"}[weight]
        style = wanted if wanted in styles else (styles[0] if len(styles) == 1 else wanted)
        loaded[str(weight)] = {"family": family, "style": style}
    return loaded
