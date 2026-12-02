import QtQuick
import QtQuick.Window

// Chip: the pane's name on the picture, 8 px in from its bottom-left: an opaque canvas body with a
// 1 px floatEdge, 4 px corners, 24 tall, 12 px words in text1, so it reads on any render (never a translucent box).
// The Preview chip ("Preview, pass 2 of 2, not final") is interactive: hovering or focusing it shows the region
// being worked on, outlined on the picture. Error: the 100 % view fell back to a preview; the chip says so
// with Try again (Ae.say.previewFallback). Words only; marks never appear on the picture. An action in a chip
// (Try again) sits on its own band body at rest, so it reads as a control.
// A chip never leaves the pane it sits on. maxWidth is the room its owner gives it (a viewer
// pane gives its width less 16). When the words and the action do not fit on one line, the words wrap to two lines and
// the chip grows; when the words beside the action would need a third line, the action moves under them, inside the chip.
// Past two lines the words end in an ellipsis and the whole sentence is the chip's tooltip and accessible name.
// Chosen: the active pane's chip, a raised body with a 1 px chosenEdge, so the active pane in Compare is
// told apart from the keyboard's focus by its label as well as by its outline.
// Two-line words break between sentences first, and a sentence longer than the room is balanced (Ae.setLines; v5's
//), so the second line is never one word alone and never starts mid-phrase.
AeControl {
    id: chip
    stateWords: error ? text : ""
    property string text: ""
    property bool interactive: false
    property string actionText: ""
    // the room its owner gives it; by default its parent's width less 16, never unbounded
    property real maxWidth: parent && parent.sourceComponent === undefined && parent.width > 0 ? Math.max(120, parent.width - 2 * Ae.sp8) : 480
    readonly property real dpr: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
    readonly property real hair: Ae.devPx("line", dpr) / dpr
    readonly property color surface: chosen ? Ae.raised : (chip.interactive && (chip.hovered || chip.down) ? Ae.band : Ae.canvas)
    // the action's own body: band at rest, a step up on hover, another on press (1.17:1 from hover)
    readonly property color actionBody: chip.actionText === "" ? surface : (chip.down ? Ae.bandPressed : (chip.hovered ? Ae.bandHover : Ae.band))
    readonly property string shownText: Ae.nb(text)
    // a fallback is the warning kind (the preview shows and work goes on; Ae.kinds)
    readonly property bool aeSaid: error && text !== ""
    readonly property string saidText: text
    readonly property string saidGlyph: Ae.kindGlyph("warning")
    readonly property string saidTone: "plain"
    readonly property real glyphW: error ? Ae.icon + Ae.sp4 : 0
    readonly property real actW: actionText !== "" ? act.implicitWidth + 2 * Ae.sp8 : 0     // the gap and the action
    readonly property real oneLineW: Math.ceil(Ae.sp8 + glyphW + probe.implicitWidth + actW + Ae.sp8)
    readonly property bool oneLine: oneLineW <= maxWidth
    readonly property real inlineRoom: maxWidth - 2 * Ae.sp8 - glyphW - actW
    // the action moves under the words when the words beside it would need more than two lines (or the room is tiny)
    readonly property bool stacked: !oneLine && actionText !== "" && (inlineRoom < 120 || inlineProbe.lineCount > 2)
    readonly property real wrapRoom: stacked ? maxWidth - 2 * Ae.sp8 - glyphW : inlineRoom
    // balance: the narrowest width that still takes two lines (Ae.balance, measured as drawn), checked by a probe that
    // draws it; if the probe needs a third line the chip keeps its whole room
    FontMetrics { id: meter; font: Ae.font("meta") }
    readonly property real drawScale: shownText !== "" && meter.advanceWidth(shownText) > 0 ? probe.implicitWidth / meter.advanceWidth(shownText) : 1
    // v6: lines set by meaning, sentences first (Ae.setLines), and the chip as wide as its widest line
    readonly property string setText: oneLine ? shownText : Ae.setLines(shownText, wrapRoom - 0.5, function (s) { return meter.advanceWidth(s) * chip.drawScale })
    AeText { id: setProbe; visible: false; role: "meta"; text: chip.setText; elide: Text.ElideNone }
    readonly property real wordRoom: oneLine ? Math.ceil(probe.implicitWidth) + 1 : Math.min(wrapRoom, Math.ceil(setProbe.implicitWidth) + 2)
    signal actionTriggered()
    activeFocusOnTab: interactive || actionText !== "" || activeFocus
    keyActivates: actionText !== ""
    onActivated: if (actionText !== "") actionTriggered()
    tip: word.truncated ? text : ""
    implicitWidth: oneLine ? oneLineW
                   : Math.min(maxWidth, Math.ceil(stacked ? Math.max(2 * Ae.sp8 + glyphW + wordRoom, 4 * Ae.sp8 + glyphW + act.implicitWidth)
                                                         : 2 * Ae.sp8 + glyphW + wordRoom + actW))
    implicitHeight: oneLine ? Ae.hChip : (stacked ? Ae.sp4 + word.height + Ae.sp4 + Ae.hChip : Math.max(Ae.hChip, Ae.sp4 + word.height + Ae.sp4))
    width: implicitWidth
    height: implicitHeight
    Accessible.role: interactive || actionText !== "" ? Accessible.Button : Accessible.StaticText
    a11yName: text + (actionText !== "" ? ", " + actionText : "")
    AeText { id: probe; visible: false; role: "meta"; text: chip.shownText; elide: Text.ElideNone }   // measured as drawn
    AeText { id: inlineProbe; visible: false; role: "meta"; text: chip.shownText; wrapMode: Text.Wrap; width: Math.max(1, chip.inlineRoom) }

    Rectangle {
        anchors.fill: parent
        radius: Ae.rControl
        antialiasing: true
        color: chip.surface
        border.width: chip.hair
        border.color: Ae.contrastTheme ? Ae.ink("text1", chip.surface) : (chip.chosen || (chip.interactive && (chip.hovered || chip.kbFocus)) ? Ae.chosenEdge : Ae.floatEdge)
    }
    AeIcon {
        visible: chip.error
        x: Ae.sp8
        y: chip.oneLine ? (Ae.hChip - Ae.icon) / 2 : Ae.sp4
        iconName: "warning"
        color: Ae.ink("text1", chip.surface)
    }
    AeText {
        id: word
        x: Ae.sp8 + chip.glyphW
        y: chip.oneLine ? (Ae.hChip - lineHeight) / 2 : Ae.sp4
        width: chip.wordRoom
        role: "meta"
        text: chip.setText
        color: Ae.ink("text1", chip.surface)
        wrapMode: Text.Wrap
        maximumLineCount: 2
        fullTextElsewhere: true
    }
    AeText {
        id: act
        visible: chip.actionText !== ""
        x: chip.stacked ? Ae.sp8 + chip.glyphW + Ae.sp8 : chip.width - Ae.sp8 - implicitWidth
        y: chip.stacked ? chip.height - Ae.hChip + (Ae.hChip - lineHeight) / 2 : (chip.oneLine ? (Ae.hChip - lineHeight) / 2 : (chip.height - lineHeight) / 2)
        role: "meta"
        text: chip.actionText
        color: Ae.buttonInk(chip.hovered || chip.kbFocus ? "text1" : "text2", chip.actionBody)
        elide: Text.ElideNone
        Rectangle {
            z: -1
            x: -Ae.sp8
            y: -(Ae.hChip - 4 - parent.height) / 2
            width: parent.width + 2 * Ae.sp8 - 2
            height: Ae.hChip - 4
            radius: Ae.rInner
            antialiasing: true
            color: chip.actionBody
            // a contrast theme draws the action as a button: button text with the 2 px button-text edge
            border.width: Ae.contrastTheme ? Ae.devPx("bar", chip.dpr) / chip.dpr : 0
            border.color: Ae.buttonEdge
        }
    }
    AeHoverEdge { shown: chip.interactive && chip.hovered && !chip.down }
    AeFocusRing { shown: chip.kbFocus; halo: true }     // on the picture: canvas lines keep it on light pixels
}
