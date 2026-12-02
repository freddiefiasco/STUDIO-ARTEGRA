"""Keyboard mode for the v6 interface (ui/qml/ae): the focus ring shows for keyboard focus only (WCAG 2.4.7).

Qt Quick consumes Tab inside the focused item while it moves focus, so no QML item can see it reliably. The host
installs one application event filter instead: a key press of Tab, Shift+Tab, an arrow, Home, End, Page Up or Down, F6,
Alt or F10 turns keyboard mode on, and any pointer press turns it off. The filter only records the mode. It never
accepts, consumes or redirects an event, and it never moves focus, so it is safe that Qt shows it the same key press
once per receiver as the event propagates. QML reads the mode through the context property ``aeKeyboard``
(``Ae.keyboardMode``); there is one source of truth.
"""
from __future__ import annotations

from PySide6.QtCore import Property, QEvent, QObject, Qt, Signal, Slot


def _code(key) -> int:
    return int(key.value) if hasattr(key, "value") else int(key)


NAVIGATION_KEYS = frozenset(_code(k) for k in (
    Qt.Key.Key_Tab, Qt.Key.Key_Backtab, Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down,
    Qt.Key.Key_Home, Qt.Key.Key_End, Qt.Key.Key_PageUp, Qt.Key.Key_PageDown, Qt.Key.Key_F6, Qt.Key.Key_Alt,
    Qt.Key.Key_F10))
POINTER_EVENTS = frozenset((QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick, QEvent.Type.TouchBegin,
                            QEvent.Type.TabletPress))


class KeyboardMode(QObject):
    """Records whether the last input was a navigation key (True) or a pointer press (False)."""

    changed = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._on = False

    def _get(self) -> bool:
        return self._on

    def _set(self, on: bool) -> None:
        on = bool(on)
        if on != self._on:
            self._on = on
            self.changed.emit()

    keyboardMode = Property(bool, _get, _set, notify=changed)

    @Slot(bool)
    def setKeyboardMode(self, on: bool) -> None:  # noqa: N802 (Qt naming, called from QML)
        self._set(on)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 (Qt override)
        kind = event.type()
        if kind == QEvent.Type.KeyPress and _code(event.key()) in NAVIGATION_KEYS:
            self._set(True)
        elif kind in POINTER_EVENTS:
            self._set(False)
        return False


def install(app, context) -> KeyboardMode:
    """Install the filter on the application and hand it to QML as ``aeKeyboard``. Returns the recorder."""
    mode = KeyboardMode(app)
    app.installEventFilter(mode)
    context.setContextProperty("aeKeyboard", mode)
    return mode
