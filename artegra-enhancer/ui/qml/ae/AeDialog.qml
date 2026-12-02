import QtQuick

// Dialog: modal over the scrim (AeScrim, black at 60 %), a float 440 wide for a question or 640 for a form,
// 24 px padding, the title in 18/600, then the message, then the screen's own content (content: [...]), then the foot,
// right-aligned: the secondary actions, then the last action. In 160 ms with an 8 px rise, out in 100 ms; under Reduce
// motion, no rise.
// The foot rule (one rule, every board): a dialog that starts or saves something ends in the white primary. A
// confirmation that loses work (Stop batch, Uninstall, Remove) has no white body: its acts are the safe secondary
// ("Keep working", "Cancel") and the danger act, and focus opens on the safe one (focusIndex). A choice whose safe
// answer keeps the work going (the close prompt: "Finish in the background") ends in that answer as the white primary,
// with focus, beside the danger act and the secondary that stays put.
// errorKind: an act that did not happen is the failed kind (the X in danger); a request that can't be
// made as asked is refused (the warning glyph in danger). The census holds the sentence to one glyph.
// Focus (WCAG 2.4.3, gate G5; proved by tests/ae_probe.py keys):
//   - while open and shown, the dialog is registered with Ae (pushModal), so Tab and Shift+Tab from any control go to
//     cycle() and wrap inside it; the page behind is out of the tab chain; a hidden dialog never takes Tab;
//   - focus moves to the focusIndex action (default: the last) whenever the dialog opens, both when it is created
//     open (a Loader) and when a dialog declared once is reopened by setting open to true;
//   - Esc closes the topmost tooltip first, then a menu (menus take it themselves), then the dialog; focus returns to
//     the control that opened it (opener).
// The state properties act on the last action: hover, press and focus it; disabled gives it its reason; busy shows
// its busy words; error shows errorText above the foot in the danger tone, never cut (it wraps).
AeControl {
    id: dlg
    stateWords: busy ? (actions.length > 0 ? (actions[actions.length - 1].busyText || actions[actions.length - 1].text) : "") : (error ? errorText : "")
    property string title: ""
    property string message: ""
    property bool runningMessage: false    // the message set as running text to the dialog's measure (Ae.setRunning; v3)
    property bool form: false
    property var actions: []            // [{ text, kind, value, busyText }]; the last is the act the state properties drive
    property int focusIndex: -1         // the action that has focus on open (default: the last; the safe one for losses)
    property Item opener: null
    property alias content: slot.data
    property bool open: true
    readonly property bool isAeDialog: true
    readonly property bool aeSaid: error && errorText !== ""
    readonly property string saidText: errorText
    readonly property string saidGlyph: Ae.kindGlyph(errorKind)
    readonly property string saidTone: Ae.kindTone(errorKind) === "danger" ? "danger" : "plain"
    signal chose(var value)
    signal rejected()
    activeFocusOnTab: false
    keyActivates: false
    ownTip: false
    implicitWidth: form ? Ae.dialogForm : Ae.dialogQuestion
    implicitHeight: panel.height
    width: implicitWidth
    height: implicitHeight
    Accessible.role: Accessible.Dialog
    a11yName: title

    function actionButton(i) { return foot.itemAt(i) }
    function focusDefault() {
        if (!modalActive) return
        var b = actionButton(focusIndex >= 0 ? focusIndex : actions.length - 1)
        if (b) b.forceActiveFocus(Qt.TabFocusReason)
        // a question that can lose work shows which answer Enter gives: its safe choice wears the focus ring at rest,
        // until a pointer press (P2-2, v3's focused Keep working looked like Stop batch)
        if (b && focusIndex >= 0) Ae.noteKeyboard()
    }
    function close(value) {
        open = false
        if (opener) opener.forceActiveFocus(Qt.OtherFocusReason)
        if (value === undefined) rejected(); else chose(value)
    }
    function onEscape() { if (!open) return false; close(); return true }
    function focusables() {
        var out = [], stack = [panel]
        while (stack.length) {
            var it = stack.shift()
            if (it !== panel && it.visible && it.activeFocusOnTab && it.enabled) out.push(it)
            for (var i = 0; i < it.children.length; ++i) stack.push(it.children[i])
        }
        return out
    }
    function cycle(dir) {
        var list = focusables(), at = -1
        for (var i = 0; i < list.length; ++i) if (list[i].activeFocus) at = i
        if (!list.length) return
        var next = at < 0 ? (dir > 0 ? 0 : list.length - 1) : (at + dir + list.length) % list.length
        list[next].forceActiveFocus(dir > 0 ? Qt.TabFocusReason : Qt.BacktabFocusReason)
    }
    // A dialog is modal only while it is open and shown: one declared once and hidden (visible: false) never takes Tab
    readonly property bool modalActive: open && visible
    onModalActiveChanged: {
        if (modalActive) { Ae.pushModal(dlg); Qt.callLater(focusDefault) }
        else Ae.popModal(dlg)
    }
    Component.onCompleted: if (modalActive) { Ae.pushModal(dlg); Qt.callLater(focusDefault) }
    Component.onDestruction: Ae.popModal(dlg)

    Item {
        id: panel
        objectName: "dialogFrame"            // the frame the screens' dialog-fit report measures
        width: dlg.width
        height: inner.height + 2 * Ae.sp24
        opacity: dlg.open ? 1 : 0
        y: dlg.open ? 0 : Ae.dialogRise
        Behavior on opacity { NumberAnimation { duration: dlg.open ? Ae.durDialogIn : Ae.durDialogOut; easing.type: Easing.BezierSpline; easing.bezierCurve: Ae.ease } }
        Behavior on y { NumberAnimation { duration: Ae.durDialogIn; easing.type: Easing.BezierSpline; easing.bezierCurve: Ae.ease } }
        AeFloat { anchors.fill: parent }
        Column {
            id: inner
            x: Ae.sp24
            y: Ae.sp24
            width: dlg.width - 2 * Ae.sp24
            spacing: Ae.sp12
            AeLines { role: "heading"; words: dlg.title; width: parent.width; wrapMode: Text.Wrap; elide: Text.ElideNone; color: Ae.ink("text1", Ae.float) }
            AeLines {
                visible: dlg.message !== ""
                running: dlg.runningMessage
                words: Ae.nb(dlg.message)
                color: Ae.ink("text2", Ae.float)
                width: parent.width
                wrapMode: Text.Wrap
                elide: Text.ElideNone
            }
            Item { id: slot; width: parent.width; height: childrenRect.height; visible: { for (var i = 0; i < children.length; ++i) if (children[i].height > 0) return true; return false } }
            Row {
                visible: dlg.error && dlg.errorText !== ""
                spacing: Ae.sp8
                AeIcon { iconName: Ae.kindGlyph(dlg.errorKind); color: Ae.ink(Ae.kindTone(dlg.errorKind), Ae.float); y: 1 }
                AeLines { words: Ae.nb(dlg.errorText); color: Ae.ink("danger", Ae.float); mustShow: true; width: inner.width - Ae.icon - Ae.sp8; wrapMode: Text.Wrap; elide: Text.ElideNone }
            }
            Item { width: 1; height: Ae.sp4 }
            Row {
                anchors.right: parent.right
                spacing: Ae.sp8
                Repeater {
                    id: foot
                    model: dlg.actions.length
                    AeButton {
                        required property int index
                        readonly property bool lastAction: index === dlg.actions.length - 1
                        objectName: "dialogAction" + index
                        // a dialog whose only act is Close draws it secondary
                        kind: dlg.actions.length === 1 && dlg.actions[index].text === "Close" ? "secondary" : (dlg.actions[index].kind || (lastAction ? "primary" : "secondary"))
                        onFloat: true
                        text: dlg.actions[index].text
                        busyText: dlg.actions[index].busyText || ""
                        forceHover: lastAction && dlg.forceHover
                        forcePressed: lastAction && dlg.forcePressed
                        forceFocus: dlg.forceFocus && (dlg.focusIndex >= 0 ? dlg.focusIndex === index : lastAction)
                        disabled: lastAction && dlg.disabled
                        disabledReason: lastAction ? dlg.disabledReason : ""
                        showTip: lastAction && dlg.disabled && dlg.showTip
                        busy: lastAction && dlg.busy
                        onActivated: dlg.close(dlg.actions[index].value)
                    }
                }
            }
        }
    }
}
