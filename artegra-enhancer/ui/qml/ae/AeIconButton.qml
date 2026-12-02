import QtQuick
import QtQuick.Window

// Icon button: 32 square, one 16 px glyph, an accessible name and a tooltip that says the name and its key.
// quiet (default): no body until hover, then one tone step above the ground it rests on (Ae.hoverOver). secondary: a
// filled body. chosen: a view button that is on: raised body, 1 px chosenEdge, glyph text1 (the others text3).
// Glyph at rest text3, text1 on hover, press, focus; every tone from Ae.ink on the body it sits on, so a glyph on a
// hovered or selected row rests at text2 and on a highlight in the contrast theme at highlightText.
// error is not used: the failure shows where its result shows. Busy shows the working glyph and says why in its
// tooltip (wordlessStates). In a contrast theme a chosen view button is the highlight fill with no outer edge (the
// highlight text could equal the window colour), and hover is the highlight outline.
// opensMenu: a menu button, the glyph and a chevron in one 48 px control (the status row's View and
// Zoom menus); its name says what it shows ("View, Split") and its role is a menu button.
AeControl {
    id: ib
    property string iconName: ""
    property string label: ""
    property string shortcut: ""
    property string kind: "quiet"
    property bool opensMenu: false
    property string valueText: ""             // a menu button's current value, read after its label ("View, Split")
    property bool onBody: false               // on a filled body (a hovered or selected row)
    // on the cost band: a secondary icon button there rests one step above the
    // band (bandHover), as Resume does (AeButton.onBand), with its glyph in text2 and heavier strokes, so Pause and the
    // batch menu read as buttons, not as a "||" in the band's words (v2's secondary body was the band's own tone)
    property bool onBand: false
    property int glyphStroke: 0               // device px; 0 = the icon's own weight
    readonly property bool bandSecondary: onBand && kind === "secondary" && !Ae.contrastTheme
    property color ground: onBody ? Ae.raised : restGround
    readonly property real dpr: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
    readonly property bool secondary: kind === "secondary"
    readonly property color bodyTone: {
        if (disabled) return bandSecondary ? Ae.bandHover : (secondary ? Ae.secondaryBody(onFloat) : "transparent")
        if (bandSecondary) return down ? Ae.raisedPressed : (hovered && !busy ? Ae.bandPressed : Ae.bandHover)
        // a press is one step past its hover, never equal to it
        if (down) return secondary ? Ae.secondaryPressed(onFloat) : Ae.pressOver(ground)
        if (chosen) return Ae.secondaryChosen(onFloat)
        if (hovered && !busy) return secondary ? Ae.secondaryHover(onFloat) : Ae.hoverOver(ground)
        return secondary ? Ae.secondaryBody(onFloat) : "transparent"
    }
    readonly property color surface: bodyTone.a > 0 ? bodyTone : ground
    signal menuRequested()
    onActivated: if (opensMenu) menuRequested()
    wordlessStates: true
    tip: label + (valueText !== "" ? ": " + valueText : "") + (shortcut !== "" ? " (" + shortcut + ")" : "")
    implicitWidth: opensMenu ? Ae.hControl + Ae.icon : Ae.hControl
    implicitHeight: Ae.hControl
    width: implicitWidth
    height: implicitHeight
    Accessible.role: opensMenu ? Accessible.ButtonMenu : Accessible.Button
    a11yName: label + (valueText !== "" ? ", " + valueText : "")
    Accessible.checkable: chosen
    Accessible.checked: chosen

    Rectangle {
        anchors.fill: parent
        radius: Ae.rControl
        antialiasing: true
        color: ib.bodyTone
        border.width: ib.chosen && !Ae.contrastTheme ? Ae.devPx("line", ib.dpr) / ib.dpr : 0
        border.color: Ae.chosenEdge
    }
    AeHoverEdge { shown: ib.hovered && !ib.blocked && !ib.down && !ib.chosen }
    AeIcon {
        x: ib.opensMenu ? Ae.sp8 : (ib.width - width) / 2
        anchors.verticalCenter: parent.verticalCenter
        iconName: ib.busy ? "working" : ib.iconName
        strokeOverride: ib.glyphStroke
        color: ib.disabled ? Ae.ink("text4", ib.surface)
               : Ae.ink((ib.hovered || ib.down || ib.kbFocus || ib.chosen || ib.busy) ? "text1" : (ib.bandSecondary ? "text2" : "text3"), ib.surface)
    }
    AeIcon {
        visible: ib.opensMenu
        x: Ae.sp8 + Ae.icon
        anchors.verticalCenter: parent.verticalCenter
        iconName: "chevronDown"
        color: ib.disabled ? Ae.ink("text4", ib.surface) : Ae.ink(ib.hovered || ib.down || ib.kbFocus ? "text1" : "text3", ib.surface)
    }
    AeFocusRing { shown: ib.kbFocus }
}
