import QtQuick
import QtQuick.Window

// Cost band: 48 tall, the panel's full width, flat band body, square. Two lines at most: what the
// batch costs or does (13/400 text1) over when it will be done or why nothing can start (12/400 text2). While a batch
// runs, Pause and the batch menu sit at its right. It sits directly over the commit band. Busy: a batch is running.
// Error: the engine is away or a card is off and the batch waits; the words say so, after the warning glyph, so the
// state is marked by more than its words (the census fails an error drawn with no mark). The band itself takes no
// focus; its buttons do.
// One punctuation rule: the band's lines are status lines and take no closing full stop, whatever sentence
// they are given ("8 images will carry on when it is back"); an ellipsis stays where something is under way.
// A batch's states in the design's words, none with a finish time, which is false while the
// batch is paused or not yet known:
//   estimating   "Estimating the time…"
//   pausing      "Pausing after the current part…" (the service pauses between parts); Pause unavailable, its reason "The batch is already pausing."
//   paused       "Paused" over "8 images waiting", and Resume as a button with its word and the play glyph
//   stopping     "Stopping…"; Pause unavailable, its reason "The batch is stopping."
//   tightMemory  before a run: "Low graphics memory" over "4× may fail", and Use less memory as a button
AeControl {
    id: cost
    stateWords: busy || error ? shownLine1 : ""
    property string line1: ""
    property string line2: ""
    property string batchState: ""          // "", "estimating", "pausing", "paused", "stopping", "tightMemory"
    property int waiting: 0
    property string tightScale: "4×"        // the scale that may fail when graphics memory is short
    // the screen's own second line and button for tight memory: the scale the checked images
    // are set to and the card that is short ("2× may fail on GPU 2"), and the act the button really does
    property string tightLine: ""
    property string tightTitle: Ae.say.memoryLow
    property string tightAction: Ae.say.lessMemorySetting
    property bool forcePauseTip: false       // boards: Pause's reason shown while it is unavailable
    // a shorter form of each line, drawn when the whole line does not fit its room at this scale: the band never
    // draws an ellipsis; what the short form leaves out is in the band's tooltip
    property string line1Short: ""
    property string line2Short: ""
    readonly property bool paused: batchState === "paused"
    readonly property bool tight: batchState === "tightMemory"
    readonly property bool pauseBlocked: batchState === "pausing" || batchState === "stopping"
    function bandLine(s) { return String(s).replace(/\.$/, "") }
    readonly property string rawLine1: batchState === "estimating" ? Ae.say.estimating : (batchState === "pausing" ? (line1 !== "" ? line1 : Ae.say.pausing)
                                       : (paused ? Ae.say.pausedWord : (batchState === "stopping" ? Ae.say.stopping : (tight ? tightTitle : line1))))
    readonly property string rawLine2: batchState === "" || batchState === "pausing" ? line2 : (paused ? Ae.waitingLine(waiting) : (tight ? (tightLine !== "" ? tightLine : Ae.mayFailLine(tightScale)) : ""))
    readonly property string fullLine1: bandLine(rawLine1)
    readonly property string fullLine2: bandLine(rawLine2)
    readonly property string pausingShort: "Pausing…"
    // the room each line has: line 1 starts after the warning glyph when there is one; line 2 runs under the glyph, the
    // band's full text width (v3: v2 indented both lines, leaving line 2 171 px beside Pause and the batch menu)
    readonly property real textRight: cost.width - (actions.visible ? actions.width + Ae.sp8 + Ae.sp8 : Ae.sp16)
    readonly property real room1: textRight - Ae.sp16 - (cost.error ? Ae.icon + Ae.sp8 : 0)
    readonly property real room2: textRight - Ae.sp16
    AeText { id: probe1; visible: false; text: Ae.nb(cost.fullLine1); tabular: true; elide: Text.ElideNone }
    AeText { id: probe2; visible: false; role: "meta"; text: Ae.nb(cost.fullLine2); tabular: true; elide: Text.ElideNone }
    readonly property bool fits1: probe1.implicitWidth <= room1 + 0.01
    readonly property bool fits2: probe2.implicitWidth <= room2 + 0.01
    readonly property string shownLine1: fits1 ? fullLine1 : (line1Short !== "" ? bandLine(line1Short) : (batchState === "pausing" ? pausingShort : fullLine1))
    readonly property string shownLine2: fits2 || line2Short === "" ? fullLine2 : bandLine(line2Short)
    // the batch's buttons show while a batch runs or holds, whatever else the caller sets
    property bool showBatchButtons: busy || paused || pauseBlocked
    // the error is the warning kind (the batch waits or carries on; Ae.kinds): the census holds the sentence to it
    readonly property bool aeSaid: error && shownLine1 !== ""
    readonly property string saidText: shownLine1
    property bool stopped: false
    readonly property string saidGlyph: Ae.kindGlyph(stopped ? "failed" : "warning")
    readonly property string saidTone: stopped ? "danger" : "plain"
    // a batch state never shows a clock time; the census fails the board if one is drawn
    readonly property var aeRules: batchState !== "" && batchState !== "tightMemory" && /\d{1,2}:\d{2}/.test(shownLine1 + " " + shownLine2)
                                   ? ["a clock time drawn while the batch is " + batchState] : []
    signal pauseRequested()
    signal menuRequested()
    signal lessMemoryRequested()
    readonly property Item menuButton: menuBtn       // the batch menu's trigger
    activeFocusOnTab: false
    keyActivates: false
    width: Ae.wPanel
    implicitHeight: Ae.hBand
    height: implicitHeight
    Accessible.role: Accessible.StatusBar
    a11yName: shownLine1 + (shownLine2 !== "" ? ". " + shownLine2 : "")

    Rectangle { anchors.fill: parent; color: Ae.band }
    // the warning glyph leads line 1, the sentence it marks; line 2 runs under it (v3)
    AeIcon {
        visible: cost.error
        x: Ae.sp16
        y: (line2Text.visible ? 6 : 15) + 1
        iconName: Ae.kindGlyph(cost.stopped ? "failed" : "warning")
        color: Ae.ink(cost.stopped ? "danger" : "text1", Ae.band)
    }
    Column {
        x: Ae.sp16
        y: line2Text.visible ? 6 : 15
        width: cost.textRight - x
        AeText {
            leftPadding: cost.error ? Ae.icon + Ae.sp8 : 0
            text: Ae.nb(cost.shownLine1)
            tabular: true
            color: Ae.ink("text1", Ae.band)
            width: parent.width
        }
        AeText {
            id: line2Text
            visible: cost.shownLine2 !== ""
            role: "meta"
            tabular: true
            text: Ae.nb(cost.shownLine2)
            color: Ae.ink("text2", Ae.band)
            width: parent.width
        }
    }
    Row {
        id: actions
        visible: cost.showBatchButtons || cost.tight
        anchors.right: parent.right
        anchors.rightMargin: Ae.sp8
        anchors.verticalCenter: parent.verticalCenter
        spacing: Ae.sp4
        // Pause and the batch menu are filled 32 px secondary icon buttons, as wireframe S04 draws them
        // Pause and the batch menu rest on their own body one step above the band (onBand), Pause's bars drawn at two
        // device px; the word Pause is in its tooltip and name: with it, the
        // band's second line would have about 146 px, too little for "Done around 12:59 am tomorrow" (185 px)
        AeIconButton { objectName: "band_pause"; visible: cost.showBatchButtons && !cost.paused; kind: "secondary"; onBand: true; iconName: "pause"; label: "Pause"; ground: Ae.band; onActivated: cost.pauseRequested()
                       glyphStroke: Math.max(2, Math.round(2 * Screen.devicePixelRatio))
                       disabled: cost.pauseBlocked; showTip: cost.forcePauseTip && cost.pauseBlocked
                       disabledReason: cost.batchState === "stopping" ? Ae.say.pauseWhileStopping : Ae.say.pauseWhilePausing }
        AeButton { objectName: "band_resume"; visible: cost.showBatchButtons && cost.paused; kind: "secondary"; onBand: true; iconName: "play"; text: "Resume"; onActivated: cost.pauseRequested() }
        AeIconButton { id: menuBtn; objectName: "batchMenuButton"; visible: cost.showBatchButtons; kind: "secondary"; onBand: true; iconName: "more"; label: "Batch"; ground: Ae.band; onActivated: cost.menuRequested() }
        AeButton { objectName: "band_tightAction"; visible: cost.tight && !cost.showBatchButtons; kind: "secondary"; onBand: true; text: cost.tightAction; onActivated: cost.lessMemoryRequested() }
    }
}
