import QtQuick

// The one float shadow: 0 2 4 at 30 % and 0 12 32 at 40 % black, as stacks of expanded rounded rectangles
// whose alphas compose to the Gaussian edge profile (Ae.shadowLevels). Fill the float's box with it, under its body.
Item {
    id: sh
    property real radius: Ae.rFloat
    Accessible.ignored: true
    // Only a float that is shown builds its levels: a closed tooltip or menu holds none (a table row has several controls).
    Repeater {
        model: sh.visible && sh.width > 0 && sh.height > 0 ? Ae.shadowLevels.length : 0
        Rectangle {
            required property int index
            readonly property var lv: Ae.shadowLevels[index]
            x: -lv.e
            y: lv.dy - lv.e
            width: sh.width + 2 * lv.e
            height: sh.height + 2 * lv.e
            visible: width > 0 && height > 0
            radius: Math.max(0, sh.radius + lv.e)
            color: Qt.rgba(0, 0, 0, lv.a)
            antialiasing: true
        }
    }
}
