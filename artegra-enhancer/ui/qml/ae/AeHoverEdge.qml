import QtQuick
import QtQuick.Window

// Hover in a contrast theme: the control keeps its resting face and draws a 2 px outline in the system
// highlight colour inside its edge, as Windows' own controls do, so a hovered control never looks like the chosen one
// (which takes the highlight fill). Nothing is drawn in the designed scheme, where hover is one tone step (Ae.hoverOver).
Item {
    id: he
    property bool shown: false
    property real radius: Ae.rControl
    readonly property real dpr: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
    anchors.fill: parent
    visible: Ae.contrastTheme && shown
    z: 40
    Accessible.ignored: true
    Rectangle {
        objectName: "aePart"
        property string partName: "hover edge (contrast theme)"
        // drawn inside the control's edge, it is read against the face it outlines, not a neighbour's rule line
        readonly property string partAgainst: "inside"
        anchors.fill: parent
        color: "transparent"
        radius: he.radius
        antialiasing: he.radius > 0
        border.width: Ae.devPx("bar", he.dpr) / he.dpr
        border.color: Ae.hoverEdge
    }
}
