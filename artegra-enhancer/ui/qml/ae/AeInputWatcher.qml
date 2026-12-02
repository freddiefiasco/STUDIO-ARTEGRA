import QtQuick

// Keyboard mode without the host (QML-only harnesses). The host's application key filter (host/keyboard.py) is the
// source of truth in the app: it sees Tab before Qt Quick consumes it. A QML item only sees keys that its focused
// descendants leave unaccepted, so this watcher works only as an ancestor of the content (wrap the content in it, as a
// parent, never as a sibling): arrows and the other navigation keys that a control leaves unaccepted turn keyboard mode
// on, and any pointer press turns it off. Tab and Shift+Tab are recorded by AeControl itself. It never accepts or
// grabs an event.
Item {
    Keys.priority: Keys.BeforeItem
    Keys.onPressed: (e) => {
        if (e.key === Qt.Key_Tab || e.key === Qt.Key_Backtab || e.key === Qt.Key_Left || e.key === Qt.Key_Right
                || e.key === Qt.Key_Up || e.key === Qt.Key_Down || e.key === Qt.Key_F6 || e.key === Qt.Key_Alt || e.key === Qt.Key_F10)
            Ae.noteKeyboard()
        e.accepted = false
    }
    PointHandler {
        acceptedButtons: Qt.AllButtons
        onActiveChanged: if (active) Ae.notePointer()
    }
}
