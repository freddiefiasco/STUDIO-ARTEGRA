import QtQuick
import QtQuick.Window

// Switch: a 32 x 16 fully round track. Off: a 1 px controlEdge edge and a controlEdge knob at the left.
// On (chosen): an accent track with an onAccent knob at the right. Space toggles. It sits at the right of a switch
// row, which says the current state in words; the switch is never the only carrier of that state.
// Error: a danger edge on the track, off or on (the row under it says why).
// Mixed (opt-in): the images it sets differ, so it is neither off nor on: the track keeps
// its off edge with no on-fill and the knob becomes a short bar at the centre, as the checkbox's mixed bar; its
// accessible check state is mixed. A press turns it on for all (the row's owner decides).
AeControl {
    id: sw
    property bool mixed: false
    property bool onBody: false
    property color ground: onBody ? Ae.raised : restGround
    readonly property color trackBody: chosen && !mixed ? (disabled ? Ae.ink("text4", ground) : (down ? Ae.accentPressed : Ae.accent))
                                              : (down ? Ae.raised : (hovered && !blocked ? Ae.hoverOver(ground) : "transparent"))
    readonly property color trackSurface: trackBody.a > 0 ? trackBody : ground
    property string accessibleName: ""
    readonly property real dpr: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
    readonly property real hair: Ae.devPx("line", dpr) / dpr
    signal toggled(bool on)
    onActivated: { var v = !chosen; if (!controlled) chosen = v; toggled(v) }
    implicitWidth: 32
    implicitHeight: 16
    width: implicitWidth
    height: implicitHeight
    Accessible.role: Accessible.CheckBox
    a11yName: accessibleName
    Accessible.checkable: true
    Accessible.checked: chosen && !mixed
    Accessible.checkStateMixed: mixed

    Rectangle {
        id: track
        anchors.fill: parent
        radius: height / 2
        antialiasing: true
        color: sw.trackBody
        border.width: sw.chosen && !sw.mixed && !sw.error ? 0 : (sw.error ? Math.max(sw.hair, Ae.devPx("bar", sw.dpr) / sw.dpr) : sw.hair)
        border.color: sw.error ? Ae.ink("danger", sw.ground) : (sw.disabled ? Ae.ink("text4", sw.ground) : (sw.hovered || sw.down ? Ae.ink("text1", sw.trackSurface) : Ae.ink("edge", sw.trackSurface)))
        Behavior on color { enabled: !Ae.reduceMotion && !sw.forceHover; ColorAnimation { duration: Ae.durHoverOut } }
    }
    Rectangle {
        visible: sw.mixed
        width: 12
        height: 4
        radius: 2
        antialiasing: true
        anchors.centerIn: parent
        color: sw.disabled ? Ae.ink("text4", sw.ground) : (sw.hovered || sw.down ? Ae.ink("text1", sw.trackSurface) : Ae.ink("edge", sw.trackSurface))
    }
    Rectangle {
        visible: !sw.mixed
        width: 10
        height: 10
        radius: 5
        antialiasing: true
        y: 3
        x: sw.chosen ? sw.width - 13 : 3
        color: sw.chosen ? Ae.ink("onAccent", sw.trackBody) : (sw.disabled ? Ae.ink("text4", sw.ground) : (sw.hovered || sw.down ? Ae.ink("text1", sw.trackSurface) : Ae.ink("edge", sw.trackSurface)))
        Behavior on x { enabled: !Ae.reduceMotion && !sw.forceHover; NumberAnimation { duration: Ae.durChosen; easing.type: Easing.BezierSpline; easing.bezierCurve: Ae.ease } }
    }
    AeFocusRing { target: track; shown: sw.kbFocus; targetRadius: 8 }
}
