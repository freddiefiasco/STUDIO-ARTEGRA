import QtQuick
import QtQuick.Window

// Viewer pane ("Viewer panes, chip, seam"; 3.2 "Active Compare pane"). One pane of the
// picture: Single shows one, Side by side two, Compare up to four, all synced in zoom and position (the screen moves
// them together). The picture fills the pane on the canvas; the pane's name sits on an opaque chip 8 px in from its
// bottom-left (AeChip), so it reads on any render.
//   chosen    the active pane in Compare (the one the panel and the keys act on): a 1 device px chosenEdge outline
//             (#6E6E6E, 3.5:1 on the canvas between panes) on the pane's outermost pixels, and its chip in the chosen
//             form (raised, with the chosen edge). White is keyboard focus's alone (v6 drew the active outline as 2 px of
// accent with a canvas line, the same pixels as the focus ring and its halo, so a keyboard user could not tell
// focus from the active pane); in a contrast theme the outline is 2 px of
//             the highlight, which focus (window text) never uses
//   focus     keyboard focus: the ring with a 1 device px canvas line on each side. Alone it sits on the pane's
//             outermost pixels, so no fringe of the picture shows outside it; on the active pane its
//             outer canvas line sits just inside the grey outline, so the two read as grey, dark, white
//   busy      the 100 % view is still loading: the chip says what shows meanwhile ("Preview, pass 1 of 2, not final").
//             That Preview chip is interactive: hovering it or giving it the keyboard outlines, on the picture, the
//             region being worked on (region, 0..1 of the pane), 1 device px of accent between two canvas lines, so
//             it holds on light and dark pixels. Nothing else is ever drawn on the picture.
//   error     the full-detail view did not load; the preview shows, and the chip says so with Try again, in
//             the one wording of that fallback (Ae.say.previewFallback). The chip is bounded by the pane: it wraps,
//             and moves Try again under its words in a narrow pane, so nothing runs past the picture
//   disabled  nothing to show yet; the pane says why in words on the canvas ("No result yet. Upscale this image first.")
//             and shows no tooltip with the same sentence
// Not used: hover and pressed (dragging pans the picture; the pane itself has no hover look).
AeControl {
    id: pane
    stateWords: busy ? busyName : (error ? errorName : "")
    property url source: ""
    property string name: ""
    property string busyName: "Preview, pass 1 of 2, not final"
    property string errorName: Ae.say.previewFallback
    property rect region: Qt.rect(0.38, 0.30, 0.24, 0.30)     // the region being worked on, as fractions of the pane
    property bool forceChipHover: false                         // boards only: the Preview chip hovered or focused
    property bool forceChipFocus: false
    readonly property real dpr: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
    readonly property real barW: Ae.devPx("bar", dpr) / dpr
    readonly property real hair: Ae.devPx("line", dpr) / dpr
    // the active outline: 1 device px of chosenEdge (2 px of the highlight in a contrast theme), on whole device px
    readonly property int outlineDev: Ae.devPx("line", dpr)
    property var snap: ({ dx: 0, dy: 0, w: Math.round(width * dpr), h: Math.round(height * dpr) })
    function resnap() { snap = Ae.deviceSnap(pane, dpr) }
    onWidthChanged: Qt.callLater(resnap)
    onHeightChanged: Qt.callLater(resnap)
    onXChanged: Qt.callLater(resnap)
    onYChanged: Qt.callLater(resnap)
    onChosenChanged: Qt.callLater(resnap)
    Component.onCompleted: Qt.callLater(resnap)
    Connections { target: Ae; function onLayoutTickChanged() { pane.resnap() } }
    readonly property bool regionShown: busy && !disabled && (chip.hovered || chip.kbFocus)
    signal retry()
    keyActivates: false
    ownTip: !disabled
    width: 480
    height: 300
    Accessible.role: Accessible.Graphic
    a11yName: (disabled ? "Empty pane" : (busy ? busyName : (error ? errorName : name))) + (chosen ? ", active pane" : "")

    Rectangle { anchors.fill: parent; color: Ae.canvas }
    Image {
        objectName: "aePicture"
        visible: !pane.disabled && pane.source.toString() !== ""
        anchors.fill: parent
        source: pane.source
        fillMode: Image.PreserveAspectCrop
        smooth: true
        mipmap: true
    }
    AeLines {
        visible: pane.disabled
        anchors.centerIn: parent
        room: parent.width - 2 * Ae.sp32
        width: Math.min(implicitWidth, room)
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.Wrap
        elide: Text.ElideNone
        words: Ae.nb(pane.disabledReason)
        color: Ae.ink("text2", Ae.canvas)
    }
    // the region being worked on, while the Preview chip is hovered or focused: a canvas line, the accent line, a
    // canvas line, each 1 device px, snapped to device pixels
    Item {
        visible: pane.regionShown
        x: Ae.snap(pane.region.x * pane.width, pane.dpr)
        y: Ae.snap(pane.region.y * pane.height, pane.dpr)
        width: Ae.snap(pane.region.width * pane.width, pane.dpr)
        height: Ae.snap(pane.region.height * pane.height, pane.dpr)
        Rectangle { anchors.fill: parent; anchors.margins: -pane.hair; color: "transparent"; border.width: pane.hair; border.color: Ae.canvas }
        Rectangle {
            objectName: "aePart"
            property string partName: "region outline (Preview chip)"
            readonly property bool partOverPicture: true     // drawn on its own pane's picture, between canvas lines (v6 census)
            anchors.fill: parent
            color: "transparent"
            border.width: pane.hair
            border.color: Ae.ink("accent", Ae.canvas)
        }
        Rectangle { anchors.fill: parent; anchors.margins: pane.hair; color: "transparent"; border.width: pane.hair; border.color: Ae.canvas }
    }
    AeChip {
        id: chip
        visible: !pane.disabled
        x: Ae.sp8
        anchors.bottom: parent.bottom
        anchors.bottomMargin: Ae.sp8
        maxWidth: pane.width - 2 * Ae.sp8
        text: pane.busy ? pane.busyName : (pane.error ? pane.errorName : pane.name)
        interactive: pane.busy
        chosen: pane.chosen && !pane.busy && !pane.error
        error: pane.error
        actionText: pane.error ? "Try again" : ""
        activeFocusOnTab: pane.busy || pane.error || activeFocus
        forceHover: pane.forceChipHover
        forceFocus: pane.forceChipFocus
        onActionTriggered: pane.retry()
    }
    // the active outline: 1 device px of chosenEdge on the pane's outermost pixels, drawn in device px
    Rectangle {
        objectName: "aePart"
        property string partName: "active pane outline"
        readonly property bool partOverPicture: true     // it is the pane's own edge (v6 census)
        visible: pane.chosen
        scale: 1 / pane.dpr
        transformOrigin: Item.TopLeft
        x: pane.snap.dx
        y: pane.snap.dy
        width: pane.snap.w
        height: pane.snap.h
        color: "transparent"
        border.width: pane.outlineDev
        border.color: Ae.contrastTheme ? Ae.ink("accent", Ae.canvas) : Ae.chosenEdge
    }
    // focus: alone, the ring's outer canvas line is the pane's outermost device pixel; on the active pane, 3 px of
    // picture inside the outline's canvas line
    AeFocusRing {
        shown: pane.kbFocus
        inset: true
        targetRadius: 0
        anchors.margins: (pane.chosen ? pane.outlineDev + 1 : 1) / pane.dpr
        ground: Ae.canvas
        halo: true
    }
}
