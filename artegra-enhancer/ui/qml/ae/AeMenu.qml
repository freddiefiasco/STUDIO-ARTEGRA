import QtQuick

// Menu and context menu: a float (float body, 1 px floatEdge, 8 px corners, one shadow) holding 32 px items
// inside a 4 px inset, separators as one floatEdge hairline. model: [{ text, key, checkable, checked, disabled,
// reason, danger, submenu, separator }]. Up and Down move the highlight past separators; like Windows' own menus they
// stop on disabled items too, which light and show their reason beside the menu but do not act. Home and End
// jump, Enter or Space chooses an available item, Right opens a submenu, Esc and Left close (Esc closes the topmost
// float first). The layer that holds it fades it in over Ae.durFloatIn and out over Ae.durFloatOut, opacity only
// (the screens' MenuLayer; this line claimed a fade that nothing ran).
FocusScope {
    id: menu
    property var model: []
    property int highlighted: -1
    property real minWidth: Ae.menuMinWidth
    property int tipIndex: -1
    property int pressedIndex: -1
    // the highlight came from the keys: the lit item draws the inset ring as well as its body. The host's key
    // filter sets keyboard mode; a board that shows the keyboard on a menu sets this itself.
    property bool keyboard: Ae.keyboardMode
    // false once the menu is closing: no item's reason or hint stays up after it; the layer that
    // holds the menu binds it to its own open state
    property bool live: true
    signal chosen(int index)
    signal closeRequested()
    signal submenuRequested(int index)
    readonly property int count: model ? model.length : 0
    // a menu is as wide as its longest item (words, the 24 px gap, its key), so no item is cut; at most 480
    // measured as Text draws them (D15): font metrics scaled by the ratio the items' words show drawn
    readonly property var itemTexts: { var t = [], k = []; for (var i = 0; i < count; ++i) { if (model[i].separator) continue; t.push(model[i].text || ""); if (model[i].key) k.push(model[i].key) } return { t: t.join(" "), k: k.join(" ") } }
    readonly property real bodyScale: itemTexts.t !== "" && fmBody.advanceWidth(itemTexts.t) > 0 ? bodyProbe.implicitWidth / fmBody.advanceWidth(itemTexts.t) : 1
    readonly property real metaScale: itemTexts.k !== "" && fmMeta.advanceWidth(itemTexts.k) > 0 ? metaProbe.implicitWidth / fmMeta.advanceWidth(itemTexts.k) : 1
    readonly property real contentW: {
        var w = 0
        for (var i = 0; i < count; ++i) {
            var it = model[i]
            if (it.separator) continue
            if (it.heading) { w = Math.max(w, Ae.sp8 + Math.ceil(fmMeta.advanceWidth(it.heading) * metaScale) + Ae.sp8); continue }
            w = Math.max(w, 32 + Math.ceil(fmBody.advanceWidth(it.text || "") * bodyScale) + Ae.sp24
                            + (it.submenu ? Ae.icon + Ae.sp8 : (it.key ? Math.ceil(fmMeta.advanceWidth(it.key) * metaScale) + Ae.sp12 : Ae.sp8)))
        }
        return w
    }
    width: Math.min(480, Math.max(minWidth, contentW + 8))
    height: col.height + 8
    Accessible.role: Accessible.PopupMenu

    function usable(i) { return i >= 0 && i < count && !model[i].separator && !model[i].heading && !model[i].disabled }
    function reachable(i) { return i >= 0 && i < count && !model[i].separator && !model[i].heading }
    function move(dir) {
        for (var n = 0, i = highlighted; n < count; ++n) {
            i = (i + dir + count) % count
            if (reachable(i)) { highlighted = i; return }
        }
    }
    Keys.onDownPressed: move(1)
    Keys.onUpPressed: move(-1)
    Keys.onPressed: (e) => {
        if (e.key === Qt.Key_Home) { highlighted = -1; move(1); e.accepted = true }
        else if (e.key === Qt.Key_End) { highlighted = 0; move(-1); e.accepted = true }
        else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter || e.key === Qt.Key_Space) { if (usable(highlighted)) chosen(highlighted); e.accepted = true }
        else if (e.key === Qt.Key_Right && usable(highlighted) && model[highlighted].submenu) { submenuRequested(highlighted); e.accepted = true }
        else if (e.key === Qt.Key_Escape || e.key === Qt.Key_Left) { closeRequested(); e.accepted = true }
    }

    FontMetrics { id: fmBody; font: Ae.font("body") }
    FontMetrics { id: fmMeta; font: Ae.font("meta") }
    AeText { id: bodyProbe; visible: false; text: menu.itemTexts.t; elide: Text.ElideNone }
    AeText { id: metaProbe; visible: false; role: "meta"; text: menu.itemTexts.k; elide: Text.ElideNone }
    AeFloat { anchors.fill: parent }
    Column {
        id: col
        x: 4
        y: 4
        Repeater {
            model: menu.count
            Item {
                id: slot
                required property int index
                readonly property var it: menu.model[index]
                width: menu.width - 8
                height: it.separator ? 9 : (it.heading ? Ae.hMenuHeading : Ae.hMenuItem)
                Rectangle { visible: !!slot.it.separator; y: 4; width: parent.width; height: 1; color: Ae.floatEdge }
                AeText {
                    visible: !!slot.it.heading
                    x: Ae.sp8
                    anchors.bottom: parent.bottom
                    anchors.bottomMargin: Ae.sp4
                    role: "meta"
                    text: slot.it.heading || ""
                    color: Ae.ink("text3", Ae.float)
                    elide: Text.ElideNone
                }
                AeMenuItem {
                    visible: !slot.it.separator && !slot.it.heading
                    width: parent.width
                    text: slot.it.text || ""
                    key: slot.it.key || ""
                    checkable: !!slot.it.checkable
                    chosen: !!slot.it.checked
                    submenu: !!slot.it.submenu
                    danger: !!slot.it.danger
                    disabled: !!slot.it.disabled
                    disabledReason: slot.it.reason || ""
                    // an available item may carry a hint (what a Look does), shown beside the menu while it is lit
                    tip: slot.it.hint || ""
                    showTip: menu.live && (menu.tipIndex === slot.index || ((!!slot.it.disabled || !!slot.it.hint) && menu.highlighted === slot.index))
                    highlighted: menu.highlighted === slot.index
                    keyboardLit: menu.keyboard
                    forcePressed: menu.pressedIndex === slot.index
                    activeFocusOnTab: false
                    onActivated: menu.chosen(slot.index)
                }
            }
        }
    }
}
