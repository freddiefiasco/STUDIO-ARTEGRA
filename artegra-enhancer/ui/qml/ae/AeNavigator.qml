import QtQuick
import QtQuick.Window

// Navigator: 150 tall at the top of the panel, the whole image fitted on the canvas tone, and the view box
// drawn as a 1 px light line beside a 1 px dark one, so it reads on any picture. Drag the box, click to centre it,
// or move it with the arrow keys (Shift for a screen). It is absent on the import page.
// Busy: the picture is still loading. Error: it could not be loaded, with the words in place.
AeControl {
    id: nav
    stateWords: busy ? "Loading the preview…" : (error ? errorWords : "")
    property url source: ""
    property rect view: Qt.rect(0.25, 0.25, 0.5, 0.5)   // the visible part, in 0..1 of the image
    property string errorWords: Ae.say.previewMissing
    readonly property real dpr: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
    readonly property real hair: Ae.devPx("line", dpr) / dpr
    signal moved(rect view)
    keyActivates: false
    width: Ae.wPanel
    implicitHeight: Ae.navH
    height: implicitHeight
    Accessible.role: Accessible.Graphic
    a11yName: "Navigator. The view shows " + Math.round(view.width * 100) + " % of the image width."
    function moveBy(dx, dy) {
        var x = Math.max(0, Math.min(1 - view.width, view.x + dx)), y = Math.max(0, Math.min(1 - view.height, view.y + dy))
        view = Qt.rect(x, y, view.width, view.height); moved(view)
    }
    Keys.onLeftPressed: (e) => moveBy(-(e.modifiers & Qt.ShiftModifier ? view.width : view.width / 8), 0)
    Keys.onRightPressed: (e) => moveBy((e.modifiers & Qt.ShiftModifier ? view.width : view.width / 8), 0)
    Keys.onUpPressed: (e) => moveBy(0, -(e.modifiers & Qt.ShiftModifier ? view.height : view.height / 8))
    Keys.onDownPressed: (e) => moveBy(0, (e.modifiers & Qt.ShiftModifier ? view.height : view.height / 8))

    Rectangle { anchors.fill: parent; color: Ae.canvas }
    Image {
        id: pic
        objectName: "aePicture"
        visible: !nav.busy && !nav.error
        x: Ae.sp16
        y: Ae.sp8
        width: nav.width - 2 * Ae.sp16
        height: nav.height - 2 * Ae.sp8
        source: nav.source
        fillMode: Image.PreserveAspectFit
        asynchronous: false
        smooth: true
        mipmap: true
    }
    Item {
        visible: pic.visible && pic.status === Image.Ready
        // on whole device pixels at every scale, so each of the box's four lines is drawn (at 125 % the right line
        // fell between device pixels and vanished)
        x: Ae.snap(pic.x + (pic.width - pic.paintedWidth) / 2, nav.dpr)
        y: Ae.snap(pic.y + (pic.height - pic.paintedHeight) / 2, nav.dpr)
        width: Math.floor(pic.paintedWidth * nav.dpr) / nav.dpr
        height: Math.floor(pic.paintedHeight * nav.dpr) / nav.dpr
        // the view box as four filled lines on whole device pixels, with a canvas-toned line inside them (drawn as a
        // border, its bottom line fell between device pixels at 150 % and was lost in every picture)
        Item {
            id: box
            objectName: "navigatorBox"
            x: Ae.snap(nav.view.x * parent.width, nav.dpr)
            y: Ae.snap(nav.view.y * parent.height, nav.dpr)
            width: Math.min(parent.width - x, Math.max(nav.hair * 4, Ae.snap(nav.view.width * parent.width, nav.dpr)))
            height: Math.min(parent.height - y, Math.max(nav.hair * 4, Ae.snap(nav.view.height * parent.height, nav.dpr)))
            // in device pixels: each line starts 0.02 px into its pixel and ends 0.02 px short of the next, so a renderer
            // that rounds outwards never spreads it over two pixels nor lets the next line paint over it
            readonly property int wd: Math.round(width * nav.dpr)
            readonly property int hd: Math.round(height * nav.dpr)
            readonly property int b: nav.down ? 2 * Math.max(1, Math.round(nav.hair * nav.dpr)) : Math.max(1, Math.round(nav.hair * nav.dpr))
            // the box's place against the window's device pixels: the navigator sits 1 px in from the panel's line, so at
            // 125 % and 150 % its origin falls between device pixels; the lines are moved onto whole ones
            readonly property var dev: {
                var ww = nav.Window.window ? nav.Window.window.width + nav.Window.window.height : 0
                var p = box.mapToItem(null, 0, 0)
                return { dx: Math.round(p.x * nav.dpr) - p.x * nav.dpr, dy: Math.round(p.y * nav.dpr) - p.y * nav.dpr, k: ww + box.x + box.y + box.width + box.height }
            }
            function atX(px) { return (px + dev.dx + 0.02) / nav.dpr }
            function atY(px) { return (px + dev.dy + 0.02) / nav.dpr }
            function len(px) { return Math.max(0, px - 0.04) / nav.dpr }
            // the canvas-toned line inside first, the accent lines over it
            Rectangle { x: box.atX(box.b); y: box.atY(box.b); width: box.len(box.wd - 2 * box.b); height: box.len(1); color: Ae.canvas }
            Rectangle { x: box.atX(box.b); y: box.atY(box.hd - box.b - 1); width: box.len(box.wd - 2 * box.b); height: box.len(1); color: Ae.canvas }
            Rectangle { x: box.atX(box.b); y: box.atY(box.b); width: box.len(1); height: box.len(box.hd - 2 * box.b); color: Ae.canvas }
            Rectangle { x: box.atX(box.wd - box.b - 1); y: box.atY(box.b); width: box.len(1); height: box.len(box.hd - 2 * box.b); color: Ae.canvas }
            Rectangle { x: box.atX(0); y: box.atY(0); width: box.len(box.wd); height: box.len(box.b); color: Ae.accent }
            Rectangle { x: box.atX(0); y: box.atY(box.hd - box.b); width: box.len(box.wd); height: box.len(box.b); color: Ae.accent }
            Rectangle { x: box.atX(0); y: box.atY(0); width: box.len(box.b); height: box.len(box.hd); color: Ae.accent }
            Rectangle { x: box.atX(box.wd - box.b); y: box.atY(0); width: box.len(box.b); height: box.len(box.hd); color: Ae.accent }
        }
    }
    // v6: a preview that did not load is the failed kind (the failed glyph in danger: something
    // stopped), never the refused triangle, and it has its own Try again under the words
    readonly property bool aeSaid: error && errorWords !== ""
    readonly property string saidText: errorWords
    readonly property string saidGlyph: Ae.kindGlyph("failed")
    readonly property string saidTone: "danger"
    signal retry()
    Column {
        visible: nav.busy || nav.error
        anchors.centerIn: parent
        spacing: Ae.sp8
        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: Ae.sp8
            AeIcon { iconName: nav.error ? Ae.kindGlyph("failed") : "working"; color: Ae.ink(nav.error ? Ae.kindTone("failed") : "text3", Ae.canvas); anchors.verticalCenter: parent.verticalCenter }
            AeText { role: "meta"; text: Ae.nb(nav.error ? nav.errorWords : "Loading the preview…"); color: Ae.ink(nav.error ? "danger" : "text3", Ae.canvas); mustShow: nav.error; elide: Text.ElideNone }
        }
        AeButton {
            visible: nav.error
            anchors.horizontalCenter: parent.horizontalCenter
            kind: "secondary"
            text: "Try again"
            onActivated: nav.retry()
        }
    }
    AeFocusRing { shown: nav.kbFocus; inset: true; targetRadius: 0 }
}
