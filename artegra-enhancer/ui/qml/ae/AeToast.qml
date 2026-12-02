import QtQuick

// Toast: bottom-centre of the canvas, 16 px above the status row, one at a time, never over the
// table or the navigator. A float, 40 tall: the words in 13 px text1, then Undo when the act can be undone, then
// close. An Undo toast leaves after 10 s or when the state it describes changes; hovering or focusing it holds it.
// Undo stays in Edit and on Ctrl+Z, so the toast is a second door, never the only one. Fades in 100 ms, out 80 ms.
// Undo is a secondary button with a body at rest, so it reads as a control beside the words.
// A toast never runs past the canvas: maxWidth is the canvas width less 32. Words that do not fit wrap to a
// second line and the toast grows to 56, and to a third at 72 (v6b:qa-fix-1, a start's refusal names a folder, and two
// lines cut the cause and what to do after a long path); past three lines they end in an ellipsis, and the whole
// sentence is the toast's tooltip and accessible name.
AeControl {
    id: toast
    property string text: ""
    property string actionText: ""
    property bool shown: true
    property real maxWidth: 640
    readonly property string shownText: Ae.nb(text)
    readonly property real chrome: Ae.sp16 + (actionText !== "" ? Ae.sp12 + act.width : 0) + Ae.sp4 + Ae.hControl + Ae.sp4
    // lines set by meaning: sentences first, so "Their results stay in the Enhanced folder." is
    // never left with "folder." alone; the toast is as wide as its widest line
    FontMetrics { id: toastMeter; font: Ae.font("body") }
    readonly property real drawScale: shownText !== "" && toastMeter.advanceWidth(shownText) > 0 ? probe.implicitWidth / toastMeter.advanceWidth(shownText) : 1
    readonly property string setText: Ae.setLines(shownText, maxWidth - chrome - 0.5, function (s) { return toastMeter.advanceWidth(s) * toast.drawScale })
    AeText { id: setProbe; visible: false; text: toast.setText; elide: Text.ElideNone }
    readonly property real wordRoom: Math.max(80, Math.min(Math.ceil(setProbe.implicitWidth) + 1, maxWidth - chrome))
    signal actionTriggered()
    signal dismissed()
    activeFocusOnTab: false
    keyActivates: false
    tip: word.truncated ? text : ""
    implicitWidth: Math.ceil(chrome + wordRoom)
    implicitHeight: word.lineCount > 2 ? 72 : (word.lineCount > 1 ? 56 : 40)
    width: implicitWidth
    height: implicitHeight
    AeText { id: probe; visible: false; text: toast.shownText; elide: Text.ElideNone }   // measured as drawn
    opacity: shown ? 1 : 0
    visible: opacity > 0
    Behavior on opacity { NumberAnimation { duration: toast.shown ? Ae.durFloatIn : Ae.durFloatOut } }
    Accessible.role: Accessible.AlertMessage
    a11yName: text

    AeFloat { anchors.fill: parent }
    AeText {
        id: word
        x: Ae.sp16
        width: toast.wordRoom
        anchors.verticalCenter: parent.verticalCenter
        text: toast.setText
        color: Ae.ink("text1", Ae.float)
        objectName: "toastWords"
        wrapMode: Text.Wrap
        maximumLineCount: 3
        fullTextElsewhere: true
    }
    AeButton {
        id: act
        visible: toast.actionText !== ""
        x: word.x + toast.wordRoom + Ae.sp12
        anchors.verticalCenter: parent.verticalCenter
        kind: "secondary"
        onFloat: true
        text: toast.actionText
        forceHover: toast.forceHover
        forcePressed: toast.forcePressed
        forceFocus: toast.forceFocus
        onActivated: toast.actionTriggered()
    }
    AeIconButton {
        anchors.right: parent.right
        anchors.rightMargin: Ae.sp4
        anchors.verticalCenter: parent.verticalCenter
        iconName: "close"
        label: "Dismiss"
        onFloat: true
        onActivated: { toast.shown = false; toast.dismissed() }
    }
}
