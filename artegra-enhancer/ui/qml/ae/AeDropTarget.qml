import QtQuick
import QtQuick.Window

// Drop target and import page: the canvas holds one target the size of a 16:10 picture at Fit,
// outlined by a 1 px controlEdge line: "Drop images here, or", Add images… (white) and Add a folder… (secondary),
// then one quiet line with the formats and the limit, and at its foot one line about the engine. No illustration and
// no headline. The whole window accepts a drop; while something is dragged over it the outline turns accent at 2 px
// and the words say what will happen ("Drop to add 12 images"). Error: what was dropped cannot be added, and why.
// Busy: the dropped files are being added. Every line wraps inside the outline, 32 px clear of it on each side, so at
// its narrowest real size no word crosses the outline.
AeControl {
    id: dt
    stateWords: busy ? busyText : (error ? errorText : "")
    property string engineLine: ""
    // the largest result the service will make, in MP, when it reports one; 0 leaves the figure out, so the line never
    // promises a limit the engine has changed (v4 printed "Results up to 150 MP" as a literal)
    property real resultCapMp: 0
    readonly property string formatsLine: "PNG, JPEG, TIFF, WebP or BMP." + (resultCapMp > 0 ? " Results up to " + Math.round(resultCapMp) + " MP." : "")
    property int dragCount: 0
    property string busyText: "Adding 12 images…"
    readonly property real dpr: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
    readonly property bool dragging: hovered && dragCount > 0
    signal addImages()
    signal addFolder()
    activeFocusOnTab: false
    keyActivates: false
    width: 896
    readonly property real drawScale: refusalProbe.text !== "" && dropMeter.advanceWidth(refusalProbe.text) > 0 ? refusalProbe.implicitWidth / dropMeter.advanceWidth(refusalProbe.text) : 1
    height: 560
    Accessible.role: Accessible.Grouping
    a11yName: "Drop images here, or add images"

    Rectangle {
        anchors.fill: parent
        color: Ae.canvas
        border.width: (dt.dragging ? Ae.devPx("bar", dt.dpr) : Ae.devPx("line", dt.dpr)) / dt.dpr
        border.color: dt.error ? Ae.danger : (dt.dragging ? Ae.accent : Ae.controlEdge)
    }
    Column {
        id: col
        anchors.centerIn: parent
        width: dt.width - 2 * Ae.sp32
        spacing: Ae.sp16
        AeLines {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.Wrap
            elide: Text.ElideNone
            words: dt.busy ? dt.busyText : (dt.dragging ? "Drop to add " + dt.dragCount + " images" : "Drop images here, or")
            color: Ae.ink("text1", Ae.canvas)
        }
        Row {
            visible: !dt.dragging && !dt.busy
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: Ae.sp8
            AeButton { kind: "primary"; text: "Add images…"; forceFocus: dt.forceFocus; forcePressed: dt.forcePressed && !dt.dragging; onActivated: dt.addImages() }
            AeButton { kind: "secondary"; text: "Add a folder…"; onActivated: dt.addFolder() }
        }
        AeProgressBar { visible: dt.busy; width: 240; value: 0.42; anchors.horizontalCenter: parent.horizontalCenter }
        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: Ae.sp8
            AeIcon { visible: dt.error; iconName: "warning"; color: Ae.ink("danger", Ae.canvas); y: 1 }
            AeText {
                id: refusal
                readonly property real room: col.width - (dt.error ? Ae.icon + Ae.sp8 : 0)
                readonly property string raw: Ae.nb(dt.error ? dt.errorText : dt.formatsLine)
                // lines set by meaning: sentences first, a long sentence balanced (Ae.setLines)
                role: "meta"
                text: Ae.setLines(raw, room - 0.5, function (s) { return dropMeter.advanceWidth(s) * dt.drawScale })
                color: Ae.ink(dt.error ? "danger" : "text3", Ae.canvas)
                mustShow: dt.error
                wrapMode: Text.Wrap
                elide: Text.ElideNone
                horizontalAlignment: Text.AlignHCenter
                width: Math.min(Math.ceil(implicitWidth) + 1, room)
            }
            FontMetrics { id: dropMeter; font: Ae.font("meta") }
            AeText { id: refusalProbe; visible: false; role: "meta"; text: refusal.raw; elide: Text.ElideNone }
        }
    }
    Row {
        visible: dt.engineLine !== ""
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: Ae.sp16
        spacing: Ae.sp8
        AeIcon { iconName: "working"; color: Ae.ink("text3", Ae.canvas); anchors.verticalCenter: parent.verticalCenter }
        AeLines { role: "meta"; words: Ae.nb(dt.engineLine); color: Ae.ink("text3", Ae.canvas); room: dt.width - 2 * Ae.sp32 - Ae.icon - Ae.sp8; width: Math.min(implicitWidth, room) }
    }
}
