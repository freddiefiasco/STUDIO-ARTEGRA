import QtQuick

// File table header cell: 40 tall, the label in 12/400 text2. A click sorts by the column; the sort is shown
// by a chevron, never by colour. Chosen = the column the table is sorted by (label text1 and the chevron). The Status
// header is a filter menu instead (All, Ready, Queued, Done, Failed with counts), shown with its value and a chevron
// down; chosen there means a filter other than All is on. Not busy, not an error: sorting and filtering are instant.
// A right-aligned heading ends where its values end, 12 px in from the column's right edge as the row's cells do, and
// its sort chevron sits before it, so sorting never moves the label off its values. The census measures
// the heading's right edge against its column's values (aeHead_<key>, aeCell_<key>).
AeControl {
    id: hc
    property string label: ""
    property string columnKey: ""
    property bool alignRight: false
    property bool ascending: true
    property bool filter: false
    property string filterValue: "All"
    readonly property bool body: (hovered && !blocked) || down
    readonly property color surface: down ? Ae.raised : (body ? Ae.hoverOver(Ae.panel) : Ae.panel)
    readonly property bool sortShown: filter || chosen
    width: 112
    implicitHeight: Ae.hRow
    height: implicitHeight
    Accessible.role: filter ? Accessible.ButtonMenu : Accessible.ColumnHeader
    a11yName: filter ? label + ", " + filterValue : label + (chosen ? (ascending ? ", sorted ascending" : ", sorted descending") : "")

    Rectangle { anchors.fill: parent; visible: hc.body; color: hc.surface }
    Row {
        anchors.verticalCenter: parent.verticalCenter
        x: hc.alignRight ? hc.width - width - Ae.sp12 : Ae.sp8
        spacing: Ae.sp4
        layoutDirection: hc.alignRight ? Qt.RightToLeft : Qt.LeftToRight
        AeText {
            objectName: hc.columnKey !== "" ? "aeHead_" + hc.columnKey : ""
            role: "meta"
            text: hc.filter ? hc.label + ": " + hc.filterValue : hc.label
            color: Ae.ink(hc.disabled ? "text4" : (hc.chosen || hc.body ? "text1" : "text2"), hc.surface)
            elide: Text.ElideNone
            tabular: true
            anchors.verticalCenter: parent.verticalCenter
        }
        AeIcon {
            visible: hc.sortShown
            iconName: hc.filter ? "chevronDown" : (hc.ascending ? "chevronUp" : "chevronDown")
            color: Ae.ink(hc.disabled ? "text4" : (hc.chosen || hc.body ? "text1" : "text3"), hc.surface)
            anchors.verticalCenter: parent.verticalCenter
        }
    }
    AeFocusRing { shown: hc.kbFocus; inset: true; targetRadius: 0 }
}
