import QtQuick
import QtQuick.Window

// The surface of a floating thing (menu, tooltip, toast, dialog): float body, 1 px floatEdge, 8 px corners, one
// shadow. It is only the surface: fill the float's box with it and put the content beside it, on top.
// A contrast theme draws no shadow, as Windows draws none there; the 2 px window-text edge carries the float.
Item {
    id: f
    objectName: "aeFloat"
    property color color: Ae.float
    property bool shadow: true
    property real radius: Ae.rFloat
    readonly property real dpr: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
    readonly property real edge: Ae.devPx("line", dpr) / dpr
    Accessible.ignored: true
    AeShadow { anchors.fill: parent; radius: f.radius; visible: f.shadow && !Ae.contrastTheme }
    Rectangle {
        anchors.fill: parent
        radius: f.radius
        color: f.color
        border.width: f.edge
        border.color: Ae.floatEdge
        antialiasing: true
    }
}
