import QtQuick
import QtQuick.Window

// Select: the same 32 px canvas well as a field, the chosen value in text1 and a chevron at the right; a
// click, Space, Enter or Alt+Down opens its menu (AeMenu, placed by the screen). Chosen means its menu is open:
// a raised body with a 1 px chosenEdge. Error: a danger edge and the reason in a visible 12 px line under the well
// (AeMessageLine). Busy: the options are being read.
AeControl {
    id: sel
    stateWords: busy ? "Reading…" : (error ? errorText : "")
    property string label: ""
    property string valueText: ""
    property bool tabularValue: false
    property bool reserveLine: false
    readonly property real dpr: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
    readonly property real hair: Ae.devPx("line", dpr) / dpr
    readonly property bool showLine: error && errorText !== ""
    readonly property color wellBody: chosen || down ? Ae.raised : (hovered && !blocked ? Ae.band : Ae.canvas)
    signal openRequested()
    onActivated: openRequested()
    errorInTip: false
    Keys.onDownPressed: (e) => { if (e.modifiers & Qt.AltModifier) { if (!blocked) openRequested() } else e.accepted = false }
    width: Ae.panelContent
    implicitHeight: Ae.hControl + (showLine || reserveLine ? Ae.sp4 + (reserveLine ? Math.max(2 * Ae.lineOf("meta"), showLine ? message.height : 0) : message.height) : 0)
    height: implicitHeight
    tip: valueWord.truncated || valueWord.shortened ? valueText : ""
    Accessible.role: Accessible.ComboBox
    a11yName: label + (mixed ? ", " + Ae.say.mixed : (valueText !== "" ? ", " + valueText : ""))

    Rectangle {
        id: well
        width: parent.width
        height: Ae.hControl
        radius: Ae.rControl
        antialiasing: true
        color: sel.wellBody
        border.width: sel.error || sel.chosen ? sel.hair : 0
        border.color: sel.error ? Ae.ink("danger", sel.wellBody) : (Ae.contrastTheme ? Ae.ink("text1", sel.wellBody) : Ae.chosenEdge)
    }
    AeText {
        id: lab
        visible: sel.label !== ""
        x: Ae.sp8
        y: (Ae.hControl - lineHeight) / 2
        text: sel.label
        elide: Text.ElideNone
        color: Ae.ink(sel.disabled ? "text4" : "text2", sel.wellBody)
    }
    // v6: a value that does not fit is cut between words or items ("TIFF 16-bit, LZW…"), never mid-word, and
    // the whole value is the tooltip; Mixed when the checked images differ
    property bool mixed: false
    readonly property string wholeValue: Ae.nb(sel.busy ? "Reading…" : (sel.mixed ? Ae.say.mixed : sel.valueText))
    FontMetrics { id: selMeter; font: Ae.font("body", sel.tabularValue) }
    AeText { id: selProbe; visible: false; tabular: sel.tabularValue; text: sel.wholeValue; elide: Text.ElideNone }
    readonly property real selScale: wholeValue !== "" && selMeter.advanceWidth(wholeValue) > 0 ? selProbe.implicitWidth / selMeter.advanceWidth(wholeValue) : 1
    AeText {
        id: valueWord
        x: lab.visible ? lab.x + lab.implicitWidth + Ae.sp12 : Ae.sp8
        y: (Ae.hControl - lineHeight) / 2
        width: sel.width - x - Ae.sp8 - Ae.icon - Ae.sp4
        horizontalAlignment: lab.visible ? Text.AlignRight : Text.AlignLeft
        tabular: sel.tabularValue
        fullTextElsewhere: true
        shortened: text !== sel.wholeValue
        text: selProbe.implicitWidth <= width + 0.5 ? sel.wholeValue : Ae.elideWords(sel.wholeValue, width, function (s) { return selMeter.advanceWidth(s) * sel.selScale + 1 })
        color: Ae.ink(sel.disabled ? "text4" : (sel.busy || sel.mixed ? "text2" : (sel.error ? "danger" : "text1")), sel.wellBody)
    }
    AeIcon {
        anchors.right: well.right
        anchors.rightMargin: Ae.sp8
        y: (Ae.hControl - Ae.icon) / 2
        iconName: sel.busy ? "working" : (sel.chosen ? "chevronUp" : "chevronDown")
        color: sel.disabled ? Ae.ink("text4", sel.wellBody)
               : Ae.ink(sel.hovered || sel.chosen || sel.down || sel.kbFocus ? "text1" : "text2", sel.wellBody)
    }
    AeMessageLine {
        id: message
        visible: sel.showLine
        y: Ae.hControl + Ae.sp4
        width: sel.width
        ground: sel.restGround
        text: sel.errorText
        kind: sel.errorKind
    }
    AeFocusRing { target: well; shown: sel.kbFocus }
}
