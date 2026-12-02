import QtQuick
import QtQuick.Window

// Header: 48 tall, the panel tone, a hairline under it. Left: the three-block brandmark (unit 6,
// 18 px), "Artegra Enhancer" in 13/500, the quiet Beta marker. Right, split by full-height 1 px rules: Help (a filled
// secondary that opens the Help menu), the version as the host reports it, "Output" over the viewed image's output
// size (input to output on hover), and, only after a check in this session found a newer release, Update (a filled
// secondary, never white, never coloured, never a full-height block). Nothing else.
// helpButton false drops the header's Help when the menu bar shows its own Help menu right above it, so Help is
// offered once in the window; the screen sets it from whether the menu bar is shown.
// Beta marker: betaChip false is the plain word "Beta" in 12/400 text2; true puts the same word on an opaque
// canvas chip with a 1 px floatEdge at 4 px corners. Never coloured, capitalised, translucent or outlined in a hue.
Item {
    id: hd
    property string version: ""
    property string output: ""
    property string input: ""
    property bool updateAvailable: false
    property bool betaChip: false
    property bool outputHovered: false
    property bool helpButton: true
    // the Output cell shows only while an image is viewed: with no image it would be a readout with nothing to report
    //
    property bool outputShown: true
    readonly property Item helpTrigger: help        // the Help menu opens under it
    readonly property real dpr: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
    readonly property real hair: Ae.devPx("line", dpr) / dpr
    signal helpRequested()
    signal updateRequested()
    width: 1920
    height: Ae.hBand
    Accessible.role: Accessible.Pane
    Accessible.name: "Artegra Enhancer, Beta"

    Rectangle { anchors.fill: parent; color: Ae.panel }
    Rectangle { y: parent.height - hd.hair; width: parent.width; height: hd.hair; color: Ae.line }
    Row {
        x: Ae.sp16
        anchors.verticalCenter: parent.verticalCenter
        spacing: Ae.sp12
        AeBrandmark { unit: 6; color: Ae.text1; anchors.verticalCenter: parent.verticalCenter }
        AeText { role: "bodyStrong"; text: "Artegra Enhancer"; color: Ae.text1; elide: Text.ElideNone; anchors.verticalCenter: parent.verticalCenter }
        Item {
            width: betaWord.implicitWidth + (hd.betaChip ? 2 * 6 : 0)
            height: 20
            anchors.verticalCenter: parent.verticalCenter
            Rectangle {
                visible: hd.betaChip
                anchors.fill: parent
                radius: Ae.rControl
                antialiasing: true
                color: Ae.canvas
                border.width: hd.hair
                border.color: Ae.floatEdge
            }
            AeText { id: betaWord; anchors.centerIn: parent; role: "meta"; text: "Beta"; color: Ae.ink("text2", hd.betaChip ? Ae.canvas : Ae.panel); elide: Text.ElideNone }
        }
    }
    Row {
        anchors.right: parent.right
        height: parent.height
        Rectangle { visible: hd.helpButton; width: hd.hair; height: hd.height; color: Ae.line }
        Item {
            visible: hd.helpButton
            width: help.width + 2 * Ae.sp12
            height: parent.height
            AeButton { id: help; anchors.centerIn: parent; kind: "secondary"; iconName: "help"; text: "Help"; onActivated: hd.helpRequested() }   // the help glyph before its word
        }
        Rectangle { width: hd.hair; height: hd.height; color: Ae.line }
        Item {
            width: ver.implicitWidth + 2 * Ae.sp16
            height: parent.height
            AeText { id: ver; anchors.centerIn: parent; role: "meta"; tabular: true; text: hd.version; color: Ae.ink("text2", Ae.panel); elide: Text.ElideNone }
        }
        Rectangle { visible: hd.outputShown; width: hd.hair; height: hd.height; color: Ae.line }
        Item {
            visible: hd.outputShown
            width: Math.max(outLabel.implicitWidth, outValue.implicitWidth) + 2 * Ae.sp16
            height: parent.height
            Column {
                anchors.centerIn: parent
                AeText { id: outLabel; role: "meta"; text: "Output"; color: Ae.ink("text3", Ae.panel); elide: Text.ElideNone }
                AeText { id: outValue; tabular: true; text: Ae.nb(hd.outputHovered && hd.input !== "" ? hd.input + " to " + hd.output : hd.output); color: Ae.text1; elide: Text.ElideNone }
            }
        }
        Rectangle { visible: hd.updateAvailable; width: hd.hair; height: hd.height; color: Ae.line }
        Item {
            visible: hd.updateAvailable
            width: upd.width + 2 * Ae.sp12
            height: parent.height
            AeButton { id: upd; anchors.centerIn: parent; kind: "secondary"; text: "Update"; iconName: "update"; onActivated: hd.updateRequested() }
        }
    }
}
