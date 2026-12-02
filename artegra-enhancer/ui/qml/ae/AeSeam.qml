import QtQuick
import QtQuick.Window

// Split seam: a 2 device px accent line the full height of the picture, with a grip at its middle: a square
// accent block in the brandmark's unit with two onAccent bars (the stock pill-shaped grip came from a kit). Grab it anywhere along its height, or focus it and move it with the
// arrow keys (Shift for 10 %). Hover and drag brighten the grip. Not used: disabled, chosen, busy, error.
AeControl {
    id: seam
    property real position: 0.5   // 0..1 across the picture
    readonly property real dpr: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
    readonly property real lineW: Ae.devPx("bar", dpr) / dpr
    signal moved(real position)
    keyActivates: false
    implicitWidth: 16
    implicitHeight: 200
    Accessible.role: Accessible.Slider
    a11yName: "Split position, " + Math.round(position * 100) + " %"
    Keys.onLeftPressed: (e) => { position = Math.max(0, position - (e.modifiers & Qt.ShiftModifier ? 0.1 : 0.01)); moved(position) }
    Keys.onRightPressed: (e) => { position = Math.min(1, position + (e.modifiers & Qt.ShiftModifier ? 0.1 : 0.01)); moved(position) }
    Rectangle { x: (seam.width - seam.lineW) / 2; width: seam.lineW; height: seam.height; color: Ae.accent }
    Rectangle {
        id: grip
        x: (seam.width - width) / 2
        y: (seam.height - height) / 2
        width: 16
        height: 16
        color: seam.down ? Ae.accentPressed : Ae.accent
        Row {
            anchors.centerIn: parent
            spacing: 3
            Repeater {
                model: 2
                Rectangle { width: Ae.devPx("line", seam.dpr) / seam.dpr; height: 8; color: Ae.ink("onAccent", seam.down ? Ae.accentPressed : Ae.accent) }
            }
        }
    }
    // the grip sits on the picture, so its ring carries the halo that holds it on light and dark pixels (P2; v6 census)
    AeFocusRing { target: grip; shown: seam.kbFocus; halo: true }
}
