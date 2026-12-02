import QtQuick

// Menu item: 32 tall inside a menu's 4 px inset, the words in 13 px text1, the key at the right in 12 px
// text3 (every item shows its key), a tick column at the left for items that are on, a chevron for a submenu.
// Highlight: a floatHover body with 4 px corners. Under the keyboard (ringed: the menu's keyboard highlight, or
// keyboard focus) the item also draws the 2 px inset accent ring, so where the keyboard is never rests on a tone step
// alone (floatHover on float is 1.15:1; P1, WCAG 2.4.7): the ring is 11.0:1 on floatHover.
// A disabled item still takes the highlight when the keyboard is on it, as Windows' own menus do, so a keyboard user
// always sees where they are (P6, WCAG 2.4.7); its words stay text4 (lifted on the highlight body), it does
// not act, and its reason shows in a tooltip beside the menu, never over the next row. In a contrast theme that
// item is outlined (2 px window text) instead of filled, so its grey words stay on the window colour. Danger items (Remove)
// take danger words. Every tone is Ae.ink on the item's real body (highlightText on a contrast theme's highlight).
AeControl {
    id: mi
    property string text: ""
    property string key: ""
    property bool checkable: false
    property bool submenu: false
    property bool danger: false
    property bool highlighted: false
    property bool keyboardLit: false          // the menu's highlight came from the keyboard
    readonly property bool lit: highlighted || kbFocus || (hovered && !blocked)
    readonly property bool ringed: kbFocus || (highlighted && keyboardLit)
    // in a contrast theme an unavailable item under the keyboard is outlined, not filled, so its grey words stay legible
    readonly property bool outlined: Ae.contrastTheme && disabled && lit
    readonly property color surface: down ? Ae.raised : (lit && !outlined ? Ae.floatHover : Ae.float)
    width: Ae.menuMinWidth
    implicitHeight: Ae.hMenuItem
    height: implicitHeight
    onFloat: true
    tipBeside: true
    showTip: disabled && highlighted && disabledReason !== ""
    Accessible.role: Accessible.MenuItem
    a11yName: text
    Accessible.checkable: checkable
    Accessible.checked: chosen

    Rectangle {
        anchors.fill: parent
        radius: Ae.rControl
        antialiasing: true
        visible: mi.lit || mi.down
        color: mi.surface
        border.width: mi.outlined ? 2 : 0
        border.color: Ae.ink("text1", Ae.float)
    }
    AeIcon {
        visible: mi.chosen
        x: Ae.sp8
        anchors.verticalCenter: parent.verticalCenter
        iconName: "check"
        color: Ae.ink(mi.disabled ? "text4" : "text1", mi.surface)
    }
    AeText {
        x: 32
        anchors.verticalCenter: parent.verticalCenter
        width: mi.width - x - keyText.implicitWidth - Ae.sp24
        text: Ae.nb(mi.text)
        color: Ae.ink(mi.disabled ? "text4" : (mi.danger ? "danger" : "text1"), mi.surface)
    }
    AeText {
        id: keyText
        anchors.right: parent.right
        anchors.rightMargin: Ae.sp12
        anchors.verticalCenter: parent.verticalCenter
        role: "meta"
        text: mi.key
        visible: !mi.submenu && mi.key !== ""
        color: Ae.ink(mi.disabled ? "text4" : (mi.lit ? "text2" : "text3"), mi.surface)
        elide: Text.ElideNone
    }
    AeIcon {
        visible: mi.submenu
        anchors.right: parent.right
        anchors.rightMargin: Ae.sp8
        anchors.verticalCenter: parent.verticalCenter
        iconName: "chevronRight"
        color: Ae.ink(mi.disabled ? "text4" : (mi.lit ? "text1" : "text3"), mi.surface)
    }
    AeFocusRing { shown: mi.ringed && !mi.outlined; inset: true; ground: mi.surface }
}
