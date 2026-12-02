import QtQuick
import "../ae"

// Every menu the window opens (the menu bar's four, the row menu, the status row's View, Zoom, Add and More menus, the
// batch menu, the mode's name menu): one layer over the window, one AeMenu at a time plus one submenu. A click outside
// closes it, Esc closes it (the submenu first), Left closes a submenu; focus returns to what opened it.
// items: [{ text, key, disabled, reason, separator, checkable, checked, danger, submenu: [items], act: function }]
//
// Placement: a menu opens from its trigger, never from a guessed point. The caller
// gives the trigger's rectangle (the control a person clicked, or the pointer as a 0 x 0 rectangle for a right-click)
// and which side it prefers. The menu's x and y are bindings on that rectangle, the window's size and the menu's
// height as its items make it (counted from the model, so a menu laid out for the first time in a process is placed by
// its true height, not by the 8 px it measures before its rows exist). It opens on the preferred side when it fits
// with an 8 px margin, flips to the other side when it does not, and is held inside the window with the same margin.
// A submenu opens to the right of its item and flips to the left at the window's edge.
Item {
    id: layer
    anchors.fill: parent
    // a menu fades in over 100 ms and out over 80 ms, opacity only (v4 showed and hid it at once); while it fades out it
    // takes no click, so a press reaches what is under it
    visible: open || fade > 0
    opacity: fade
    property real fade: 0
    readonly property var motion: ({ opacity: Math.round(fade * 100) / 100 })
    NumberAnimation on fade { id: fadeAnim; running: false; easing.type: Easing.BezierSpline; easing.bezierCurve: Ae.ease }
    property bool open: false
    property var items: []
    property var subItems: []
    property Item opener: null
    property int barIndex: -1               // the menu bar title that owns this menu, or -1
    property bool keyboardOpened: false
    readonly property bool moving: fadeAnim.running
    // the trigger's rectangle in this layer's coordinates, the side the menu prefers and its edge alignment
    property rect anchorRect: Qt.rect(0, 0, 0, 0)
    property string prefer: "below"         // below | above
    property string align: "start"          // start: the menu's left edge on the trigger's; end: right edges line up
    property int subRow: -1
    readonly property real margin: Ae.sp8
    readonly property alias menu: main
    readonly property alias submenu: sub
    signal closed()
    signal barMove(int dir)
    onOpenChanged: {
        Ae.menuOpen = open
        fadeAnim.stop()
        fadeAnim.from = fade
        fadeAnim.to = open ? 1 : 0
        fadeAnim.duration = open ? Ae.durFloatIn : Ae.durFloatOut
        if (fadeAnim.duration > 0) fadeAnim.start(); else fade = open ? 1 : 0
    }

    // a menu's height as its model makes it: 4 px inset above and below, 32 px items, 9 px separators
    function naturalHeight(list) {
        var h = 8
        for (var k = 0; list && k < list.length; ++k) h += list[k].separator ? 9 : (list[k].heading ? Ae.hMenuHeading : Ae.hMenuItem)
        return h
    }
    function placeX(w, a, alignTo) {
        var x = alignTo === "end" ? a.x + a.width - w : a.x
        return Math.round(Math.max(margin, Math.min(x, layer.width - w - margin)))
    }
    function placeY(h, a, side) {
        var below = a.y + a.height, above = a.y - h
        var fitsBelow = below + h <= layer.height - margin, fitsAbove = above >= margin
        var y
        if (side === "above") y = fitsAbove ? above : (fitsBelow ? below : above)
        else y = fitsBelow ? below : (fitsAbove ? above : below)
        return Math.round(Math.max(margin, Math.min(y, layer.height - h - margin)))
    }
    // where the menu is now and where its trigger is, for the capture's containment and anchoring check (G6)
    function report() {
        if (!open) return null
        return { menu: [main.x, main.y, main.width, naturalHeight(items)], anchor: [anchorRect.x, anchorRect.y, anchorRect.width, anchorRect.height],
                 sub: sub.visible ? [sub.x, sub.y, sub.width, naturalHeight(subItems)] : null, prefer: prefer, window: [layer.width, layer.height] }
    }

    // a menu at a point (a right-click): the point is a 0 x 0 trigger
    function show(list, x, y, opener, fromKeyboard, barIndex) {
        open_(list, Qt.rect(x, y, 0, 0), "below", "start", opener, fromKeyboard, barIndex)
    }
    // a menu from a control: under it when there is room, else above it (or above first when below is false)
    // a select's list under its field, at least as wide as the field (a list narrower than its field read as an
    // unstyled default)
    property real triggerMin: 0
    function showUnder(list, item, fromKeyboard) {
        showAt(list, item, fromKeyboard, true, false)
        triggerMin = item.width
    }
    function showAt(list, item, fromKeyboard, below, alignEnd) {
        var p = item.mapToItem(layer, 0, 0)
        open_(list, Qt.rect(p.x, p.y, item.width, item.height), below === false ? "above" : "below", alignEnd ? "end" : "start",
              item, fromKeyboard, -1)
    }
    // a menu from a rectangle in an item's coordinates (a row's "⋯", a band's button)
    function showFrom(list, item, rx, ry, rw, rh, side, alignTo, opener, fromKeyboard) {
        var p = item.mapToItem(layer, rx, ry)
        open_(list, Qt.rect(p.x, p.y, rw, rh), side || "below", alignTo || "start", opener || item, fromKeyboard, -1)
    }
    function open_(list, rect, side, alignTo, opener, fromKeyboard, barIndex) {
        triggerMin = 0
        items = list
        subItems = []
        subRow = -1
        anchorRect = rect
        prefer = side
        align = alignTo
        layer.opener = opener || null
        layer.barIndex = barIndex === undefined ? -1 : barIndex
        keyboardOpened = !!fromKeyboard
        open = true
        main.highlighted = -1
        if (fromKeyboard) main.move(1)
        sub.visible = false
        main.forceActiveFocus()
    }
    function close() {
        if (!open) return
        open = false
        sub.visible = false
        // the highlight goes with the menu, so no item's reason or hint is left up
        main.highlighted = -1
        sub.highlighted = -1
        if (opener) opener.forceActiveFocus(Qt.OtherFocusReason)
        closed()
    }
    function choose(list, i, fromSub) {
        if (!open) return                       // a press on a menu that is fading out acts on nothing
        var it = list[i]
        if (!it || it.separator || it.heading || it.disabled) return
        if (it.submenu && !fromSub) { openSub(i); return }
        close()
        if (it.act) Qt.callLater(it.act)
    }
    function openSub(i) {
        var it = items[i]
        subItems = it.submenu || []
        subRow = i
        sub.highlighted = -1
        sub.visible = true
        if (keyboardOpened) { sub.move(1); sub.forceActiveFocus() }
    }
    function mainCol(i) {
        var y = 4
        for (var k = 0; k < i; ++k) y += items[k].separator ? 9 : (items[k].heading ? Ae.hMenuHeading : Ae.hMenuItem)
        return y - 4
    }
    MouseArea {
        anchors.fill: parent
        enabled: layer.open
        acceptedButtons: Qt.AllButtons
        onPressed: layer.close()
        onWheel: (w) => w.accepted = true
    }
    AeMenu {
        id: main
        objectName: "openMenu"
        live: layer.open
        model: layer.items
        minWidth: Math.max(Ae.menuMinWidth, layer.triggerMin)
        x: layer.placeX(width, layer.anchorRect, layer.align)
        y: layer.placeY(layer.naturalHeight(layer.items), layer.anchorRect, layer.prefer)
        onChosen: (i) => layer.choose(layer.items, i, false)
        onSubmenuRequested: (i) => layer.openSub(i)
        onCloseRequested: layer.close()
        Keys.onLeftPressed: (e) => { if (layer.barIndex >= 0) { layer.barMove(-1); e.accepted = true } else layer.close() }
        Keys.onRightPressed: (e) => {
            if (main.usable(main.highlighted) && layer.items[main.highlighted].submenu) layer.openSub(main.highlighted)
            else if (layer.barIndex >= 0) layer.barMove(1)
            e.accepted = true
        }
        MouseArea {
            anchors.fill: parent
            hoverEnabled: true
            acceptedButtons: Qt.NoButton
            onPositionChanged: (m) => {
                var y = m.y - 4, at = -1
                for (var k = 0; k < layer.items.length; ++k) {
                    var h = layer.items[k].separator ? 9 : (layer.items[k].heading ? Ae.hMenuHeading : Ae.hMenuItem)
                    if (y >= 0 && y < h) { at = k; break }
                    y -= h
                }
                main.highlighted = at
                if (at >= 0 && layer.items[at].submenu && !layer.items[at].disabled) layer.openSub(at)
                else if (at >= 0) sub.visible = false
            }
        }
    }
    AeMenu {
        id: sub
        objectName: "openSubmenu"
        visible: false
        live: layer.open && visible
        model: layer.subItems
        // to the right of its item, flipped to the left when the window's edge is near
        readonly property real rightX: main.x + main.width - 4
        x: Math.round(rightX + width <= layer.width - layer.margin ? rightX : Math.max(layer.margin, main.x - width + 4))   // px: a submenu overlaps its menu by AeMenu's 4 px inset
        y: Math.round(Math.max(layer.margin, Math.min(main.y + (layer.subRow >= 0 ? layer.mainCol(layer.subRow) : 0),
                                                      layer.height - layer.naturalHeight(layer.subItems) - layer.margin)))
        onChosen: (i) => layer.choose(layer.subItems, i, true)
        onCloseRequested: { sub.visible = false; main.forceActiveFocus() }
    }
}
