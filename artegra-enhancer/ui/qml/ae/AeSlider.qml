import QtQuick
import QtQuick.Window

// Slider with value field (hSlider 48): a label row of 24 with a 48 x 24 typed field at its right, 8 px,
// then a 16 px track row: a 4 px track (trackRest), accent fill, a 14 px accent thumb with a 2 px ring in the ground's
// tone, and a 1 px tick at the Look's value. Arrows move by 1, Page keys by 10, Home and End to the ends; a double
// click resets to the Look's value. Chosen means edited: the value is off the Look's value, so the tick stands apart.
// Error: the typed value is refused; the field takes a danger edge, and the range shows in a visible 12 px line under
// the slider (AeMessageLine) and in the accessible description. reserveLine keeps that line's room. Busy is not
// used (it never waits). Tones are Ae.ink on the ground the slider rests on.
AeControl {
    id: sl
    property string label: ""
    property real from: 0
    property real to: 100
    property real value: 50
    property real lookValue: 50
    property color groundTone: restGround
    property string typed: ""
    property bool reserveLine: false
    // Mixed: the checked images differ. The field reads "Mixed", the track shows no fill, no
    // thumb and no tick until it is moved; a click on the track or an arrow key sets one value for all of them, and
    // keyboard focus rings the track while there is no thumb to ring
    property bool mixed: false
    property string unit: ""                 // the value's unit in its field ("40 %")
    readonly property bool showLine: error && errorText !== ""
    readonly property real dpr: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
    readonly property real hair: Ae.devPx("line", dpr) / dpr
    readonly property real span: Math.max(1e-6, to - from)
    readonly property real trackX: Ae.sliderThumb / 2
    readonly property real trackW: width - Ae.sliderThumb
    function xOf(v) { return Math.round(trackX + (Math.max(from, Math.min(to, v)) - from) / span * trackW) }
    // ending Mixed always tells the screen, even when the value set is the one stored (a click at the stored value)
    function setValue(v) {
        if (blocked) return
        var nv = Math.round(Math.max(from, Math.min(to, v))), wasMixed = mixed
        if (controlled) { if (nv !== value || wasMixed) moved(nv); return }     // the screen's model sets value and mixed
        mixed = false
        if (nv === value) { if (wasMixed) moved(value) } else value = nv
    }
    // from Mixed an arrow or Page key first sets the Look's value (the tick), never the hidden stored value
    // plus one, which nobody chose; the next key steps from there. Home and End go to the ends as always.
    function stepBy(d) { if (mixed) setValue(lookValue); else setValue(value + d) }
    signal moved(real value)
    keyActivates: false
    width: Ae.panelContent
    implicitHeight: Ae.hSlider + (showLine || reserveLine ? (reserveLine ? Math.max(2 * Ae.lineOf("meta"), showLine ? message.height : 0) : message.height) : 0)
    errorInTip: false
    height: implicitHeight
    errorText: "Enter " + Math.round(from) + " to " + Math.round(to) + "."
    Accessible.role: Accessible.Slider
    a11yName: label + (mixed ? ", " + Ae.say.mixed : "")
    Accessible.description: error ? errorText : (tipText !== "" ? tipText : "")
    Accessible.onIncreaseAction: stepBy(1)
    Accessible.onDecreaseAction: stepBy(-1)

    Keys.onLeftPressed: stepBy(-1)
    Keys.onRightPressed: stepBy(1)
    Keys.onDownPressed: stepBy(-1)
    Keys.onUpPressed: stepBy(1)
    Keys.onPressed: (e) => {
        if (e.key === Qt.Key_PageUp) { stepBy(10); e.accepted = true }
        else if (e.key === Qt.Key_PageDown) { stepBy(-10); e.accepted = true }
        else if (e.key === Qt.Key_Home) { setValue(from); e.accepted = true }
        else if (e.key === Qt.Key_End) { setValue(to); e.accepted = true }
    }
    Connections {
        target: sl.hoverArea
        function onPressed(mouse) { if (mouse.y >= 24) sl.setValue(sl.from + (mouse.x - sl.trackX) / sl.trackW * sl.span) }
        function onPositionChanged(mouse) { if (sl.hoverArea.pressed && mouse.y >= 0) sl.setValue(sl.from + (mouse.x - sl.trackX) / sl.trackW * sl.span) }
        function onDoubleClicked(mouse) { sl.setValue(sl.lookValue) }
    }
    onValueChanged: if (!controlled) moved(value)

    AeText {
        y: 3
        text: sl.label
        color: Ae.ink(sl.disabled ? "text4" : (sl.hovered || sl.down || sl.kbFocus ? "text1" : "text2"), sl.groundTone)
        width: sl.width - Ae.sliderField - Ae.sp8
    }
    Rectangle {
        id: field
        x: sl.width - Ae.sliderField
        width: Ae.sliderField
        height: 24
        radius: Ae.rControl
        antialiasing: true
        color: Ae.canvas
        border.width: sl.error || (sl.hovered && !sl.disabled) ? sl.hair : 0
        border.color: sl.error ? Ae.ink("danger", Ae.canvas) : (Ae.contrastTheme ? Ae.ink("text1", Ae.canvas) : Ae.chosenEdge)
        AeText {
            anchors.right: parent.right
            anchors.rightMargin: Ae.sp8
            anchors.verticalCenter: parent.verticalCenter
            tabular: true
            role: sl.mixed && !sl.error ? "meta" : "body"
            text: sl.error && sl.typed !== "" ? sl.typed : (sl.mixed ? Ae.say.mixed : Ae.nb(Math.round(sl.value).toString() + (sl.unit !== "" ? " " + sl.unit : "")))
            color: Ae.ink(sl.disabled ? "text4" : (sl.error ? "danger" : (sl.mixed ? "text2" : "text1")), Ae.canvas)
        }
    }
    Item {
        id: trackRow
        y: 32
        width: sl.width
        height: 16
        Rectangle {
            id: trackBar
            x: sl.trackX - 2
            y: 6
            width: sl.trackW + 4
            height: Ae.sliderTrack
            radius: 2
            color: Ae.trackRest
        }
        Rectangle {
            visible: !sl.mixed
            x: sl.trackX - 2
            y: 6
            width: sl.xOf(sl.value) - sl.trackX + 4
            height: Ae.sliderTrack
            radius: 2
            color: sl.disabled ? Ae.text4 : Ae.accent
        }
        Rectangle {
            x: sl.xOf(sl.lookValue) - Math.floor(sl.hair / 2)
            y: 2
            width: sl.hair
            height: 12
            color: Ae.ink(sl.disabled ? "text4" : "text2", sl.groundTone)
            visible: !sl.mixed && Math.abs(sl.value - sl.lookValue) >= 1
        }
        Rectangle {
            id: thumb
            visible: !sl.mixed
            x: sl.xOf(sl.value) - Ae.sliderThumb / 2
            y: 1
            width: Ae.sliderThumb
            height: Ae.sliderThumb
            radius: Ae.sliderThumb / 2
            antialiasing: true
            color: sl.disabled ? Ae.text4 : (sl.down ? Ae.accentPressed : Ae.accent)
            border.width: 2
            border.color: sl.groundTone
        }
        AeFocusRing { target: thumb; shown: sl.kbFocus && !sl.mixed; targetRadius: Ae.sliderThumb / 2 }
        AeFocusRing { target: trackBar; shown: sl.kbFocus && sl.mixed; targetRadius: 2 }
    }
    AeMessageLine {
        id: message
        visible: sl.showLine
        y: Ae.hSlider
        width: sl.width
        ground: sl.groundTone
        text: sl.errorText
        kind: sl.errorKind
    }
}
