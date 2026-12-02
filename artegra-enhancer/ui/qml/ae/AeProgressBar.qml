import QtQuick
import QtQuick.Window

// Progress bar: 2 device px tall at 100 % (the bar row of the device-pixel table), accent fill, the track in
// trackRest (trackRaised on a selected raised row, so both pairs pass 3:1), a 1 px tick at a pass boundary. The fill
// moves linearly over 250 ms and never backwards. Error: the run stopped here; the fill turns danger and stays.
// It is not interactive: hover, press, focus, chosen and disabled are not used.
// Every part takes its tone from Ae.ink on the body the bar sits on (ground), like every word (D10):
//   designed scheme  fill accent (danger on error), track trackRest or trackRaised, tick text2 or text1
//   contrast theme   on the highlight (a selected running row): the fill in highlight text at the bar's full height,
//                    the track a 1 device px highlight-text line through its middle, the tick in highlight text, so
//                    the filled part reads thicker than the rest at 3:1 or more; elsewhere the fill is the highlight on
//                    grey-text track, the tick window text
AeControl {
    id: pb
    property real value: 0          // 0..1
    property real passBoundary: -1  // 0..1, a tick where pass 2 begins
    property bool onRaised: false
    // the tick crosses the bar by 2 px each side; at a table row's foot it rises only, so it never reaches into the next
    // row (v6: the row's bar stays at its foot in every state)
    property bool tickBelow: true
    property color ground: onRaised ? Ae.raised : Ae.panel
    readonly property real dpr: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
    // a running table row with keyboard focus sets the bar to the ring's stroke (barDev), so the
    // bar it closes the ring with is as heavy as the ring's other three sides (3 device px at 125 %, where the bar row
    // of the table gives 2); the bar grows upward only, so it never leaves the row's foot (D26)
    property int barDev: -1
    readonly property int shownDev: barDev > 0 ? barDev : Ae.devPx("bar", dpr)
    readonly property real barH: shownDev / dpr
    // drawn on whole device pixels wherever the bar sits (Ae.deviceSnap), like the ring it closes
    property var snap: ({ dx: 0, dy: 0, w: Math.round(width * dpr), h: shownDev })
    function resnap() { snap = Ae.deviceSnap(pb, dpr) }
    onVisibleChanged: Qt.callLater(resnap)
    onWidthChanged: Qt.callLater(resnap)
    onHeightChanged: Qt.callLater(resnap)
    onXChanged: Qt.callLater(resnap)
    onYChanged: Qt.callLater(resnap)
    Component.onCompleted: Qt.callLater(resnap)
    Connections { target: Ae; function onLayoutTickChanged() { pb.resnap() } }
    readonly property real lineH: 1 / dpr
    readonly property bool onHi: Ae.onHighlight(ground)
    readonly property color fillTone: error ? Ae.ink("danger", ground) : Ae.ink("accent", ground)
    readonly property color trackTone: Ae.contrastTheme ? (onHi ? Ae.ink("text1", ground) : Ae.trackRest) : (onRaised ? Ae.trackRaised : Ae.trackRest)
    readonly property color tickTone: Ae.contrastTheme ? Ae.ink("text1", ground) : Ae.ink(onRaised ? "text1" : "text2", ground)
    property real shown: value
    activeFocusOnTab: false
    keyActivates: false
    wordlessStates: true            // its state is the fill; the status cell and the status row say it in words
    width: 160
    implicitHeight: barH
    height: implicitHeight
    Accessible.role: Accessible.ProgressBar
    a11yName: Math.round(value * 100) + " %"
    onValueChanged: if (value >= shown || Ae.reduceMotion) shown = value
    Behavior on shown { enabled: Ae.durFill > 0; NumberAnimation { duration: Ae.durFill; easing.type: Easing.Linear } }

    // the parts in a holder that counts in device px, so every stroke is a whole number of them
    Item {
        x: pb.snap.dx
        y: pb.snap.dy
        scale: 1 / pb.dpr
        transformOrigin: Item.TopLeft
        Rectangle {
            objectName: "aePart"
            property string partName: "progress track"
            visible: pb.shown < 1           // a full bar has no track left to show (a row that is saving)
            width: pb.snap.w
            y: pb.onHi ? Math.floor((pb.shownDev - 1) / 2) : 0
            height: pb.onHi ? 1 : pb.shownDev
            color: pb.trackTone
        }
        Rectangle {
            objectName: "aePart"
            property string partName: "progress fill"
            width: Math.round(pb.snap.w * Math.max(0, Math.min(1, pb.shown)))
            height: pb.shownDev
            color: pb.fillTone
        }
        Rectangle {
            objectName: "aePart"
            property string partName: "pass tick"
            property string partAgainst: "above and below"
            visible: pb.passBoundary > 0 && pb.passBoundary < 1
            x: Math.round(pb.snap.w * pb.passBoundary)
            y: -Math.round(2 * pb.dpr)
            width: Ae.devPx("line", pb.dpr)
            height: pb.shownDev + Math.round(2 * pb.dpr) * (pb.tickBelow ? 2 : 1)
            color: pb.tickTone
        }
    }
}
