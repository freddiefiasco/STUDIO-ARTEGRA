import QtQuick
import QtQuick.Window

// The keyboard focus ring: 2 px accent, 2 px outside the control, keyboard focus only. Inside full-width
// rows (inset) it sits 2 px inside instead. On an accent body (the commit band) the ring is drawn in onAccent, inset.
// Thickness follows the device-pixel table (2, 3, 3, 3, 4 device px at 100 to 200 %), so it never blurs. An inset ring
// takes its tone from the body it sits on (Ae.ink("accent", ground)): accent, onAccent on the white, highlightText on a
// highlight in a contrast theme.
// halo: a ring drawn straight on a picture (a viewer pane) gets a 1 device px canvas line on each side, so it holds on
// a light sky or a white wall as well as on a dark render: the ring against the canvas line is 14.55:1.
Item {
    id: ring
    property Item target: parent
    property bool shown: false
    property bool inset: false
    property bool onAccent: false
    property color ground: Ae.panel
    property real targetRadius: Ae.rControl
    property bool halo: false
    // v6: a table row's ring. maxGapDev caps the inset gap so the ring never covers the row's
    // thumbnail (at 125 % the 3 device px gap took the thumbnail's top pixel); openBottom leaves the ring's foot open,
    // its sides running to the row's foot, where a running row's progress bar is the fourth side (square rings only)
    property int maxGapDev: -1
    property bool openBottom: false
    readonly property real dpr: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
    readonly property int thick: Ae.devPx("ring", dpr)
    readonly property int gapDev: maxGapDev >= 0 ? Math.min(maxGapDev, Math.max(1, Math.round(2 * dpr))) : Math.max(1, Math.round(2 * dpr))
    readonly property int offsetDev: inset ? gapDev : -(gapDev + thick)
    readonly property bool open: openBottom && targetRadius <= 0
    // the ring is drawn on whole device pixels wherever its control sits. At 125 % a control at a
    // logical position off the 4 px grid lands between device pixels, and v6 drew one ring 4, 3 and 2 device px wide
    // on its sides. snap holds the offset to the nearest device pixel and the ring's size in device px, from the ring's
    // place in the window; it is worked out again when the ring shows, moves or resizes, and on Ae.layoutTick (which
    // a scrolling list or the board renderer bumps)
    property var snap: ({ dx: 0, dy: 0, w: Math.round(width * dpr), h: Math.round(height * dpr) })
    function resnap() { snap = visible ? Ae.deviceSnap(ring, dpr) : { dx: 0, dy: 0, w: Math.round(width * dpr), h: Math.round(height * dpr) } }
    onVisibleChanged: Qt.callLater(resnap)
    onWidthChanged: Qt.callLater(resnap)
    onHeightChanged: Qt.callLater(resnap)
    onXChanged: Qt.callLater(resnap)
    onYChanged: Qt.callLater(resnap)
    Component.onCompleted: Qt.callLater(resnap)
    Connections { target: Ae; function onLayoutTickChanged() { ring.resnap() } }
    objectName: "focusRing"
    visible: shown
    anchors.fill: target
    anchors.margins: offsetDev / dpr
    anchors.bottomMargin: open ? 0 : offsetDev / dpr
    z: 50
    Accessible.ignored: true

    // the open ring: top, left and right, each a whole number of device px, in a holder that counts in device px
    Item {
        visible: ring.open
        x: ring.snap.dx
        y: ring.snap.dy
        scale: 1 / ring.dpr
        transformOrigin: Item.TopLeft
        Repeater {
            model: ring.open ? ["top", "left", "right"] : []
            Rectangle {
                required property string modelData
                objectName: "aePart"
                property string partName: "inset focus ring, " + modelData + " (open at the foot)"
                x: modelData === "right" ? ring.snap.w - ring.thick : 0
                y: 0
                width: modelData === "top" ? ring.snap.w : ring.thick
                height: modelData === "top" ? ring.thick : ring.snap.h
                color: Ae.contrastTheme ? Ae.ink("text1", ring.ground) : Ae.ink("accent", ring.ground)
            }
        }
    }
    Rectangle {
        objectName: "aePart"
        visible: !ring.open
        property string partName: ring.inset ? "inset focus ring" : "focus ring"
        // a ring with its halo is made to sit on a picture; every other ring fails the census over words or a picture
        readonly property bool partOverPicture: ring.halo
        // a ring with its halo is read against its own canvas line, the line it is made to stand on (P2; on an
        // active pane in a contrast theme the line beyond the halo is the highlight outline)
        readonly property string partAgainst: ring.halo ? "halo" : "mode"
        scale: 1 / ring.dpr
        transformOrigin: Item.TopLeft
        x: ring.snap.dx
        y: ring.snap.dy
        width: ring.snap.w
        height: ring.snap.h
        color: "transparent"
        antialiasing: radius > 0
        radius: ring.targetRadius > 0 ? Math.round(Math.max(0, ring.targetRadius + (ring.inset ? -2 : 2)) * ring.dpr) : 0
        border.width: ring.thick
        // in a contrast theme the ring is window text (highlight text on a highlight), as Windows draws its focus visual,
        // so keyboard focus never looks like the highlight outline that hover draws
        border.color: Ae.contrastTheme ? (ring.onAccent ? Ae.ink("onAccent", Ae.accent) : Ae.ink("text1", ring.inset ? ring.ground : Ae.panel))
                      : (ring.onAccent ? Ae.ink("onAccent", Ae.accent) : (ring.inset ? Ae.ink("accent", ring.ground) : Ae.accent))
    }
    Rectangle {
        visible: ring.halo
        scale: 1 / ring.dpr
        transformOrigin: Item.TopLeft
        x: ring.snap.dx - 1 / ring.dpr
        y: ring.snap.dy - 1 / ring.dpr
        width: ring.snap.w + 2
        height: ring.snap.h + 2
        color: "transparent"
        border.width: 1
        border.color: Ae.canvas
    }
    Rectangle {
        visible: ring.halo
        scale: 1 / ring.dpr
        transformOrigin: Item.TopLeft
        x: ring.snap.dx + ring.thick / ring.dpr
        y: ring.snap.dy + ring.thick / ring.dpr
        width: ring.snap.w - 2 * ring.thick
        height: ring.snap.h - 2 * ring.thick
        color: "transparent"
        border.width: 1
        border.color: Ae.canvas
    }
}
