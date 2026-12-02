import QtQuick
import QtQuick.Window

// Commit band (3.1 "the block"): 48 tall, the panel's full width, square, flush with the window's foot: the
// accent body with its words in onAccent 13/500. The only large white in the window, and it means one thing, "Upscale
// N images" through the Upscale dialog (Done while the Protect workspace is open). Hover lightens it, press darkens
// it, keyboard focus draws the ring inside it in onAccent. Disabled: when nothing checked is ready it gives up its
// white for the panel tone with a hairline over it, its words in text4, and says only "Upscale" (never "Upscale 0
// images"): the reason is in its tooltip and accessible description, and the cost band above says it in words.
AeControl {
    id: commit
    property string text: ""
    readonly property real dpr: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
    // In a contrast theme the band rests as the button face with the primary's heavier button-text edge, as every other
    // primary does, so it never looks pressed or chosen; hover keeps the face and draws the highlight outline, and the
    // press is the highlight fill (v5's P6 grammar)
    readonly property bool contrastFace: Ae.contrastTheme && !disabled && !down
    readonly property color body: disabled ? Ae.panel : (contrastFace ? Ae.band : (down ? Ae.accentPressed : (hovered ? Ae.accentHover : Ae.accent)))
    width: Ae.wPanel
    implicitHeight: Ae.hBand
    height: implicitHeight
    Accessible.role: Accessible.Button
    a11yName: text

    Rectangle {
        anchors.fill: parent
        color: commit.body
    }
    Rectangle {
        visible: commit.disabled
        width: parent.width
        height: Ae.devPx("line", commit.dpr) / commit.dpr
        color: Ae.line
    }
    AeText {
        anchors.centerIn: parent
        role: "bodyStrong"
        tabular: true
        text: Ae.nb(commit.text)
        color: commit.disabled ? Ae.ink("text4", commit.body) : (commit.contrastFace ? Ae.buttonInk("text1", commit.body) : Ae.ink("onAccent", commit.body))
        elide: Text.ElideNone
    }
    Rectangle {
        visible: commit.contrastFace && !commit.hovered && !commit.kbFocus     // focus: the ring takes the edge's place
        anchors.fill: parent
        color: "transparent"
        border.width: (Ae.devPx("bar", commit.dpr) + 1) / commit.dpr
        border.color: Ae.buttonEdge
    }
    AeHoverEdge { shown: commit.contrastFace && commit.hovered; radius: 0 }
    AeFocusRing { shown: commit.kbFocus; inset: true; onAccent: !commit.disabled && !commit.contrastFace; ground: commit.body; targetRadius: 0 }
}
