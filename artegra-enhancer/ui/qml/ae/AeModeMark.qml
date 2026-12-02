import QtQuick

// A mode's mark. Monochrome, outlined, decorative to screen readers: the word beside it
// carries the name. Rest text3, chosen or hovered text1, disabled text4. Each motion runs once, about 300 ms, when the
// mode is chosen; under Reduce motion it is a 120 ms fade only.
// Redux settles its courses from 2 units right (0, 60, 120 ms; 160 ms each). Bolt draws top to bottom (200 ms) and
// brightens (100 ms). Turbo draws its strikes one after the other (2 x 120 ms) and brightens (60 ms).
Item {
    id: mark
    objectName: "modeMark"
    property string mode: "standard"
    property bool chosen: false
    property bool animated: false
    property color color: Ae.text3
    property color restColor: Ae.text3
    property int iconSize: Ae.icon
    property real dprOverride: 0
    readonly property bool bolt: mode === "fast"
    readonly property bool turbo: mode === "turbo"
    property string turboSketch: "B"         // provisional pick (G9 proxy, 17 Nov); people's G9 test can switch it to A
    property real drawn: 1
    property real ink: 1
    property real s0: 0
    property real s1: 0
    property real s2: 0

    implicitWidth: iconSize
    implicitHeight: iconSize
    width: implicitWidth
    height: implicitHeight
    Accessible.ignored: true

    function mix(a, b, t) { return Qt.rgba(a.r + (b.r - a.r) * t, a.g + (b.g - a.g) * t, a.b + (b.b - a.b) * t, a.a + (b.a - a.a) * t) }
    function play() {
        settleAnim.stop(); strikeAnim.stop(); turboAnim.stop(); quietAnim.stop()
        if (Ae.reduceMotion) { quietAnim.restart(); return }
        if (bolt) strikeAnim.restart()
        else if (turbo) turboAnim.restart()
        else settleAnim.restart()
    }
    function finish() {
        settleAnim.stop(); strikeAnim.stop(); turboAnim.stop(); quietAnim.stop()
        drawn = 1; ink = 1; s0 = 0; s1 = 0; s2 = 0; icon.opacity = 1
    }
    onChosenChanged: { if (chosen && animated && visible) play(); else if (!chosen) finish() }
    onModeChanged: finish()

    AeIcon {
        id: icon
        iconName: mark.turbo ? (mark.turboSketch === "B" ? "modeTurboB" : "modeTurbo") : Ae.modeGlyph(mark.mode)
        iconSize: mark.iconSize
        dprOverride: mark.dprOverride
        color: mark.ink >= 1 ? mark.color : mark.mix(mark.restColor, mark.color, mark.ink)
        drawn: mark.drawn
        shiftUnits: mark.bolt || mark.turbo ? [] : [mark.s0, mark.s1, mark.s1, mark.s2, mark.s2]
    }

    ParallelAnimation {
        id: settleAnim
        PropertyAction { target: mark; property: "s0"; value: 2 }
        PropertyAction { target: mark; property: "s1"; value: 2 }
        PropertyAction { target: mark; property: "s2"; value: 2 }
        NumberAnimation { target: mark; property: "s0"; to: 0; duration: 160; easing.type: Easing.BezierSpline; easing.bezierCurve: Ae.ease }
        SequentialAnimation {
            PauseAnimation { duration: 60 }
            NumberAnimation { target: mark; property: "s1"; to: 0; duration: 160; easing.type: Easing.BezierSpline; easing.bezierCurve: Ae.ease }
        }
        SequentialAnimation {
            PauseAnimation { duration: 120 }
            NumberAnimation { target: mark; property: "s2"; to: 0; duration: 160; easing.type: Easing.BezierSpline; easing.bezierCurve: Ae.ease }
        }
    }
    SequentialAnimation {
        id: strikeAnim
        PropertyAction { target: mark; property: "ink"; value: 0 }
        // the strike draws in two thirds of the mark's 300 ms and inks in the last third (200 + 100 ms, BP 5.3)
        NumberAnimation { target: mark; property: "drawn"; from: 0; to: 1; duration: Math.round(Ae.durMark * 2 / 3); easing.type: Easing.Linear }
        NumberAnimation { target: mark; property: "ink"; from: 0; to: 1; duration: Math.round(Ae.durMark / 3); easing.type: Easing.Linear }
    }
    SequentialAnimation {
        id: turboAnim
        PropertyAction { target: mark; property: "ink"; value: 0 }
        // Turbo's strikes draw one after the other in four fifths of the 300 ms, then ink (240 + 60 ms)
        NumberAnimation { target: mark; property: "drawn"; from: 0; to: 1; duration: Math.round(Ae.durMark * 4 / 5); easing.type: Easing.Linear }
        NumberAnimation { target: mark; property: "ink"; from: 0; to: 1; duration: Math.round(Ae.durMark / 5); easing.type: Easing.Linear }
    }
    NumberAnimation { id: quietAnim; target: icon; property: "opacity"; from: 0.6; to: 1; duration: 120 }
}
