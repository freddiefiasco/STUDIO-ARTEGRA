import QtQuick
import QtQuick.Window

// Disclosure (value) row: label at the left in 13/400 text2, the current value at the right in text1, a
// chevron in text3. Never the title style. It opens what it names (Protect's "Edit areas…", the Variation and
// description fold). Chosen means open: the chevron points down. Busy: the value is still being worked out. Error:
// the value cannot be used; it turns danger with the warning glyph, and the reason shows in a line under the row
// (AeMessageLine; the row grows by it), never only in a tooltip (that class; the census fails an error not drawn).
// The label always keeps its words (up to 60 % of the row); the value takes the rest and elides at the right when it is
// longer, with the whole value in the tooltip and the accessible name, so it can never push the label out.
AeControl {
    id: dr
    stateWords: busy ? busyText : (error ? errorText : "")
    property string label: ""
    property string value: ""
    // v6: a value that is a list (Protect's areas) is joined in sentence case when it fits whole,
    // and otherwise takes its count form ("5 areas"), with the whole list in the tooltip and the accessible name; a
    // plain value that does not fit is cut between words or items, never inside a word (Ae.elideWords)
    property var list: []
    property string listNoun: "areas"
    readonly property string wholeValue: list && list.length ? Ae.joinLabels(list) : value
    FontMetrics { id: valueMeter; font: Ae.font("body", true) }
    readonly property real valueRoom: Math.max(0, width - Ae.sp8 - labelW - gap - tail)
    readonly property real valueScale: wholeValue !== "" && valueMeter.advanceWidth(Ae.nb(wholeValue)) > 0 ? valueProbe.implicitWidth / valueMeter.advanceWidth(Ae.nb(wholeValue)) : 1
    AeText { id: valueProbe; visible: false; tabular: true; text: Ae.nb(dr.wholeValue); elide: Text.ElideNone }
    readonly property string shownValue: {
        var whole = Ae.nb(wholeValue)
        if (valueProbe.implicitWidth <= valueRoom + 0.5) return whole
        if (list && list.length) return list.length + " " + listNoun
        return Ae.elideWords(whole, valueRoom, function (s) { return valueMeter.advanceWidth(s) * dr.valueScale + 1 })
    }
    property string busyText: "Estimating…"
    // in error the value is said once, in danger with no glyph (the message line under the row carries the
    // glyph, as fields and selects do); errorValue replaces a value that no longer means anything ("Not read")
    property string errorValue: ""
    readonly property bool body: (hovered && !blocked) || down
    readonly property color surface: dr.down ? Ae.secondaryPressed(dr.onFloat) : (dr.body ? Ae.quietHover(dr.onFloat) : restGround)
    readonly property real gap: Ae.sp12
    readonly property real tail: Ae.icon + Ae.sp4 + (busy ? Ae.icon + Ae.sp4 : 0) + Ae.sp4
    readonly property real labelW: Math.min(labelText.implicitWidth, Math.max((width - Ae.sp8) * 0.6, width - Ae.sp8 - gap - tail - valueProbe.implicitWidth))
    readonly property bool showLine: error && errorText !== ""
    width: Ae.panelContent
    implicitHeight: Ae.hRow + (showLine ? message.height + Ae.sp8 : 0)
    height: implicitHeight
    tip: !busy && (valueText.truncated || shownValue !== Ae.nb(wholeValue)) ? wholeValue : ""
    Accessible.role: Accessible.Button
    a11yName: label + (wholeValue !== "" ? ", " + wholeValue : "")

    Rectangle {
        anchors.fill: parent
        radius: Ae.rControl
        antialiasing: true
        visible: dr.body
        color: dr.surface
    }
    AeText {
        id: labelText
        x: Ae.sp8
        y: (Ae.hRow - height) / 2
        text: dr.label
        width: dr.labelW
        color: Ae.ink(dr.disabled ? "text4" : (dr.body ? "text1" : "text2"), dr.surface)
    }
    Row {
        id: valueRow
        anchors.right: parent.right
        anchors.rightMargin: Ae.sp4
        y: (Ae.hRow - height) / 2
        spacing: Ae.sp4
        AeIcon { visible: dr.busy; iconName: "working"; color: Ae.ink("text3", dr.surface); anchors.verticalCenter: parent.verticalCenter }
        AeText {
            id: valueText
            text: dr.busy ? Ae.nb(dr.busyText) : (dr.error && dr.errorValue !== "" ? Ae.nb(dr.errorValue) : dr.shownValue)
            tabular: true
            fullTextElsewhere: true
            shortened: !dr.busy && dr.shownValue !== Ae.nb(dr.wholeValue)
            horizontalAlignment: Text.AlignRight
            width: Math.max(0, Math.min(implicitWidth, dr.valueRoom))
            color: Ae.ink(dr.disabled ? "text4" : (dr.error ? "danger" : "text1"), dr.surface)
            anchors.verticalCenter: parent.verticalCenter
        }
        AeIcon {
            iconName: dr.chosen ? "chevronDown" : "chevronRight"
            color: Ae.ink(dr.disabled ? "text4" : (dr.body || dr.kbFocus ? "text1" : "text3"), dr.surface)
            anchors.verticalCenter: parent.verticalCenter
        }
    }
    AeMessageLine {
        id: message
        visible: dr.showLine
        x: Ae.sp8
        y: Ae.hRow
        width: dr.width - Ae.sp8
        ground: dr.restGround
        text: dr.errorText
        kind: dr.errorKind
    }
    AeHoverEdge { shown: dr.body && !dr.down }
    AeFocusRing { shown: dr.kbFocus; inset: true; ground: dr.surface }
}
