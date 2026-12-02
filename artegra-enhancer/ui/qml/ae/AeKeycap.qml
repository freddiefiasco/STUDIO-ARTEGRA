import QtQuick

// Keycap: a small canvas well with the key in 12 px text2, 20 tall, 4 px corners, used in the Shortcuts
// page, tooltips and setup. Keys are written as Windows names them ("Ctrl", "Shift", "Enter"), one cap per key.
AeControl {
    id: kc
    property string key: ""
    activeFocusOnTab: false
    keyActivates: false
    implicitWidth: Math.max(20, word.implicitWidth + 12)
    implicitHeight: Ae.hKeycap
    width: implicitWidth
    height: implicitHeight
    Accessible.role: Accessible.StaticText
    a11yName: key
    Rectangle { anchors.fill: parent; radius: Ae.rControl; antialiasing: true; color: Ae.canvas }
    AeText {
        id: word
        anchors.centerIn: parent
        role: "meta"
        text: kc.key
        color: Ae.ink(kc.disabled ? "text4" : "text2", Ae.canvas)
        elide: Text.ElideNone
    }
}
