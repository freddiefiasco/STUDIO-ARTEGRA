import QtQuick

// A contrast sample the renderer measures from the PNG: the most extreme ink pixel inside target's box (less inset)
// against the ground pixel at (gx, gy) in groundItem's coordinates. need: 4.5 for text, 3 for UI parts and state cues.
Item {
    objectName: "aeSample"
    property string name: ""
    property string kind: "text"
    property Item target: parent
    property Item groundItem: null
    property real gx: 1
    property real gy: 1
    property real inset: 0
    property real rx: 0           // optional region inside target (rw > 0): the ink is searched there only
    property real ry: 0
    property real rw: 0
    property real rh: 0
    property real need: kind === "text" ? 4.5 : 3
    property string inkHex: ""
    property string groundHex: ""
    width: 0
    height: 0
}
