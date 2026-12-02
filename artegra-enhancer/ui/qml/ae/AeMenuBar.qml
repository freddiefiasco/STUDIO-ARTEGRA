import QtQuick
import QtQuick.Window

// Menu bar: the first row of the client area, 32 tall, the panel tone with a hairline under it.
// Titles in 13 px text2 with 12 px padding; hover gives a band body and text1; the open menu's title takes a raised
// body. Alt or F10 focuses it; Left and Right move between titles, Down opens one. While one menu is open, hovering
// another title opens that one instead.
FocusScope {
    id: bar
    property var titles: ["File", "Edit", "View", "Help"]
    property int openIndex: -1
    property int hoverIndex: -1
    property int focusIndex: -1
    property int pressedIndex: -1
    readonly property real dpr: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
    signal openRequested(int index)
    function titleItem(i) { return titleRepeater.itemAt(i) }      // a title: the trigger its menu opens under
    width: 600
    height: Ae.hMenuBar
    Accessible.role: Accessible.MenuBar
    Accessible.name: "Menu bar"
    Keys.onLeftPressed: focusIndex = (focusIndex - 1 + titles.length) % titles.length
    Keys.onRightPressed: focusIndex = (focusIndex + 1) % titles.length
    Keys.onDownPressed: openRequested(Math.max(0, focusIndex))

    Rectangle { anchors.fill: parent; color: Ae.panel }
    Rectangle { y: parent.height - height; width: parent.width; height: Ae.devPx("line", bar.dpr) / bar.dpr; color: Ae.line }
    Row {
        x: Ae.sp4
        height: parent.height
        Repeater {
            id: titleRepeater
            model: bar.titles.length
            Item {
                id: t
                required property int index
                readonly property bool open: bar.openIndex === index
                readonly property bool hot: bar.hoverIndex === index || area.containsMouse
                width: word.implicitWidth + 2 * Ae.sp12
                height: bar.height
                Accessible.role: Accessible.MenuItem
                Accessible.name: bar.titles[index]
                Rectangle {
                    x: 0
                    y: 4
                    width: parent.width
                    height: parent.height - 8 - 1
                    radius: Ae.rControl
                    antialiasing: true
                    visible: t.open || t.hot || bar.pressedIndex === t.index
                    color: t.open || bar.pressedIndex === t.index ? Ae.raised : Ae.hoverOver(Ae.panel)
                }
                AeText {
                    id: word
                    anchors.centerIn: parent
                    text: bar.titles[t.index]
                    color: Ae.ink(t.open || t.hot ? "text1" : "text2", t.open || bar.pressedIndex === t.index ? Ae.raised : (t.hot ? Ae.hoverOver(Ae.panel) : Ae.panel))
                    elide: Text.ElideNone
                }
                MouseArea {
                    id: area
                    anchors.fill: parent
                    hoverEnabled: true
                    onClicked: bar.openRequested(t.index)
                    onContainsMouseChanged: if (containsMouse && bar.openIndex >= 0 && bar.openIndex !== t.index) bar.openRequested(t.index)
                }
                AeFocusRing { shown: bar.focusIndex === t.index && bar.openIndex < 0; inset: false; y: 4; height: parent.height - 9 }
            }
        }
    }
}
