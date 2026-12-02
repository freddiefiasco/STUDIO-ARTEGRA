"""The tray icon while a batch finishes in the background.

The engine runs in a Windows Job owned by this host: when the host quits, the engine ends with it (host/app.py closes it
on aboutToQuit). So "Finish in the background" must not quit the host: the window hides, the host holds the
application open (``hold``), and an icon in the Windows notification area carries the batch's progress in its tooltip
("Artegra Enhancer: 4 of 12 done, about 1 h 20 min left"). Clicking the icon, or its menu's Open Artegra Enhancer, shows
the window again; Stop and close quits, which stops what is left (it carries on the next time the app opens, as the
close prompt's Stop and close says). The service sends its one notification at the end (service/lifecycle.py: the
host's process is the one that chose, so the batch stays in the background), and the window quits once the batch
ends, which frees the graphics cards. v1 closed the window, which ended the batch with it.

Where Windows has no notification area, ``available`` is False: the window still hides and the batch still finishes,
with no icon. Capture and smoke runs never show one; a demo run may set CU_TRAY_STUB=1 to stand in for the icon in a test.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Property, QObject, Signal, Slot

TITLE = "Artegra Enhancer"


def tooltip(done: int, total: int, left: str) -> str:
    """The icon's tooltip: what is done and what is left, in the window's words (Windows cuts tooltips at 127)."""
    parts = [TITLE]
    if total > 0:
        parts.append(f"{done} of {total} done")
    if left:
        parts.append(left)
    text = parts[0] + (": " + ", ".join(parts[1:]) if len(parts) > 1 else "")
    return text[:127]


class TrayBridge(QObject):
    changed = Signal()
    openRequested = Signal()
    quitRequested = Signal()

    def __init__(self, icon_path: Path, *, enabled: bool = True, stub: bool = False):
        super().__init__()
        self._icon_path = Path(icon_path)
        self._enabled = enabled
        self._stub = stub                 # a demo test's stand-in for the icon (no notification area offscreen)
        self._stub_shown = False
        self._tray = None
        self._text = TITLE

    @Property(bool, constant=True)
    def available(self):
        if self._stub:
            return True
        if not self._enabled:
            return False
        from PySide6.QtWidgets import QSystemTrayIcon
        return bool(QSystemTrayIcon.isSystemTrayAvailable())

    @Slot(bool)
    def hold(self, on):
        """Keep the application open while its window is hidden (the engine ends with the host)."""
        from PySide6.QtGui import QGuiApplication
        QGuiApplication.setQuitOnLastWindowClosed(not on)

    @Property(str, notify=changed)
    def text(self):
        return self._text

    @Property(bool, notify=changed)
    def shown(self):
        return self._stub_shown or (self._tray is not None and self._tray.isVisible())

    def _make(self):
        from PySide6.QtGui import QAction, QGuiApplication, QIcon
        from PySide6.QtWidgets import QMenu, QSystemTrayIcon
        tray = QSystemTrayIcon(QIcon(str(self._icon_path)) if self._icon_path.exists() else QGuiApplication.windowIcon())
        menu = QMenu()
        opener = QAction("Open Artegra Enhancer", menu)
        opener.triggered.connect(self.openRequested.emit)
        quitter = QAction("Stop and close", menu)
        quitter.triggered.connect(self.quitRequested.emit)
        menu.addAction(opener)
        menu.addSeparator()
        menu.addAction(quitter)
        tray.setContextMenu(menu)
        tray.activated.connect(lambda reason: self.openRequested.emit()
                               if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick) else None)
        self._menu = menu
        return tray

    @Slot(str, result=bool)
    def show(self, text):
        """Shows the icon with its tooltip; False when there is no notification area (the window then closes)."""
        if not self.available:
            return False
        if self._stub:
            self._stub_shown = True
            self.setText(text)
            return True
        if self._tray is None:
            self._tray = self._make()
        self.setText(text)
        self._tray.show()
        self.changed.emit()
        return True

    @Slot(str)
    def setText(self, text):
        self._text = str(text)[:127]
        if self._tray is not None:
            self._tray.setToolTip(self._text)
        self.changed.emit()

    @Slot()
    def hide(self):
        self._stub_shown = False
        if self._tray is not None:
            self._tray.hide()
        self.changed.emit()
