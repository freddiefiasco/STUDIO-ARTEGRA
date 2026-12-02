import QtQuick
import QtQuick.Window

// Text field: a 32 px canvas well with 4 px corners. An optional label sits inside at the left where the
// value is read; the placeholder is an example, never a label; an optional unit sits at the right in text3. Hover
// draws a 1 px chosenEdge; the focus ring shows while typing (text fields show it for pointer focus too).
// While the field is not being edited its value is shown, not the editor: a path elides by whole folders, keeping its
// share or drive and as many of its last folders as fit ("\\fileserver\…\Delivery\Enhanced"; path: true), and cuts
// inside a name only when the last folder alone does not fit; other values elide at the right, and a
// number groups its thousands ("7,680"; numeric).
// The whole value is the tooltip and the accessible description whenever it is cut.
// Error: a 1 px danger edge and the reason in a visible 12 px line under the well (AeMessageLine), kept in the
// accessible description; reserveLine keeps that line's room so nothing moves when it appears. Busy: the value is being
// checked (a folder, a name) and a working glyph sits at the right. Chosen is not used: a field's value is its state.
AeControl {
    id: fld
    stateWords: error ? errorText : (busy ? shownValue : "")
    property string label: ""
    property alias text: input.text
    property string placeholder: ""
    property string unit: ""
    property bool numeric: false
    property bool grouping: true          // false for a number that names something (Variation): no thousands commas
    property bool path: false
    property bool readOnly: false
    property bool reserveLine: false
    readonly property real dpr: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
    readonly property real hair: Ae.devPx("line", dpr) / dpr
    readonly property alias input: input
    // boards and tests only: the editor shown with its caret, and forceSelect [from, to] selected in it
    property bool forceEditing: false
    property var forceSelect: null
    onForceSelectChanged: if (forceSelect && forceSelect.length === 2) input.select(forceSelect[0], forceSelect[1])
    Component.onCompleted: {
        showValue()
        if (forceSelect && forceSelect.length === 2) input.select(forceSelect[0], forceSelect[1])
    }
    // The value a caller keeps elsewhere (a setting of the checked images, a dialog's number): the
    // field shows it while it is not being edited, and a change of it while the person types never replaces the typing
    // (v6's Description took its stored text back at each refresh of the images, every few seconds). What is typed is
    // taken (committed) on Enter or Return, when the focus leaves the field, and when the window calls commit() before
    // it acts (Upscale, Save copies), so a click elsewhere never leaves typed text on screen that nothing uses; the
    // field then shows the value again, as the caller kept it. A caller that binds `text` instead keeps the old way.
    property var value: undefined
    property int maxLength: 32767
    readonly property bool aeField: true
    signal committed(string text)
    property string shownBase: ""           // the text when editing began, or at the last commit
    function showValue() {
        if (value !== undefined && value !== null) input.text = String(value)
        shownBase = input.text
    }
    onValueChanged: if (!input.activeFocus) showValue()
    function commit() {
        if (readOnly) return
        var t = input.text
        if (t !== shownBase) committed(t)
        showValue()
    }
    readonly property bool editing: forceEditing || (input.activeFocus && !readOnly && !blocked)
    readonly property bool showLine: error && errorText !== ""
    readonly property string shownValue: numeric && grouping ? grouped(input.text) : (path ? segmentPath(input.text, valueW) : input.text)
    readonly property bool pathCut: path && shownValue !== input.text
    // whole-folder elision: the root (a share "\\server" or a drive "C:"), "…", then the most trailing folders that fit
    // FontMetrics reads design advances; the field draws natively, a few per cent wider, so every candidate is scaled by
    // the ratio the whole path shows between the two (fullProbe is the whole path as drawn), with 2 px to spare
    readonly property real drawScale: input.text !== "" && pathMeter.advanceWidth(input.text) > 0 ? fullProbe.implicitWidth / pathMeter.advanceWidth(input.text) : 1
    function drawnW(c) { return pathMeter.advanceWidth(c) * drawScale + 2 }
    function segmentPath(t, w) {
        if (t === "" || w <= 0 || fullProbe.implicitWidth <= w) return t
        var sep = t.indexOf("\\") >= 0 ? "\\" : "/"
        var lead = ""
        while (t.indexOf(sep, lead.length) === lead.length) lead += sep
        var parts = t.slice(lead.length).split(sep).filter(function (x) { return x !== "" })
        if (parts.length < 2) return t
        var root = lead + parts[0]
        for (var k = parts.length - 2; k >= 1; --k) {
            var c = root + sep + "…" + sep + parts.slice(parts.length - k).join(sep)
            if (drawnW(c) <= w) return c
        }
        return root + sep + "…" + sep + parts[parts.length - 1]
    }
    FontMetrics { id: pathMeter; font: Ae.font("body") }
    AeText { id: fullProbe; visible: false; text: fld.path ? input.text : ""; elide: Text.ElideNone }
    readonly property color wellBody: Ae.canvas
    signal accepted()
    function grouped(t) {
        var m = /^(-?)(\d+)(\.\d+)?$/.exec(t)
        if (!m) return t
        return m[1] + m[2].replace(/\B(?=(\d{3})+(?!\d))/g, ",") + (m[3] || "")
    }
    keyActivates: false
    errorInTip: false
    tip: display.truncated || pathCut ? input.text : ""
    width: Ae.panelContent
    implicitHeight: Ae.hControl + (showLine || reserveLine ? Ae.sp4 + (reserveLine ? Math.max(2 * Ae.lineOf("meta"), showLine ? message.height : 0) : message.height) : 0)
    height: implicitHeight
    Accessible.role: Accessible.EditableText
    a11yName: label !== "" ? label : placeholder
    Accessible.description: error && errorText !== "" ? errorText : (tipText !== "" ? tipText : input.text)
    onActiveFocusChanged: if (activeFocus && !blocked) input.forceActiveFocus()
    Connections {
        target: fld.hoverArea
        function onPressed(mouse) { if (!fld.blocked) input.forceActiveFocus(Qt.MouseFocusReason) }
    }

    Rectangle {
        id: well
        width: parent.width
        height: Ae.hControl
        radius: Ae.rControl
        antialiasing: true
        color: fld.wellBody
        border.width: fld.error || (fld.hovered && !fld.disabled && !fld.editing) ? fld.hair : 0
        border.color: fld.error ? Ae.ink("danger", fld.wellBody) : (Ae.contrastTheme ? Ae.ink("text1", fld.wellBody) : Ae.chosenEdge)
    }
    AeText {
        id: inside
        visible: fld.label !== ""
        x: Ae.sp8
        y: (Ae.hControl - lineHeight) / 2
        text: fld.label
        color: Ae.ink(fld.disabled ? "text4" : "text2", fld.wellBody)
        elide: Text.ElideNone
    }
    readonly property real valueX: inside.visible ? inside.x + inside.implicitWidth + Ae.sp12 : Ae.sp8
    readonly property real valueW: width - valueX - Ae.sp8 - (unit !== "" ? unitText.implicitWidth + Ae.sp4 : 0) - (busy ? Ae.icon + Ae.sp8 : 0)
    TextInput {
        id: input
        x: fld.valueX
        y: (Ae.hControl - height) / 2
        width: fld.valueW
        clip: true
        opacity: fld.editing ? 1 : 0
        readOnly: fld.readOnly || fld.blocked
        enabled: !fld.disabled
        // typed text runs from the left, as in every Windows text box; numbers and read-only values beside an inside
        // label keep the read-out's right edge (v4's typed preset name grew leftward)
        horizontalAlignment: fld.numeric || (inside.visible && fld.readOnly) ? TextInput.AlignRight : TextInput.AlignLeft
        color: Ae.ink(fld.error ? "danger" : "text1", fld.wellBody)
        selectionColor: Ae.accent
        selectedTextColor: Ae.onAccent
        persistentSelection: fld.forceEditing
        cursorVisible: fld.forceEditing || activeFocus
        font: Ae.font("body", fld.numeric)
        renderType: Ae.renderType
        activeFocusOnTab: false
        maximumLength: fld.maxLength
        onAccepted: fld.accepted()
        onEditingFinished: fld.commit()
        onActiveFocusChanged: { if (activeFocus) fld.shownBase = text; else fld.commit() }
        Keys.onPressed: (e) => { if (e.key === Qt.Key_Tab || e.key === Qt.Key_Backtab) e.accepted = false }
    }
    AeText {
        id: display
        visible: !fld.editing
        x: fld.valueX
        y: (Ae.hControl - lineHeight) / 2
        width: fld.valueW
        tabular: fld.numeric
        fullTextElsewhere: true
        elide: fld.path ? Text.ElideMiddle : Text.ElideRight
        horizontalAlignment: input.horizontalAlignment === TextInput.AlignRight ? Text.AlignRight : Text.AlignLeft
        text: input.text === "" ? fld.placeholder : fld.shownValue
        color: input.text === "" ? Ae.ink("text3", fld.wellBody)
               : Ae.ink(fld.disabled ? "text4" : (fld.error ? "danger" : "text1"), fld.wellBody)
    }
    AeText {
        visible: fld.editing && input.text === "" && fld.placeholder !== ""
        x: fld.valueX
        y: (Ae.hControl - lineHeight) / 2
        width: fld.valueW
        text: fld.placeholder
        color: Ae.ink("text3", fld.wellBody)
        horizontalAlignment: display.horizontalAlignment
    }
    AeText {
        id: unitText
        visible: fld.unit !== ""
        anchors.right: well.right
        anchors.rightMargin: Ae.sp8 + (fld.busy ? Ae.icon + Ae.sp8 : 0)
        y: (Ae.hControl - lineHeight) / 2
        text: fld.unit
        color: Ae.ink(fld.disabled ? "text4" : "text3", fld.wellBody)
        elide: Text.ElideNone
    }
    AeIcon {
        visible: fld.busy
        iconName: "working"
        color: Ae.ink("text3", fld.wellBody)
        anchors.right: well.right
        anchors.rightMargin: Ae.sp8
        y: (Ae.hControl - Ae.icon) / 2
    }
    AeMessageLine {
        id: message
        visible: fld.showLine
        y: Ae.hControl + Ae.sp4
        width: fld.width
        ground: fld.restGround
        text: fld.errorText
        kind: fld.errorKind
    }
    AeFocusRing { target: well; shown: fld.kbFocus || fld.editing }
}
