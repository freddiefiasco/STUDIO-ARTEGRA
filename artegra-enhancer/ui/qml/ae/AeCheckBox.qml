import QtQuick
import QtQuick.Window

// Checkbox: a 16 px box with 3 px corners. Off: a 1 px controlEdge (text3 on a filled body, never
// controlEdge on raised). On (chosen): an accent fill with an onAccent tick. Mixed: an accent fill with an onAccent
// bar, for scope where the checked images differ. Space toggles; an optional label to its right toggles it too.
// Error: a danger edge on the box and the reason in a visible line under it (AeMessageLine, the warning glyph; WCAG
// 3.3.1), kept in the accessible description. Busy is not used: checking never waits (WCAG 3.2.2).
// On a contrast theme's highlight (a selected row) the filled box inverts: a highlight-text box with a highlight tick,
// so the box never merges with the row.
// The tick and the mixed bar are drawn at one weight, the bar's (2, 2, 3 device px at 100, 125, 150 %). Every
// tone is Ae.ink on the box's real body, so an edge on a selected row steps up to text3 and a tick on a contrast
// theme's highlight is highlightText.
AeControl {
    id: cb
    property bool mixed: false
    property bool onBody: false
    property color ground: onBody ? Ae.raised : restGround
    property string text: ""
    property string accessibleName: text
    property real messageWidth: 240
    readonly property bool showLine: error && errorText !== ""
    readonly property bool groundHi: Ae.onHighlight(ground)
    readonly property real dpr: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
    readonly property real hair: Ae.devPx("line", dpr) / dpr
    readonly property bool filled: chosen || mixed
    readonly property color boxBody: {
        if (filled) return disabled ? Ae.ink("text4", ground) : (groundHi ? Ae.ink("text1", ground) : (down ? Ae.accentPressed : Ae.accent))
        if (disabled) return "transparent"
        if (down) return onBody ? Ae.raisedPressed : Ae.raised
        if (hovered) return Ae.hoverOver(ground)
        return "transparent"
    }
    readonly property color boxSurface: boxBody.a > 0 ? boxBody : ground
    signal toggled(bool on)
    onActivated: { var v = mixed ? true : !chosen; if (!controlled) { mixed = false; chosen = v } toggled(v) }
    readonly property real rowH: Math.max(Ae.check, text !== "" ? 18 : 0)
    implicitWidth: Math.max(Ae.check + (text !== "" ? Ae.sp8 + word.implicitWidth : 0), showLine ? messageWidth : 0)
    implicitHeight: rowH + (showLine ? Ae.sp4 + message.height : 0)
    Accessible.description: showLine ? errorText : tipText
    width: implicitWidth
    height: implicitHeight
    Accessible.role: Accessible.CheckBox
    a11yName: accessibleName
    Accessible.checkable: true
    Accessible.checked: chosen
    Accessible.checkStateMixed: mixed

    Rectangle {
        id: box
        objectName: cb.filled && !cb.disabled ? "aePart" : ""     // a disabled box is exempt (WCAG 1.4.11)
        property string partName: "checked box"
        y: (cb.rowH - Ae.check) / 2
        width: Ae.check
        height: Ae.check
        radius: Ae.rCheck
        antialiasing: true
        color: cb.boxBody
        border.width: cb.filled ? 0 : cb.hair
        border.color: cb.error ? Ae.ink("danger", cb.ground) : (cb.disabled ? Ae.ink("text4", cb.ground)
                      : (cb.hovered || cb.down ? Ae.ink("text1", cb.boxSurface) : Ae.ink("edge", cb.boxSurface)))
        AeIcon {
            visible: cb.chosen && !cb.mixed
            anchors.centerIn: parent
            iconName: "check"
            strokeOverride: Ae.devPx("bar", cb.dpr)
            color: cb.groundHi && !cb.disabled ? Ae.sys("highlight") : Ae.ink("onAccent", cb.boxBody)
        }
        Rectangle {
            visible: cb.mixed
            anchors.centerIn: parent
            width: 8
            height: Ae.devPx("bar", cb.dpr) / cb.dpr
            color: cb.groundHi && !cb.disabled ? Ae.sys("highlight") : Ae.ink("onAccent", cb.boxBody)
        }
    }
    AeText {
        id: word
        visible: cb.text !== ""
        x: Ae.check + Ae.sp8
        y: (cb.rowH - height) / 2
        text: cb.text
        color: Ae.ink(cb.disabled ? "text4" : "text1", cb.ground)
        elide: Text.ElideNone
    }
    AeMessageLine {
        id: message
        visible: cb.showLine
        y: cb.rowH + Ae.sp4
        width: cb.width
        ground: cb.ground
        text: cb.errorText
        kind: cb.errorKind
    }
    AeHoverEdge { anchors.fill: box; shown: cb.hovered && !cb.blocked && !cb.down; radius: Ae.rCheck }
    AeFocusRing { target: box; shown: cb.kbFocus; targetRadius: Ae.rCheck }
}
