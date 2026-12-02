import QtQuick

// The base of every interactive component: the eight states of the design system as properties, so a board, a test or a screen
// can show any of them without synthetic input. forceHover, forcePressed and forceFocus are for boards and tests only.
// A disabled control stays focusable and hoverable, so its reason reaches the pointer, the keyboard and screen readers
// (its accessible description). It does not act, and its accessible name ends in ", unavailable" (busy: ", busy"),
// because Qt reports a control as available unless it is disabled outright (probe: tests/ae_probe.py a11y).
// Components set a11yName, never Accessible.name, so that suffix cannot be lost.
// Keys every control owns:
//   Tab, Shift+Tab  turn keyboard mode on; while a modal dialog is open they go to that dialog's cycle() and are
//                   accepted, so focus never leaves it (probe: tests/ae_probe.py keys)
//   Esc             closes this control's tooltip and stops there; otherwise it goes on to a menu or a dialog
//   Space, Enter    activate, on release
FocusScope {
    id: control
    property bool aeBounds: true          // the board census checks that this control's words stay inside it
    property bool forceHover: false
    property bool forcePressed: false
    property bool forceFocus: false
    property bool disabled: false
    property string disabledReason: ""
    property bool chosen: false
    property bool busy: false
    property bool error: false
    property string errorText: ""
    // The error's reason is drawn at the item (a message line, the status cell, the dialog's line), never only in a
    // tooltip (P4; WCAG 3.3.1). A component that truly has no room for words sets errorInTip to add the
    // tooltip as a second door; the census fails an error state that draws no danger word or glyph.
    property bool errorInTip: false
    // The error's kind (Ae.kinds): "refused" (danger: the request can't be made as asked) or "limit"
    // (text2 with the warning glyph: a limit bites and the run goes ahead). One sentence keeps one kind everywhere.
    property string errorKind: "refused"
    // Busy and error must draw words: the census fails a busy or error state with no words in it, unless the
    // component says its state with a glyph and its tooltip (icon buttons) or a part (the progress bar).
    property bool wordlessStates: false
    // The words this control draws to say its busy or error state; the census checks they are drawn.
    property string stateWords: error ? errorText : ""
    property string tip: ""
    property bool showTip: false
    property bool tipBelow: true
    property bool tipBeside: false        // menu items: the tooltip sits beside the menu, never over the next row
    property bool tipLeft: false          // the panel's foot: the tooltip sits left of the panel, level with its owner
    property real tipX: 0                 // where a tooltip below or above starts, in this control (a row's name cell)
    property bool ownTip: true            // false when a child control carries the tooltip (a dialog's primary action)
    property bool tipDismissed: false
    property bool onFloat: false
    property bool keyActivates: true
    property bool keyDown: false
    property string a11yName: ""
    property int clickModifiers: 0
    // controlled: the screen owns the value (a model holds it), so a toggle says what was asked and keeps its binding;
    // the boards' stand-alone controls flip themselves (false, the default)
    property bool controlled: false       // the modifier keys of the last press (a screen's Ctrl+click and Shift+click)
    readonly property alias hoverArea: area
    readonly property alias tipFloat: tipPopup    // boards measure the tooltip's size to give it room
    readonly property bool hovered: forceHover || area.containsMouse
    readonly property bool blocked: disabled || busy
    readonly property bool down: forcePressed || (!blocked && (area.pressed || keyDown))
    readonly property bool kbFocus: forceFocus || (activeFocus && Ae.keyboardMode)
    readonly property string tipText: disabled ? disabledReason : (error && errorText !== "" && errorInTip ? errorText : tip)
    // while a menu is open only the menu's own tooltips show, as in Windows (the trigger's tip covered the band)
    // and only while the control itself is drawn: a tooltip never outlives its owner (the Look's hint stayed over the
    // status row after its menu had closed, because a tooltip's popup does not follow its owner's parents)
    readonly property bool tipShown: ownTip && visible && tipText !== "" && !tipDismissed && (showTip || hovered || kbFocus || tipPopup.tipHovered) && (!Ae.menuOpen || tipBeside || showTip)
    readonly property color restGround: Ae.groundOf(onFloat)
    signal activated()

    activeFocusOnTab: true
    Accessible.focusable: activeFocusOnTab
    Accessible.name: a11yName + (disabled ? ", unavailable" : (busy ? ", busy" : ""))
    Accessible.description: tipText !== "" ? tipText : (error ? errorText : "")
    Accessible.onPressAction: if (!blocked) activated()

    onHoveredChanged: tipDismissed = false
    onKbFocusChanged: tipDismissed = false
    onTipShownChanged: {
        if (tipShown) Ae.shownTipOwner = control
        else if (Ae.shownTipOwner === control) Ae.shownTipOwner = null
    }
    Component.onDestruction: if (Ae.shownTipOwner === control) Ae.shownTipOwner = null

    // Esc: a dialog overrides onEscape() to close itself; every other control lets the key go on to its parents.
    function onEscape() { return false }
    function isActivationKey(k) { return k === Qt.Key_Space || k === Qt.Key_Return || k === Qt.Key_Enter }
    Keys.onPressed: (e) => {
        if (Ae.spaceToPicture(e, true)) return
        // Ctrl or Alt with Enter or Space is a window shortcut (Ctrl+Enter opens the Upscale dialog), never a press
        if (keyActivates && !e.isAutoRepeat && isActivationKey(e.key) && !(e.modifiers & (Qt.ControlModifier | Qt.AltModifier))) { keyDown = true; e.accepted = true }
        // a held key repeats as press and release: a repeat is taken here, never passed on to a dialog's own Enter
        // (Enter held on Cancel started the batch)
        else if (keyActivates && keyDown && e.isAutoRepeat && isActivationKey(e.key)) e.accepted = true
    }
    Keys.onReleased: (e) => {
        if (Ae.spaceToPicture(e, false)) return
        if (keyActivates && keyDown && isActivationKey(e.key)) {
            e.accepted = true
            if (e.isAutoRepeat) return               // the key is still held: it acts when it is let go
            keyDown = false
            if (!blocked) activated()
        }
    }
    Keys.onTabPressed: (e) => { Ae.noteKeyboard(); e.accepted = Ae.routeTab(control, 1) }
    Keys.onBacktabPressed: (e) => { Ae.noteKeyboard(); e.accepted = Ae.routeTab(control, -1) }
    Keys.onEscapePressed: (e) => { e.accepted = Ae.dismissTip() || control.onEscape() }

    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: Qt.LeftButton
        onPressed: (mouse) => { control.clickModifiers = mouse.modifiers; Ae.notePointer(); if (control.activeFocusOnTab) control.forceActiveFocus(Qt.MouseFocusReason) }
        onClicked: if (!control.blocked) control.activated()
    }
    AeTooltip {
        id: tipPopup
        parent: control
        text: control.tipText
        forced: control.showTip
        below: control.tipBelow
        beside: control.tipBeside
        leftSide: control.tipLeft
        offsetX: control.tipX
        visible: control.tipShown
    }
}
