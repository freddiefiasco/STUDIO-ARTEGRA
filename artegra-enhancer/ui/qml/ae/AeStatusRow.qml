import QtQuick
import QtQuick.Window

// Status row: 48 tall under the canvas, the panel tone with a hairline over it.
// Left: the table toggle, Add images (a split button: Add a folder), the count with its noun ("12 images", "2 of 12
// done"). Middle: one slot, one line, shared by the viewed image's stage, the last batch's summary, an engine message,
// a dropped card or a failure with its recovery. Right: the view and zoom controls.
// The room budget. The row takes one of four forms by its own width, never by
// state, so the view controls never change with what the middle says:
//   full     1400 px and wider: Before, Single, Split, Side by side, Protected areas, zoom − slider + and its menu
//   folded   1200 to 1400: the zoom slider hides (Single, Split and Side by side stay buttons)
//   compact  880 to 1200: Add images shows its glyph only
//   narrow   under 880 (the 960 x 540 canvas is 664): the views fold into one View menu with Before and Protected areas, and the zoom
//            control is one menu button with its glyph
// Each form keeps the middle at least 300 px, the room the longest short failure needs with its recovery and More.
// The count's room is budgeted for a five-digit batch ("2 of 88,888 done"), so the middle starts at one x whatever the
// count says. The middle is never a clipping parent: what it holds is sized to fit, and the census fails any
// word or control that runs past it.
// One line, always. The middle chooses its form by what its words need as drawn (D15):
//   0 the whole sentence with the actions' whole words
//   1 the actions' short words (their whole words in their tooltip and accessible name)
//   2 the short form, cause first ("Out of memory", "Drive full", "Engine stopped": the table's vocabulary, Ae.say)
//   3 the recovery kept, the other actions folded into the More menu
//   4 every action in the More menu
// A short label keeps what its action changes ("Use less memory", never a bare "Try again"). Past step 4 the
// words would end in an ellipsis; that last resort, like a middle drawn on two lines, fails every board (aeRules),
// and the copy deck shows no failure reaches it at 664 px with a five-digit count. The row's accessible
// name, the words' tooltip and Activity always hold the whole sentence.
// The glyph is the condition's kind (Ae.kinds): the check only when everything finished, warning for a
// batch that finished with failures and for a card that dropped while the batch carries on, failed when something
// stopped, working while the engine works. Actions are secondary buttons with a body at rest; Stop this image
// is a word button in the full and folded forms and the filled stop glyph in the others.
Item {
    id: row
    readonly property string form: width >= Ae.statusFullFrom ? "full" : (width >= Ae.statusFoldedFrom ? "folded"
                                   : (width >= Ae.statusNarrowBelow ? "compact" : "narrow"))
    readonly property bool compact: form === "compact" || form === "narrow"
    property string count: ""
    property string countBudget: "2 of 88,888 done"
    property bool tableShown: true
    property string viewMode: "single"     // single, split, side
    property bool beforeOn: false
    property bool protectOn: false
    property bool hasResult: true
    property bool hasVersions: false        // the viewed image has a finished version: Compare can open
    property bool hasImage: true
    property real zoom: 1.0
    property bool fit: false
    property string middle: "stage"        // stage, summary, engine, failure, warning, none
    property string kind: ""               // Ae.kinds; "" takes the middle's own (summary done, engine working, ...)
    property string words: ""
    property string shortWords: ""
    property real progress: 0
    property real passBoundary: -1
    property var actions: []               // [{ text, shortText }]; a failure's first action is its recovery
    readonly property string shownKind: kind !== "" ? kind : (({ summary: "done", engine: "working", failure: "failed", warning: "warning" })[middle] || "")
    readonly property string glyph: Ae.kindGlyph(shownKind)
    readonly property real dpr: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
    readonly property real hair: Ae.devPx("line", dpr) / dpr
    readonly property bool hasActions: (middle === "summary" || middle === "failure" || middle === "warning") && actions.length > 0
    readonly property bool hasMore: middle === "failure" || middle === "warning"     // more ways to recover, always
    readonly property bool wordsMatter: middle !== "stage" && middle !== "none"
    readonly property string viewLabel: (({ single: "Single", split: "Split", side: "Side by side" })[viewMode]) || "Single"
    readonly property string viewGlyph: (({ single: "single", split: "split", side: "sideBySide" })[viewMode]) || "single"
    function actionLabel(i, useShort) { return useShort && actions[i].shortText ? actions[i].shortText : actions[i].text }
    // the menus' triggers, so a menu opens on the control that opened it
    readonly property Item addButton: addSplit
    readonly property Item moreButton: moreBtn
    readonly property Item viewMenuButton: viewMenuBtn
    readonly property Item zoomButton: zoomCtl
    // Single, Split and Side by side stay three buttons in every form but narrow (the design's compact form changes only
    // Add images and the zoom slider; measured at 984 px with a five-digit count and the longest short failure in
    // tests/test_v6_screens.py)
    // From 940 px, where the middle keeps its 300 px with the four view buttons (984 at 1280 x 800 leaves 350); under
    // it they fold into the View menu with Compare, as in the narrow form (the deck board's 880 px row)
    readonly property int viewsFrom: 940
    readonly property bool viewsShown: form !== "narrow" && width >= viewsFrom
    signal stopImage()
    signal action(int index)
    signal moreRequested()
    signal viewMenuRequested()
    signal zoomMenuRequested()
    // the controls' acts, for the screen that owns the row (v6 screens): the row only says what was asked
    signal tableToggled()
    signal addImages()
    signal addMenuRequested()
    signal beforeToggled()
    signal viewChosen(string mode)
    signal protectToggled()
    signal zoomIn()
    signal zoomOut()
    width: 1624
    height: Ae.hBand
    Accessible.role: Accessible.StatusBar
    Accessible.name: words !== "" ? words : (count !== "" ? count : "Status")

    // layout probes (never drawn), measured as Text draws them
    AeText { id: wordsProbe; visible: false; text: Ae.nb(row.words); elide: Text.ElideNone; tabular: true }
    AeText { id: shortProbe; visible: false; text: Ae.nb(row.shortWords !== "" ? row.shortWords : row.words); elide: Text.ElideNone; tabular: true }
    AeText { id: budgetProbe; visible: false; text: Ae.nb(row.countBudget); elide: Text.ElideNone; tabular: true }
    AeText { id: pctProbe; visible: false; text: "100 %"; elide: Text.ElideNone; tabular: true }
    AeText { id: stopProbe; visible: false; text: "Stop this image"; elide: Text.ElideNone }
    Repeater { id: longProbes; model: row.hasActions ? row.actions.length : 0
               AeText { required property int index; visible: false; text: Ae.nb(row.actions[index].text); elide: Text.ElideNone } }
    Repeater { id: shortProbes; model: row.hasActions ? row.actions.length : 0
               AeText { required property int index; visible: false; text: Ae.nb(row.actionLabel(index, true)); elide: Text.ElideNone } }

    function actW(i, useShort) {
        var probes = useShort ? shortProbes : longProbes
        var pr = i < probes.count ? probes.itemAt(i) : null
        return 2 * Ae.sp12 + (pr ? Math.ceil(pr.implicitWidth) : 0)
    }
    readonly property real glyphRoom: glyph !== "" ? Ae.icon + Ae.sp8 : 0
    readonly property real stopW: compact ? Ae.hControl : 2 * Ae.sp12 + Math.ceil(stopProbe.implicitWidth)
    readonly property real stageTailMin: 3 * Ae.sp8 + 64 + Math.ceil(pctProbe.implicitWidth) + stopW
    function wordsW(s) { return Math.ceil(s >= 2 && shortWords !== "" ? shortProbe.implicitWidth : wordsProbe.implicitWidth) }
    function shownActions(s) { var n = hasActions ? actions.length : 0; return s >= 4 ? 0 : (s === 3 ? Math.min(1, n) : n) }
    // everything step s puts on the line, besides the words
    function tailW(s) {
        if (middle === "stage") return stageTailMin
        var n = hasActions ? actions.length : 0, shown = shownActions(s), w = 0
        for (var i = 0; i < shown; ++i) w += Ae.sp8 + actW(i, s >= 1)
        if (hasMore || shown < n) w += Ae.sp8 + Ae.hControl
        return w
    }
    function need(s) { return glyphRoom + wordsW(s) + tailW(s) }
    readonly property var steps: middle === "stage" || !hasActions ? [0, 2] : [0, 1, 2, 3, 4]
    readonly property int step: {
        var made = longProbes.count + shortProbes.count      // read so the step is worked out again once the probes exist
        for (var i = 0; i < steps.length; ++i) if (need(steps[i]) <= mid.width + 0.5) return steps[i]
        return steps[steps.length - 1]
    }
    readonly property bool lastResort: middle !== "none" && need(step) > mid.width + 0.5
    readonly property bool shortActions: step >= 1
    readonly property int actionsShown: shownActions(step)
    readonly property bool moreShown: hasMore || actionsShown < (hasActions ? actions.length : 0)
    readonly property string shownWords: step >= 2 && shortWords !== "" ? shortWords : words
    readonly property real wordsRoom: Math.max(0, mid.width - glyphRoom - tailW(step))
    readonly property real middleWidth: mid.width          // the room budget, read by tests and the design document
    // what the census reads (Board.qml): the rules this row holds itself to, and the sentence it says with its glyph
    readonly property var aeRules: {
        var out = []
        if (lastResort) out.push("the last resort: the words are cut to fit")
        if (said.lineCount > 1) out.push("the middle is drawn on two lines")
        for (var i = 0; i < actionsShown; ++i) {
            var shown = actionLabel(i, shortActions).trim().toLowerCase()
            if (shown === "try again" && actions[i].text.trim().toLowerCase() !== "try again")
                out.push("a bare \"Try again\" stands for \"" + actions[i].text + "\"")
        }
        return out
    }
    readonly property bool aeSaid: wordsMatter && words !== ""
    readonly property string saidText: words
    readonly property string saidGlyph: glyph
    readonly property string saidTone: "plain"          // the words are text1; the glyph carries the kind's tone

    Rectangle { anchors.fill: parent; color: Ae.panel }
    Rectangle { width: parent.width; height: row.hair; color: Ae.line }

    Row {
        id: left
        x: Ae.sp8
        anchors.verticalCenter: parent.verticalCenter
        spacing: Ae.sp4
        AeIconButton { iconName: "tableToggle"; label: row.tableShown ? "Hide table" : "Show table"; shortcut: "Ctrl+L"; chosen: row.tableShown; onActivated: row.tableToggled() }
        AeSplitButton { id: addSplit; text: "Add images"; iconName: "add"; compact: row.compact; onActivated: row.addImages(); onMenuRequested: row.addMenuRequested() }
        Item { width: Ae.sp4; height: 1 }
        // the count's slot, budgeted for a five-digit batch, so the middle never moves as the count grows
        Item {
            width: Math.ceil(Math.max(countText.implicitWidth, budgetProbe.implicitWidth))
            height: Ae.hControl
            AeText { id: countText; text: Ae.nb(row.count); tabular: true; color: Ae.ink("text2", Ae.panel); elide: Text.ElideNone; anchors.verticalCenter: parent.verticalCenter }
        }
    }

    Item {
        id: mid
        readonly property bool aeBounds: true        // the census holds every word and control in it to its box
        x: left.x + left.width + Ae.sp12
        width: Math.max(0, right.x - Ae.sp12 - x)
        height: parent.height
        Row {
            anchors.verticalCenter: parent.verticalCenter
            spacing: Ae.sp8
            AeIcon {
                visible: row.glyph !== "" && row.middle !== "stage" && row.middle !== "none"
                iconName: row.glyph
                color: Ae.ink(Ae.kindTone(row.shownKind), Ae.panel)
                anchors.verticalCenter: parent.verticalCenter
            }
            AeControl {
                id: saidHost
                activeFocusOnTab: false
                keyActivates: false
                width: said.width
                height: said.height
                anchors.verticalCenter: parent.verticalCenter
                tip: row.shownWords !== row.words || said.truncated ? row.words : ""
                Accessible.ignored: true
                AeText {
                    id: said
                    text: Ae.nb(row.shownWords)
                    // one line; a failure's or the engine's words must show, so the census fails them if they are cut
                    mustShow: row.wordsMatter
                    elide: row.lastResort ? Text.ElideRight : Text.ElideNone
                    wrapMode: Text.NoWrap
                    maximumLineCount: 1
                    color: Ae.ink("text1", Ae.panel)
                    tabular: true
                    width: Math.max(0, Math.min(Math.ceil(implicitWidth), row.wordsRoom))
                }
            }
            AeProgressBar {
                visible: row.middle === "stage"
                // the bar gives way first, down to 64 px, before any word, the percentage or Stop
                width: Math.max(64, Math.min(240, mid.width - row.glyphRoom - said.width - row.stageTailMin + 64))
                value: row.progress
                passBoundary: row.passBoundary
                anchors.verticalCenter: parent.verticalCenter
            }
            AeText {
                visible: row.middle === "stage"
                text: Math.round(row.progress * 100) + " %"
                tabular: true
                color: Ae.ink("text2", Ae.panel)
                elide: Text.ElideNone
                anchors.verticalCenter: parent.verticalCenter
            }
            AeButton { visible: row.middle === "stage" && !row.compact; text: "Stop this image"; kind: "secondary"; onActivated: row.stopImage(); anchors.verticalCenter: parent.verticalCenter }
            AeIconButton { visible: row.middle === "stage" && row.compact; iconName: "stop"; label: "Stop this image"; onActivated: row.stopImage(); anchors.verticalCenter: parent.verticalCenter }
            Repeater {
                model: row.actionsShown
                AeButton {
                    required property int index
                    kind: "secondary"
                    text: row.actionLabel(index, row.shortActions)
                    tip: text !== row.actions[index].text ? row.actions[index].text : ""
                    a11yName: row.actions[index].text
                    onActivated: row.action(index)
                    anchors.verticalCenter: parent.verticalCenter
                }
            }
            AeIconButton {
                id: moreBtn
                visible: row.wordsMatter && row.moreShown
                iconName: "more"
                label: row.actionsShown < (row.hasActions ? row.actions.length : 0)
                       ? row.actions[row.actionsShown].text + (row.actions.length - row.actionsShown > 1 ? " and more" : "") + (row.hasMore ? " and more ways to recover" : "")
                       : "More ways to recover"
                onActivated: row.moreRequested()
                anchors.verticalCenter: parent.verticalCenter
            }
        }
    }

    Row {
        id: right
        x: row.width - width - Ae.sp8
        anchors.verticalCenter: parent.verticalCenter
        spacing: Ae.sp4
        AeIconButton { visible: row.form !== "narrow"; iconName: "before"; label: "Before"; shortcut: "hold Space"; chosen: row.beforeOn; disabled: !row.hasResult; disabledReason: "Before needs a result or a live preview."; onActivated: row.beforeToggled() }
        Item { visible: row.form !== "narrow"; width: Ae.sp4; height: 1 }
        AeIconButton { visible: row.viewsShown; iconName: "single"; label: "Single"; shortcut: "Ctrl+Alt+1"; chosen: row.viewMode === "single"; disabled: !row.hasImage; disabledReason: "Add an image first."; onActivated: row.viewChosen("single") }
        AeIconButton { visible: row.viewsShown; iconName: "split"; label: "Split"; shortcut: "Ctrl+Alt+2"; chosen: row.viewMode === "split"; disabled: !row.hasResult; disabledReason: "Split needs a result or a live preview."; onActivated: row.viewChosen("split") }
        AeIconButton { visible: row.viewsShown; iconName: "sideBySide"; label: "Side by side"; shortcut: "Ctrl+Alt+3"; chosen: row.viewMode === "side"; disabled: !row.hasResult; disabledReason: "Side by side needs a result or a live preview."; onActivated: row.viewChosen("side") }
        // Compare versions: chosen while Compare is open, and the way out of it
        AeIconButton { objectName: "compareButton"; visible: row.viewsShown; iconName: "compare"; label: row.viewMode === "compare" ? "Close Compare" : "Compare versions"
                       chosen: row.viewMode === "compare"; disabled: !row.hasVersions; disabledReason: "Compare needs a result."
                       onActivated: row.viewChosen(row.viewMode === "compare" ? "single" : "compare") }
        // folded, compact and narrow: the views in one menu button that shows the current view's glyph; narrow adds
        // Before and Protected areas to that menu (each with its key)
        AeIconButton {
            id: viewMenuBtn
            visible: !row.viewsShown
            opensMenu: true
            iconName: row.viewGlyph
            label: "View"
            valueText: row.viewLabel + (row.form === "narrow" && row.beforeOn ? ", Before on" : "") + (row.form === "narrow" && row.protectOn ? ", Protected areas on" : "")
            shortcut: "Ctrl+Alt+1 to 3"
            disabled: !row.hasImage
            disabledReason: "Add an image first."
            onMenuRequested: row.viewMenuRequested()
        }
        Item { visible: row.form !== "narrow"; width: Ae.sp4; height: 1 }
        AeIconButton { visible: row.form !== "narrow"; iconName: "protect"; label: "Protected areas"; chosen: row.protectOn; disabled: !row.hasImage; disabledReason: "Add an image first."; onActivated: row.protectToggled() }
        Item { visible: row.form !== "narrow"; width: Ae.sp8; height: 1 }
        AeZoomControl { id: zoomCtl; form: row.form === "full" ? "full" : (row.form === "narrow" ? "menu" : "compact"); zoom: row.zoom; fit: row.fit
                        disabled: !row.hasImage; disabledReason: "Zoom needs an image."; onMenuRequested: row.zoomMenuRequested()
                        onZoomIn: row.zoomIn(); onZoomOut: row.zoomOut() }
    }
}
