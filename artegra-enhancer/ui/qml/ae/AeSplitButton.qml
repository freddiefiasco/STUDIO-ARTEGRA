import QtQuick
import QtQuick.Window

// Split button: the action, then a 24 px chevron cell that opens its menu (Add images, then Add a folder).
// The two parts share one body and every state; hover and press light only the part under the pointer. Compact form:
// the action shows its glyph only and names itself in the tooltip and to screen readers.
// error is not used: "3 files could not be read" is said where the result shows (the status row), never as a ring on
// the button. chosen is not used: it opens a dialog or a menu and has no on state.
AeControl {
    id: sb
    wordlessStates: true          // busy shows the working glyph; the status row says what is being added
    property string text: ""
    property string iconName: ""
    property bool compact: false
    property bool forceMenuHover: false
    property bool forceMenuPressed: false
    readonly property real dpr: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
    readonly property real hair: Ae.devPx("line", dpr) / dpr
    readonly property bool menuHot: forceMenuHover || menuArea.containsMouse
    readonly property bool menuDown: forceMenuPressed || (!blocked && menuArea.pressed)
    readonly property real actionWidth: compact ? Ae.hControl : Math.ceil(Ae.sp12 + Ae.icon + Ae.sp8 + word.implicitWidth + Ae.sp12)
    readonly property color actionBody: partBody(hovered && !menuHot, down && !menuDown)
    readonly property color menuBody: partBody(menuHot, menuDown)
    signal menuRequested()
    tip: compact ? text : ""
    implicitWidth: actionWidth + Ae.splitCell
    implicitHeight: Ae.hControl
    width: implicitWidth
    height: implicitHeight
    Accessible.role: Accessible.ButtonMenu
    a11yName: text

    function partBody(hot, pressed) {
        if (disabled) return Ae.secondaryBody(onFloat)
        if (pressed) return Ae.secondaryPressed(onFloat)
        if (hot && !busy) return Ae.secondaryHover(onFloat)
        return Ae.secondaryBody(onFloat)
    }
    Rectangle {
        x: 0; width: sb.actionWidth; height: parent.height
        radius: Ae.rControl; antialiasing: true
        color: sb.actionBody
        Rectangle { anchors.right: parent.right; width: Ae.rControl; height: parent.height; color: parent.color }
    }
    Rectangle {
        x: sb.actionWidth; width: Ae.splitCell; height: parent.height
        radius: Ae.rControl; antialiasing: true
        color: sb.menuBody
        Rectangle { anchors.left: parent.left; width: Ae.rControl; height: parent.height; color: parent.color }
    }
    // the divider: a short hairline in the designed scheme; in a contrast theme the control is one bordered button (the
    // 2 px button-text edge Windows draws) and the divider is its inner seam, top to bottom, so "+ | ⌄" never
    // reads as a plus beside a text cursor
    Rectangle {
        x: sb.actionWidth - (Ae.contrastTheme ? width / 2 : 0)
        y: Ae.contrastTheme ? 0 : 8
        width: Ae.contrastTheme ? Ae.devPx("bar", sb.dpr) / sb.dpr : sb.hair
        height: Ae.contrastTheme ? parent.height : parent.height - 16
        color: Ae.contrastTheme ? (sb.disabled ? Ae.ink("text4", sb.menuBody) : Ae.buttonEdge) : (sb.disabled ? Ae.line : Ae.floatEdge)
    }
    Rectangle {
        visible: Ae.contrastTheme
        anchors.fill: parent
        radius: Ae.rControl
        antialiasing: true
        color: "transparent"
        border.width: Ae.devPx("bar", sb.dpr) / sb.dpr
        border.color: sb.disabled ? Ae.ink("text4", Ae.band) : Ae.buttonEdge
    }
    Row {
        x: sb.compact ? (Ae.hControl - Ae.icon) / 2 : Ae.sp12
        anchors.verticalCenter: parent.verticalCenter
        spacing: Ae.sp8
        AeIcon {
            iconName: sb.busy ? "working" : sb.iconName
            anchors.verticalCenter: parent.verticalCenter
            color: sb.disabled ? Ae.ink("text4", sb.actionBody)
                   : Ae.ink((sb.hovered || sb.down || sb.kbFocus || sb.busy) && !sb.menuHot ? "text1" : "text3", sb.actionBody)
        }
        AeText {
            id: word
            visible: !sb.compact
            text: sb.text
            color: Ae.ink(sb.disabled ? "text4" : "text1", sb.actionBody)
            elide: Text.ElideNone
            anchors.verticalCenter: parent.verticalCenter
            height: lineHeight
        }
    }
    AeIcon {
        x: sb.actionWidth + (Ae.splitCell - Ae.icon) / 2
        anchors.verticalCenter: parent.verticalCenter
        iconName: "chevronDown"
        color: sb.disabled ? Ae.ink("text4", sb.menuBody) : Ae.ink(sb.menuHot || sb.menuDown ? "text1" : "text3", sb.menuBody)
    }
    MouseArea {
        id: menuArea
        x: sb.actionWidth; width: Ae.splitCell; height: parent.height
        hoverEnabled: true
        onPressed: Ae.notePointer()
        onClicked: if (!sb.blocked) sb.menuRequested()
    }
    Keys.onDownPressed: if (!blocked) menuRequested()
    // contrast themes: the part under the pointer draws the highlight outline
    Item { width: sb.actionWidth; height: parent.height
           AeHoverEdge { shown: sb.hovered && !sb.menuHot && !sb.down && !sb.blocked } }
    Item { x: sb.actionWidth; width: Ae.splitCell; height: parent.height
           AeHoverEdge { shown: sb.menuHot && !sb.menuDown && !sb.blocked } }
    AeFocusRing { shown: sb.kbFocus }
}
