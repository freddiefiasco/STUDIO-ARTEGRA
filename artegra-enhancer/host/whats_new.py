"""What's new, once after an update ("After an update | one What's new card once").

The state folder keeps the version that last opened it (preferences.ini, host/host_prefs.py). What's new is due when
this version differs from the one kept, until the window says the card was seen. With nothing kept:
- a state folder the engine has run in before (its service.json, settings.json or jobs) is an update from a version
  that kept no record (the Beta), so What's new is due;
- otherwise it is a first run, which shows nothing and keeps this version.
Kept per state folder, so a demo never marks production's as seen. The window (Main.qml) opens its What's new card when
hostBridge.whatsNewDue is true and calls hostBridge.whatsNewSeen() when the card closes.
host/app.py asks only after the registry's preferences have moved into
preferences.ini (migrate_tab_preferences moves them only into a file that does not exist yet).
"""
from __future__ import annotations

from pathlib import Path

from host import host_prefs

KEY = "lastVersion"
PRIOR = ("service.json", "settings.json", "jobs")       # what the engine leaves in a state folder it has run in


def seen(state: Path, version: str) -> None:
    """Keep that this version has opened this state folder (and its What's new, if any, was seen)."""
    host_prefs.write(state, KEY, str(version))


def due(state: Path, version: str) -> bool:
    before = host_prefs.read(state, KEY)
    if before is not None:
        return before != str(version)
    if any((Path(state) / name).exists() for name in PRIOR):
        return True                                      # an update from a version that kept no record
    try:
        seen(state, version)
    except OSError:
        pass                                             # unkept: the next start is a first run again, which shows nothing
    return False
