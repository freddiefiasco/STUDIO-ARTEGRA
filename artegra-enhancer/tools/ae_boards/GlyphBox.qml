import QtQuick
import "../../ui/qml/ae"

// One glyph at true size on its ground, registered for the renderer's pixel checks (background or ink only; the
// mirrored-diff check when symmetric is set) and for the enlarged sheet with the device-pixel grid.
Rectangle {
    id: box
    property string glyph: ""
    property color ink: Ae.text3
    property string symmetric: ""   // h: mirrors left to right; v: top to bottom
    property int size: Ae.icon
    readonly property string inkHex: hex(ink)
    readonly property string groundHex: hex(color)
    function hex(c) {
        function h2(v) { var s = Math.round(v * 255).toString(16).toUpperCase(); return s.length < 2 ? "0" + s : s }
        return "#" + h2(c.r) + h2(c.g) + h2(c.b)
    }
    width: size + 8
    height: size + 8
    color: Ae.panel
    Item {
        objectName: "aeGlyphBox"
        property string glyph: box.glyph
        property string inkHex: box.inkHex
        property string groundHex: box.groundHex
        property string symmetric: box.symmetric
        x: 4
        y: 4
        width: box.size
        height: box.size
        AeIcon { iconName: box.glyph; color: box.ink; iconSize: box.size }
    }
}
