import QtQuick
import QtQuick.Templates as T

// Tooltip: float body, 12 px words, 500 ms delay (at once within 400 ms of the last one closing), Esc closes
// it before anything else, it stays while it or its control is hovered (WCAG 1.4.13), and it never times out.
// Disabled controls show their reason here, on hover and on keyboard focus. Its owner's binding decides when it shows:
// the popup never closes itself (NoAutoClose), so Esc reaches the owner, which dismisses it and stops the key there
// (AeControl; Ae.dismissTip). beside: it opens to the right of its owner (a menu item's reason sits beside the menu,
// never over the next row).
T.ToolTip {
    id: tip
    property bool forced: false
    property bool below: true
    property bool beside: false
    readonly property bool tipHovered: tipHover.hovered
    // at most tooltipMaxWidth (280): longer words wrap inside it (the popup sizes its content to this width)
    implicitWidth: Math.min(Ae.tooltipMaxWidth, Math.max(implicitBackgroundWidth + leftInset + rightInset, implicitContentWidth + leftPadding + rightPadding))
    implicitHeight: Math.max(implicitBackgroundHeight + topInset + bottomInset, implicitContentHeight + topPadding + bottomPadding)
    delay: forced ? 0 : Ae.tipDelay()
    timeout: -1
    // 8 px clear of its owner, so it stays 4 px clear of a focus ring drawn 2 px outside the control
    // leftSide: level with its owner, to its left, for the panel's foot (the commit and cost bands),
    // whose tooltip above or below would cover the other band's words
    property bool leftSide: false
    property real offsetX: 0               // below or above: where its left edge sits in its owner (a table row's name cell)
    x: leftSide ? -implicitWidth - Ae.sp8 : (beside ? (parent ? parent.width + Ae.sp8 : 0) : offsetX)
    y: leftSide ? (parent ? Math.round((parent.height - implicitHeight) / 2) : 0) : (beside ? 0 : (below ? (parent ? parent.height + Ae.sp8 : 0) : -implicitHeight - Ae.sp8))
    margins: Ae.sp8
    leftPadding: Ae.sp8
    rightPadding: Ae.sp8
    topPadding: 6
    bottomPadding: 6
    closePolicy: T.Popup.NoAutoClose
    // lines set by meaning: sentences first, a long sentence balanced so no word is left alone,
    // and a file name broken after an underscore, never inside "REV-B" (Ae.setLines)
    readonly property real room: Ae.tooltipMaxWidth - leftPadding - rightPadding
    readonly property string raw: Ae.nb(tip.text)
    FontMetrics { id: tipMeter; font: Ae.font("meta") }
    AeText { id: tipProbe; visible: false; role: "meta"; text: tip.raw.split("\n")[0]; elide: Text.ElideNone }
    readonly property real drawScale: tipProbe.text !== "" && tipMeter.advanceWidth(tipProbe.text) > 0 ? tipProbe.implicitWidth / tipMeter.advanceWidth(tipProbe.text) : 1
    contentItem: AeText {
        role: "meta"
        color: Ae.ink("text1", Ae.float)
        text: Ae.setLines(tip.raw, tip.room - 0.5, function (s) { return tipMeter.advanceWidth(s) * tip.drawScale })
        wrapMode: Text.Wrap
        elide: Text.ElideNone
        width: Math.min(implicitWidth, tip.room)
        HoverHandler { id: tipHover }
    }
    background: AeFloat {}
    enter: Transition { enabled: !tip.forced; NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Ae.durFloatIn } }
    exit: Transition { enabled: !tip.forced; NumberAnimation { property: "opacity"; from: 1; to: 0; duration: Ae.durFloatOut } }
    onClosed: Ae.tipClosedAt = Date.now()
}
