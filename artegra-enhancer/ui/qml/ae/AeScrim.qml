import QtQuick

// The scrim under a modal dialog: black at 60 %, over the whole window. It takes every pointer event, so
// nothing behind a dialog can be clicked, scrolled or hovered; the window behind is also disabled by the screen.
Rectangle {
    color: Ae.scrim
    Accessible.ignored: true
    MouseArea { anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.AllButtons; onWheel: (w) => w.accepted = true }
}
