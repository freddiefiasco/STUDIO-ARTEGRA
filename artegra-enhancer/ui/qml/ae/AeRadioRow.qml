import QtQuick
import QtQuick.Window

// Radio row: a 16 px round mark, the option in 13 px text1 and under it a one-line consequence in 12 px
// (text3, text2 on a body). On (chosen): an accent ring and dot. Off: a 1 px controlEdge ring (text3 on a body).
// The whole row is the hit area; hover gives it a body; arrows move between rows of one group (the screen's list).
// Tones come from Ae.ink on the row's real body: the consequence line is text2 on a float, and text1 on the pressed
// float row (raisedPressed), where text2 would be 4.36:1.
// Busy and error are not used: choosing an option never waits and cannot fail on its own.
AeControl {
    id: rr
    property string text: ""
    property string detail: ""
    readonly property int detailLines: detail !== "" ? detailText.lineCount : 0      // boards print it
    readonly property real dpr: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
    readonly property real hair: Ae.devPx("line", dpr) / dpr
    readonly property bool body: (hovered && !blocked) || down
    readonly property color surface: down ? Ae.secondaryPressed(onFloat) : (body ? Ae.quietHover(onFloat) : restGround)
    signal picked()
    onActivated: if (!chosen) { if (!controlled) chosen = true; picked() }
    width: Ae.panelContent
    implicitHeight: detail !== "" ? Math.max(56, detailText.y + detailText.height + 11) : Ae.hRow
    height: implicitHeight
    Accessible.role: Accessible.RadioButton
    a11yName: text
    Accessible.checkable: true
    Accessible.checked: chosen

    Rectangle {
        anchors.fill: parent
        radius: Ae.rControl
        antialiasing: true
        visible: rr.body
        color: rr.surface
    }
    Rectangle {
        id: mark
        x: Ae.sp8
        y: rr.detail !== "" ? 10 : (rr.height - Ae.check) / 2
        width: Ae.check
        height: Ae.check
        radius: Ae.check / 2
        antialiasing: true
        color: "transparent"
        border.width: rr.chosen ? Math.max(rr.hair, 1.5) : rr.hair
        border.color: rr.disabled ? Ae.ink("text4", rr.surface) : (rr.chosen ? Ae.ink("accent", rr.surface) : (rr.body ? Ae.ink("text1", rr.surface) : Ae.ink("edge", rr.surface)))
        Rectangle {
            visible: rr.chosen
            anchors.centerIn: parent
            width: 8
            height: 8
            radius: 4
            antialiasing: true
            color: rr.disabled ? Ae.ink("text4", rr.surface) : Ae.ink("accent", rr.surface)
        }
    }
    AeText {
        x: Ae.sp8 + Ae.check + Ae.sp8
        y: rr.detail !== "" ? 9 : (rr.height - lineHeight) / 2
        width: rr.width - x - Ae.sp8
        text: rr.text
        role: "body"
        color: Ae.ink(rr.disabled ? "text4" : "text1", rr.surface)
    }
    AeLines {
        id: detailText
        visible: rr.detail !== ""
        wrapMode: Text.Wrap
        elide: Text.ElideNone
        x: Ae.sp8 + Ae.check + Ae.sp8
        y: 29
        width: rr.width - x - Ae.sp8
        role: "meta"
        words: Ae.nb(rr.detail)
        color: Ae.ink(rr.disabled ? "text4" : (rr.onFloat ? "text2" : "text3"), rr.surface)
    }
    AeFocusRing { shown: rr.kbFocus; inset: true; ground: rr.surface }
}
