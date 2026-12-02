import QtQuick
import QtQuick.Window
import "../ae"

// One row of the Preferences page tree: the page's name in 13 px; hover takes a body; the chosen page is
// raised with the 2 px accent bar at its left edge (one of the three places it is allowed). Up and Down move between
// pages; the tree is one Tab stop.
AeControl {
    id: row
    property string text: ""
    readonly property real dpr: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
    readonly property color surface: chosen ? Ae.raised : (down ? Ae.raisedPressed : (hovered ? Ae.floatHover : Ae.float))
    width: Ae.prefsTree
    height: Ae.hControl
    a11yName: text
    Accessible.role: Accessible.PageTab
    Accessible.selected: chosen
    Rectangle { anchors.fill: parent; radius: Ae.rControl; antialiasing: true; color: row.surface; visible: row.chosen || row.hovered || row.down }
    Rectangle { visible: row.chosen; width: Ae.devPx("bar", row.dpr) / row.dpr; height: parent.height; color: Ae.ink("accent", row.surface) }
    AeText {
        x: Ae.sp16
        anchors.verticalCenter: parent.verticalCenter
        text: row.text
        color: Ae.ink(row.chosen || row.hovered ? "text1" : "text2", row.surface)
        elide: Text.ElideNone
    }
    AeFocusRing { shown: row.kbFocus; inset: true; ground: row.surface }
}
