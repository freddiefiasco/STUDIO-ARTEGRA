import QtQuick
import QtQuick.Window
import "../ae"

// The shell of the screens' wide dialogs (Upscale, Save copies, Preferences, Update, About, Save support details):
// AeDialog's rules at a width a form with two columns needs. Modal over the scrim, a float
// with its title in 18/600 and a close button, the content, then one foot: a line of facts at the left (the batch's
// time and clock in S06) and the actions at the right, the secondary first and the white primary last.
// Focus (G5): registered with Ae while open, so Tab and Shift+Tab wrap inside it; focus opens on the focusIndex action
// (default the last) or on initialFocus; Esc closes it (after a tooltip or a menu) and focus returns to the opener.
FocusScope {
    id: dlg
    property string title: ""
    // the brand's lockup as the dialog's head in place of its title words (About: the three-block mark and the
    // wordmark, never a title over a grey wordmark); the title stays its accessible name
    property bool brandHead: false
    property string footNote: ""
    property var actions: []                 // [{ text, kind, value, disabled, reason }]
    property int focusIndex: -1
    property Item initialFocus: null
    property Item opener: null
    property bool open: false
    property bool closeButton: true
    property real dialogWidth: Ae.dialogForm
    property real bodyHeight: -1             // -1: the content's own height
    default property alias content: slot.data
    // Below the floor (at 960 x 540, 1080p at 200 %, the Upscale dialog's Output column ran past the window and
    // Preferences' and Save copies' buttons lay below their frames): the dialog is at most the
    // window less 16 px a side; its title row and its foot (the time line, Cancel, the primary) stay pinned, and the body
    // takes the room between them and scrolls, with its 4 px track shown and a rule over the foot. Content lays out at
    // panelWidth (the dialog as drawn), never at the nominal dialogWidth.
    readonly property real edge: Ae.sp16
    readonly property real panelWidth: Math.min(dialogWidth, width - 2 * edge)
    readonly property real bodyRoom: Math.max(Ae.hControl, height - 2 * edge - head.height - footRow.height)
    readonly property real naturalBody: bodyHeight >= 0 ? bodyHeight : slot.childrenRect.height
    readonly property bool bodyScrolls: naturalBody > bodyRoom + 0.5
    readonly property bool isAeDialog: true
    readonly property bool modalActive: open && visible
    readonly property bool moving: anim.running || fadeAnim.running
    // the dialog fades in with its 8 px rise and fades out (durDialogIn 160 and durDialogOut 100; v4 rose with its
    // opacity held at 1 and vanished at once). While it fades out it takes no input.
    property real fade: 0
    readonly property bool exiting: !open && fade > 0
    readonly property var motion: ({ opacity: Math.round(fade * 100) / 100, rise: Math.round(panel.rise * 10) / 10 })
    NumberAnimation on fade { id: fadeAnim; running: false; easing.type: Easing.BezierSpline; easing.bezierCurve: Ae.ease }
    onOpenChanged: {
        if (open) bodyBox.contentY = 0            // a dialog opens at the top of its body
        fadeAnim.stop()
        fadeAnim.from = fade
        fadeAnim.to = open ? 1 : 0
        fadeAnim.duration = open ? Ae.durDialogIn : Ae.durDialogOut
        if (fadeAnim.duration > 0) fadeAnim.start(); else fade = open ? 1 : 0
    }
    Component.onCompleted: if (open) fade = 1
    signal chose(var value)
    signal rejected()
    visible: open || exiting
    enabled: open
    opacity: fade
    width: parent ? parent.width : 0
    height: parent ? parent.height : 0
    Accessible.role: Accessible.Dialog
    Accessible.name: title

    function actionButton(i) { return foot.itemAt(i) }
    function focusDefault() {
        if (!modalActive) return
        if (initialFocus && initialFocus.visible) { initialFocus.forceActiveFocus(Qt.TabFocusReason); keepInView(initialFocus); return }
        var b = actionButton(focusIndex >= 0 ? focusIndex : actions.length - 1)
        if (b) b.forceActiveFocus(Qt.TabFocusReason)
        else panel.forceActiveFocus()
    }
    function close(value) {
        if (!open) return
        open = false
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
        keepInView(list[next])
        Ae.layoutTick++
    }
    // a focused control in a scrolled body is brought into view, 8 px clear of the pinned title and foot (the
    // panel's keepFocusInView rule)
    function keepInView(it) {
        if (!it || !bodyScrolls) return
        for (var a = it.parent; a; a = a.parent) if (a === slot) break
        if (!a) return
        var y = it.mapToItem(slot, 0, 0).y, top = bodyBox.contentY, room = bodyBox.height
        if (y < top + Ae.sp8) bodyBox.contentY = Math.max(0, y - Ae.sp8)
        else if (y + it.height > top + room - Ae.sp8) bodyBox.contentY = Math.min(bodyBox.contentHeight - room, y + it.height - room + Ae.sp8)
    }
    // focus goes back where it was when the dialog opened (or to its opener), never left on a hidden control
    property Item returnFocus: null
    onModalActiveChanged: {
        if (modalActive) { returnFocus = Window.activeFocusItem; Ae.pushModal(dlg); Qt.callLater(focusDefault) }
        else {
            Ae.popModal(dlg)
            Qt.callLater(restoreFocus)          // after the window behind is enabled again
        }
    }
    function restoreFocus() {
        var back = opener && opener.visible ? opener : (returnFocus && returnFocus.visible ? returnFocus : null)
        if (back) back.forceActiveFocus(Qt.OtherFocusReason)
        else if (Window.window && Window.window.contentItem) Window.window.contentItem.forceActiveFocus(Qt.OtherFocusReason)
    }
    Component.onDestruction: Ae.popModal(dlg)
    Keys.onEscapePressed: (e) => { e.accepted = Ae.dismissTip() || dlg.onEscape() }
    // Page Up and Page Down that no control takes scroll the dialog's body when it scrolls; a dialog with a list or a
    // page of its own says how it scrolls (pageScroll; nothing in a dialog scrolled from the keyboard)
    function scrollBody(dir) {
        if (!bodyScrolls) return false
        var room = Math.max(0, bodyBox.contentHeight - bodyBox.height)
        bodyBox.contentY = Math.max(0, Math.min(room, bodyBox.contentY + dir * Math.max(Ae.hControl, bodyBox.height - Ae.hControl)))
        return true
    }
    function pageScroll(dir) { return scrollBody(dir) }
    Keys.onPressed: (e) => {
        if ((e.key === Qt.Key_PageDown || e.key === Qt.Key_PageUp) && dlg.pageScroll(e.key === Qt.Key_PageDown ? 1 : -1)) e.accepted = true
    }

    AeScrim { anchors.fill: parent }
    Item {
        id: panel
        objectName: "dialogFrame"            // the frame the capture's dialog-fit report measures
        width: dlg.panelWidth
        height: head.height + bodyBox.height + footRow.height
        x: Math.round((dlg.width - width) / 2)
        y: Math.round((dlg.height - height) / 2) + rise
        property real rise: 0
        opacity: 1
        focus: true
        activeFocusOnTab: false
        NumberAnimation on rise { id: anim; running: false; from: Ae.dialogRise; to: 0; duration: Ae.durDialogIn; easing.type: Easing.BezierSpline; easing.bezierCurve: Ae.ease }
        Connections { target: dlg; function onOpenChanged() { if (dlg.open && Ae.dialogRise > 0) anim.restart() } }
        AeFloat { anchors.fill: parent }
        MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; onWheel: (w) => w.accepted = true }
        Item {
            id: head
            width: parent.width
            height: Ae.sp24 + 24 + Ae.sp16   // px: the title's 24 px line between its air
            AeText { visible: !dlg.brandHead; x: Ae.sp24; y: Ae.sp24; role: "heading"; text: dlg.title; color: Ae.ink("text1", Ae.float); width: parent.width - 2 * Ae.sp24 - Ae.hControl; elide: Text.ElideRight }
            Row {
                visible: dlg.brandHead
                x: Ae.sp24
                y: Ae.sp24
                spacing: Ae.sp12
                AeBrandmark { unit: Ae.sp8; color: Ae.ink("text1", Ae.float) }
                Image { source: Ae.wordmarkLight; sourceSize.height: Ae.sp16; height: Ae.sp16; fillMode: Image.PreserveAspectFit; smooth: true
                        anchors.verticalCenter: parent.verticalCenter; Accessible.ignored: true }
            }
            AeIconButton {
                visible: dlg.closeButton
                x: parent.width - Ae.sp16 - width
                y: Ae.sp16 + 2
                iconName: "close"
                label: "Close"
                onFloat: true
                ground: Ae.float
                onActivated: dlg.close()
            }
        }
        Flickable {
            id: bodyBox
            objectName: "dialogBody"
            y: head.height
            width: parent.width
            height: Math.min(dlg.naturalBody, dlg.bodyRoom)
            contentWidth: width
            contentHeight: dlg.naturalBody
            interactive: dlg.bodyScrolls
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            onContentYChanged: Ae.layoutTick++
            Item { id: slot; width: bodyBox.width; height: dlg.naturalBody }
        }
        // the body's track, whenever it runs past the room between the title and the foot
        AeScrollBar {
            x: parent.width - Ae.sp8 - Ae.scrollTrack    // its 4 px track 8 px in from the edge, clear of the content's 24 px margin
            y: bodyBox.y
            width: Ae.scrollTrack + 2
            height: bodyBox.height
            visible: dlg.bodyScrolls
            size: bodyBox.visibleArea.heightRatio
            position: bodyBox.visibleArea.yPosition
            onMoved: (p) => bodyBox.contentY = p * bodyBox.contentHeight
        }
        Item {
            id: footRow
            y: head.height + bodyBox.height
            width: parent.width
            height: Ae.sp16 + Ae.hControl + Ae.sp24
            Rectangle { width: parent.width; height: 1; color: Ae.floatEdge; visible: dlg.bodyHeight >= 0 || dlg.bodyScrolls }
            AeText {
                x: Ae.sp24
                y: Ae.sp16 + (Ae.hControl - height) / 2
                width: parent.width - 2 * Ae.sp24 - footActions.width - Ae.sp16
                text: Ae.nb(dlg.footNote)
                color: Ae.ink("text2", Ae.float)
                tabular: true
                elide: Text.ElideRight
            }
            Row {
                id: footActions
                x: parent.width - Ae.sp24 - width
                y: Ae.sp16
                spacing: Ae.sp8
                Repeater {
                    id: foot
                    model: dlg.actions.length
                    AeButton {
                        required property int index
                        readonly property var act: dlg.actions[index]
                        objectName: "dialogAction" + index
                        // one rule for every dialog: white is for the act that does the dialog's job (Start, Save
                        // copies, Download, Try again); a dialog whose only act is Close draws it secondary (v4's
                        // What's new and guides drew a lone Close white, About and Presets grey)
                        kind: dlg.actions.length === 1 && act.text === "Close" ? "secondary" : (act.kind || (index === dlg.actions.length - 1 ? "primary" : "secondary"))
                        onFloat: true
                        text: act.text
                        disabled: !!act.disabled
                        disabledReason: act.reason || ""
                        onActivated: if (act.keepOpen) dlg.chose(act.value); else dlg.close(act.value)
                    }
                }
            }
        }
    }
}
