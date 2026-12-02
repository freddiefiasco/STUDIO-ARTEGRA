import QtQuick
import QtQuick.Window

// Setup step (NE2): first-run setup and Repair are a real sequence, so their steps are numbered, and
// nowhere else in the app is. The figure sits in a 20 px square well with 4 px corners, shaped like the keycap, in the
// system's square language: a canvas well with a 1 px controlEdge while it waits (words text2), the accent body
// with an onAccent figure while it is the current step (words text1), and the check glyph in the same square, on a
// band well, when it is done. The current step shows its real progress: a bar, the fraction in the trade's units
// ("6.2 of 14.1 GB, about 9 min left") and Pause. Error: the step stopped; it says why and offers Try again.
AeControl {
    id: step
    // a step that stops is the failed kind: the X in danger, never the refusal's triangle
    errorKind: "failed"
    readonly property bool aeSaid: error && errorText !== ""
    readonly property string saidText: errorText
    readonly property string saidGlyph: Ae.kindGlyph(errorKind)
    readonly property string saidTone: Ae.kindTone(errorKind) === "danger" ? "danger" : "plain"
    stateWords: error ? errorText : (busy ? fraction : "")
    property int number: 1
    property string text: ""
    property string detail: ""
    property string stage: "waiting"     // waiting, current, done
    property real progress: 0
    property string fraction: ""
    property bool paused: false
    // Each step draws only its own parts: the bar and its fraction belong to a step
    // that measures work (the download, the check), Pause to the download alone. A step with nothing to measure, the
    // licence, shows no track and no Pause; what it asks for is its body (the default property), under its title.
    property bool showProgress: true
    property bool pausable: true
    default property alias body: bodySlot.data
    readonly property real dpr: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
    readonly property bool current: stage === "current" || busy || error
    signal pauseRequested()
    signal retryRequested()
    activeFocusOnTab: false
    keyActivates: false
    width: 440
    implicitHeight: col.y + col.height + Ae.sp8
    height: implicitHeight
    Accessible.role: Accessible.ListItem
    a11yName: "Step " + number + " of 3, " + text + (stage === "done" ? ", done" : (current && showProgress && fraction !== "" ? ", " + fraction : (current ? ", current" : "")))

    Rectangle {
        id: disc
        y: 2
        width: 20
        height: 20
        radius: Ae.rControl
        antialiasing: true
        // a finished step is its tick alone, in text2, with no square: a boxed tick beside the licence's real checkbox
        // read as a form control to untick
        readonly property bool doneMark: step.stage === "done" && !step.error
        readonly property color body: step.current && !step.error ? Ae.accent : (doneMark ? step.restGround : Ae.canvas)
        color: doneMark ? "transparent" : body
        border.width: step.current && !step.error || doneMark ? 0 : Ae.devPx("line", step.dpr) / step.dpr
        border.color: step.error ? Ae.ink("danger", step.restGround) : (step.stage === "done" ? Ae.ink("edge", disc.body) : Ae.ink("edge", disc.body))
        AeText {
            visible: step.stage !== "done"
            anchors.centerIn: parent
            role: "bodyStrong"
            tabular: true
            text: step.number.toString()
            color: step.current && !step.error ? Ae.ink("onAccent", disc.body) : Ae.ink(step.error ? "danger" : "text2", disc.body)
            elide: Text.ElideNone
        }
        AeIcon { visible: step.stage === "done"; anchors.centerIn: parent; iconName: "check"; color: Ae.ink("text2", disc.body) }
    }
    Column {
        id: col
        x: 20 + Ae.sp12
        y: 3
        width: step.width - x
        spacing: Ae.sp4
        AeText { text: step.text; role: step.current ? "bodyStrong" : "body"; color: Ae.ink(step.current || step.stage === "done" ? "text1" : "text2", step.restGround); width: parent.width }
        AeLines {
            visible: step.detail !== "" && !step.error
            role: "meta"
            words: Ae.nb(step.detail)
            color: Ae.ink("text3", step.restGround)
            width: parent.width
            wrapMode: Text.Wrap
            elide: Text.ElideNone
        }
        Item { visible: step.current; width: 1; height: Ae.sp4 }
        // the step's own body (the licence's controls), only while it is the current step
        Column {
            id: bodySlot
            visible: step.current && children.length > 0
            width: parent.width
            spacing: Ae.sp12
        }
        AeProgressBar { visible: step.current && step.showProgress && !step.error; width: parent.width; value: step.progress }
        Row {
            visible: step.current && (step.showProgress || step.error)
            width: parent.width
            spacing: Ae.sp8
            AeIcon { visible: step.error; iconName: Ae.kindGlyph(step.errorKind); color: Ae.ink(Ae.kindTone(step.errorKind), step.restGround); y: 1 }
            AeLines {
                anchors.verticalCenter: parent.verticalCenter
                role: "meta"
                tabular: true
                words: Ae.nb(step.error ? step.errorText : (step.paused ? "Paused at " + step.fraction : step.fraction))
                mustShow: step.error
                color: Ae.ink(step.error ? "danger" : "text2", step.restGround)
                width: parent.width - (step.error ? Ae.icon + Ae.sp8 : 0)
                wrapMode: Text.Wrap
                elide: Text.ElideNone
            }
        }
        Row {
            visible: step.current && (step.pausable || step.error)
            spacing: Ae.sp8
            AeButton {
                kind: "secondary"
                onFloat: true
                text: step.error ? "Try again" : (step.paused ? "Resume" : "Pause")
                forceHover: step.forceHover
                forcePressed: step.forcePressed
                forceFocus: step.forceFocus
                onActivated: step.error ? step.retryRequested() : step.pauseRequested()
            }
        }
    }
}
