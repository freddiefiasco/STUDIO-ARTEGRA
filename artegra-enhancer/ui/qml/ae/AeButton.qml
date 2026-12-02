import QtQuick
import QtQuick.Window

// Button: one family at three levels plus danger, 32 tall, 4 px corners, words 13 px, an optional glyph
// before the words with an 8 px gap. primary: the white accent body with onAccent words at 500 (dialogs that start or
// save; the commit band is its own component). secondary: band on docked grounds, raised on floats. quiet: no body
// until hover; used only inside rows and at the foot of the Made with record. danger: danger words on a body
// that keeps them at 4.5:1 or more (Ae.dangerBody): on a float, hover keeps the raised body and draws a 1 px edge;
// the press goes darker and keeps an edge, to floatHover on a float and to dangerPressed docked (raisedHover,
// bandPressed and raisedPressed would give 4.30, 4.30 and 3.79). Destructive acts confirm.
// Every press is a step past its hover, 1.1:1 or more (the buttons board measures each kind).
// No underlined text, no arrow after the words.
// chosen: a toggle that is on (raised body, 1 px chosenEdge); its on state is exposed to screen readers (checkable and
// checked; P5). Set toggle for a button that can be on, so it reads as checkable while off too.
// Contrast themes: a resting secondary or danger button is the button face with button text and a 2 px
// button-text edge, as Windows draws it; hover keeps the face and draws the highlight outline; pressed and on are the
// highlight fill. Danger on a float presses darker in the designed scheme, the one press that does (D11).
// error is not used: a button never shows a failure on itself (no red ring); the failure is reported where its result
// shows, in the status row, the cost band or the dialog's error line.
// Every tone comes from Ae.ink(tone, body), so words stay legible on every body, the contrast theme included.
AeControl {
    id: b
    stateWords: busy ? shownText : ""
    property string kind: "secondary"
    property string text: ""
    property string busyText: ""
    property string iconName: ""
    property bool toggle: false
    // a secondary button on the band (the cost band's Resume and Use less memory) rests one step above the band
    // (bandHover), hovers a step further (bandPressed) and presses to raisedPressed, each a measured step past the last;
    // the band's own body would make it read as a line of words
    property bool onBand: false
    readonly property bool bandSecondary: onBand && kind === "secondary" && !Ae.contrastTheme
    readonly property bool primary: kind === "primary"
    readonly property bool quiet: kind === "quiet"
    readonly property bool danger: kind === "danger"
    readonly property real dpr: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
    readonly property real hair: Ae.devPx("line", dpr) / dpr
    readonly property string shownText: busy && busyText !== "" ? busyText : text
    readonly property string shownIcon: busy ? "working" : iconName
    readonly property bool hot: hovered && !blocked
    // In a contrast theme a resting primary is the button face with a heavier button-text edge, so it never looks like a
    // pressed button or a toggle that is on; the highlight fill is kept for pressed, on and chosen (v5, P6; D17).
    readonly property bool contrastPrimaryFace: Ae.contrastTheme && primary && !down && !disabled
    readonly property color body: {
        if (disabled) return quiet ? "transparent" : Ae.secondaryBody(onFloat)
        if (contrastPrimaryFace) return Ae.band
        if (primary) return down ? Ae.accentPressed : (hot ? Ae.accentHover : Ae.accent)
        if (danger) return Ae.dangerBody(onFloat, hot, down)
        if (bandSecondary) return down ? Ae.raisedPressed : (hot ? Ae.bandPressed : Ae.bandHover)
        // a press is one step past hover (1.17:1 docked, 1.13:1 on a float); a toggle that is on keeps raised
        if (down) return Ae.secondaryPressed(onFloat)
        if (chosen) return Ae.secondaryChosen(onFloat)
        if (quiet) return hot ? Ae.quietHover(onFloat) : "transparent"
        return hot ? Ae.secondaryHover(onFloat) : Ae.secondaryBody(onFloat)
    }
    readonly property color surface: body.a > 0 ? body : restGround
    readonly property bool lit: hovered || down || kbFocus || chosen || busy
    readonly property color ink: {
        if (disabled) return Ae.ink("text4", surface)
        if (contrastPrimaryFace) return Ae.buttonInk("text1", surface)
        if (primary) return Ae.ink("onAccent", surface)
        if (danger) return Ae.contrastTheme ? Ae.buttonInk("text1", surface) : Ae.ink("danger", surface)
        if (quiet) return Ae.buttonInk(lit ? "text1" : "text2", surface)
        return Ae.buttonInk("text1", surface)
    }
    readonly property color glyphInk: disabled || primary || danger ? ink : Ae.buttonInk(lit ? "text1" : "text2", surface)
    readonly property bool contrastEdge: Ae.contrastTheme && (!primary || contrastPrimaryFace) && !quiet && !chosen && !down && !(hot && !disabled)
    // the danger press keeps its edge docked as well as on a float (D11)
    readonly property bool dangerEdge: !Ae.contrastTheme && danger && !disabled && (onFloat ? (hot || down) : down)

    implicitHeight: Ae.hControl
    implicitWidth: Math.ceil(Ae.sp12 + (shownIcon !== "" ? Ae.icon + (shownText !== "" ? Ae.sp8 : 0) : 0)
                             + (shownText !== "" ? label.implicitWidth : 0) + Ae.sp12)
    width: implicitWidth
    height: implicitHeight
    Accessible.role: Accessible.Button
    Accessible.checkable: toggle || chosen
    Accessible.checked: chosen
    a11yName: text

    Rectangle {
        anchors.fill: parent
        radius: Ae.rControl
        color: b.body
        border.width: b.contrastEdge ? (Ae.devPx("bar", b.dpr) + (b.contrastPrimaryFace ? 1 : 0)) / b.dpr
                      : (!Ae.contrastTheme && !b.primary && ((b.chosen && !b.down) || b.dangerEdge) ? b.hair : 0)
        border.color: b.contrastEdge ? Ae.buttonEdge : (b.chosen && !b.danger ? Ae.chosenEdge : Ae.ink("edge", b.body))
        antialiasing: true
        // hover bodies come at once and leave in 120 ms; a press darkens in 60 ms (the in and press tokens had no
        // reader). Boards' forced states draw still.
        Behavior on color { enabled: !b.forceHover && !b.forcePressed; ColorAnimation { duration: b.down ? Ae.durPress : (b.hovered ? Ae.durHoverIn : Ae.durHoverOut) } }
    }
    Row {
        x: Ae.sp12
        anchors.verticalCenter: parent.verticalCenter
        spacing: Ae.sp8
        AeIcon {
            visible: b.shownIcon !== ""
            iconName: b.shownIcon
            color: b.glyphInk
            anchors.verticalCenter: parent.verticalCenter
        }
        AeText {
            id: label
            visible: b.shownText !== ""
            text: Ae.nb(b.shownText)
            role: b.primary ? "bodyStrong" : "body"
            color: b.ink
            elide: Text.ElideNone
            anchors.verticalCenter: parent.verticalCenter
            height: lineHeight
        }
    }
    AeHoverEdge { shown: (!b.primary || b.contrastPrimaryFace) && b.hot && !b.down && !b.chosen }
    AeFocusRing { shown: b.kbFocus }
}
