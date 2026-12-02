import QtQuick

// Scroll bar: a 4 px band track with a controlEdge thumb, visible whenever the content overflows,
// never only on hover. Its hit area is 12 px wide. Hover lifts the thumb to text2, a drag to text1. The region it
// scrolls takes the keys (arrows, Page keys); the bar takes no focus. Not used: disabled (absent when nothing
// overflows), chosen, busy, error.
AeControl {
    id: sbar
    property real position: 0     // 0..1 of the content above the view
    property real size: 0.3        // 0..1 of the content that is visible
    property bool horizontal: false
    signal moved(real position)
    activeFocusOnTab: false
    keyActivates: false
    visible: size < 1
    implicitWidth: horizontal ? 200 : 12
    implicitHeight: horizontal ? 12 : 200
    Accessible.role: Accessible.ScrollBar
    a11yName: horizontal ? "Horizontal scroll" : "Vertical scroll"
    Connections {
        target: sbar.hoverArea
        function onPositionChanged(mouse) {
            if (!sbar.hoverArea.pressed) return
            var t = sbar.horizontal ? mouse.x / sbar.width : mouse.y / sbar.height
            sbar.position = Math.max(0, Math.min(1 - sbar.size, t - sbar.size / 2)); sbar.moved(sbar.position)
        }
    }
    Rectangle {
        x: sbar.horizontal ? 0 : sbar.width - Ae.scrollTrack - 2
        y: sbar.horizontal ? sbar.height - Ae.scrollTrack - 2 : 0
        width: sbar.horizontal ? sbar.width : Ae.scrollTrack
        height: sbar.horizontal ? Ae.scrollTrack : sbar.height
        radius: Ae.scrollTrack / 2
        color: Ae.band
        Rectangle {
            x: sbar.horizontal ? Math.round(sbar.position * parent.width) : 0
            y: sbar.horizontal ? 0 : Math.round(sbar.position * parent.height)
            width: sbar.horizontal ? Math.max(24, Math.round(sbar.size * parent.width)) : parent.width
            height: sbar.horizontal ? parent.height : Math.max(24, Math.round(sbar.size * parent.height))
            radius: Ae.scrollTrack / 2
            color: sbar.down ? Ae.text1 : (sbar.hovered ? Ae.text2 : Ae.controlEdge)
        }
    }
}
