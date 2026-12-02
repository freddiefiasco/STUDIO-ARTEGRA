"""The host's own remembered values, in the state folder's preferences.ini (group "host").

The window's choices live in the same file (Prefs.qml, group "v6"), so a demo, a test or a capture never writes
production's, and the uninstaller's "remove my settings" removes them with it (host/uninstall_cleanup.py owns
preferences.ini): the host adds no file of its own to a state folder.
"""
from __future__ import annotations

from pathlib import Path

FILE = "preferences.ini"
GROUP = "host"


def _settings(state: Path):
    from PySide6.QtCore import QSettings
    return QSettings(str(Path(state) / FILE), QSettings.Format.IniFormat)


def read(state: Path, key: str):
    """The value kept for key, or None (nothing kept, or a file that can't be read)."""
    if not (Path(state) / FILE).is_file():
        return None
    value = _settings(state).value(f"{GROUP}/{key}")
    return None if value in (None, "") else str(value)


def write(state: Path, key: str, value: str) -> None:
    """Keep value for key; OSError when the file could not be written."""
    Path(state).mkdir(parents=True, exist_ok=True)
    s = _settings(state)
    s.setValue(f"{GROUP}/{key}", str(value))
    s.sync()
    from PySide6.QtCore import QSettings
    if s.status() != QSettings.Status.NoError:
        raise OSError(f"{FILE} could not be written")
