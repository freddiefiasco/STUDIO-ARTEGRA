import QtQuick
import QtQuick.Window
import "../ae"
import "logic.js" as L

// The right panel (S02, S03, S04, S13, S14): 296 wide at
// every window width, running to the window's foot. Top to bottom: the navigator (150); the body, which scrolls under
// the pinned navigator and foot with a visible track and a 1 px rule on the pinned edge while content is under it;
// the cost band; the white commit band.
// The body has one slot and four views, chosen by what is checked, never by inserting anything above the form:
//   list      Upscale, the one divider, Mode as rows (mark, name, time for the checked images, job line and limits)
//   settings  Upscale, the divider, the chosen mode's settings opened in place: Look, Fine-tuning (three rows in every
//             mode, disabled outside Redux with "Redux only"), Protect, Variation and description
//   record    Made with, read-only, for a running or finished image (only running or finished images are checked)
//   protect   the Protect workspace (from Edit areas…)
Item {
    id: panel
    property var session: null
    property var app: null
    property var canvas: null
    property string view: "list"             // list | settings (the person's choice); record and protect follow below
    property bool protectOpen: false
    property bool foldOpen: false
    property bool matchEarlier: false
    property var protectBefore: null
    // what last changed the body, for the capture's clip gate: a swap of views, a
    // disclosure with the controls it revealed, or a scroll that brought a focused or targeted control into view
    property var lastChange: ({ kind: "", view: "", revealed: [] })
    // A swap opens the new view at its top (v4 kept the settings' scroll, so Protect opened with its title and Undo cut
    // under the navigator) and cross-fades: the old view, frozen in `ghost`, fades out while the
    // new one fades in moving 12 px in the reading direction (v4 swapped at once). Under Reduce
    // motion the move is 0 and the fade 120 ms. A control left focused in the old view hands its focus on (repairFocus).
    readonly property var viewRank: ({ list: 0, settings: 1, record: 1.5, protect: 2 })
    property string prevView: "list"
    property int swapDir: 1
    readonly property bool swapping: swapAnim.running
    // only what changes moves: the old view fades where it is; the new view's own part slides its 12 px, and the Upscale
    // block moves only when it comes or goes with the view (list and settings share it, so it stays still between them)
    property real swapShift: 0
    property bool upscaleShared: false
    readonly property var motion: ({ opacity: Math.round(content.opacity * 100) / 100, travel: Math.round(swapShift * 10) / 10,
                                     ghost: Math.round(ghost.opacity * 100) / 100, view: shownView })
    onShownViewChanged: {
        lastChange = { kind: "swap", view: shownView, revealed: [] }
        swapDir = (viewRank[shownView] || 0) >= (viewRank[prevView] || 0) ? 1 : -1
        upscaleShared = (prevView === "list" || prevView === "settings") && (shownView === "list" || shownView === "settings")
        prevView = shownView
        ghost.frozenY = body.contentY
        ghost.live = false
        tailRoom = 0
        body.contentY = 0
        // below the floor a mode's settings open with their header at the body's top (the Upscale section above it,
        // a scroll away), so the click shows what it opened (at 960 x 540 only "← Bolt" showed)
        if (shownView === "settings") Qt.callLater(showSettingsHead)
        swapAnim.stop()
        if (Ae.durSwap > 0) swapAnim.start()
        else { ghost.opacity = ghost.rest; ghost.live = true }
        Qt.callLater(repairFocus)
    }
    function showSettingsHead() {
        if (shownView !== "settings") return
        content.forceLayout()
        var y = settingsCol.mapToItem(body.contentItem, 0, 0).y
        // only when the header would sit in the body's lower half: at 1280 x 800 and above the panel opens at its top
        if (y <= body.height / 2) return
        var top = y - Ae.sp8
        // the top edge falls between two controls, never through one: the scale line's two lines end just above the
        // header in the short form, so the edge rises to 8 px above the scale line and shows it whole (pre-pass:
        // at 960 x 540 the edge cut the scale line's second line)
        var sl = scaleSlot.visible ? scaleSlot.mapToItem(body.contentItem, 0, 0).y : -1
        if (sl >= 0 && sl < top && sl + scaleSlot.height > top) top = sl - Ae.sp8
        body.contentY = Math.max(0, Math.min(Math.max(0, body.contentHeight - body.height), top))
    }
    // the focus was on a control of the old view (a click on Back gives it the focus): it moves to the control that
    // opened this view when known, else to the new view's first control in keyboard mode, else to the panel itself, so
    // no key reaches a hidden control (the hidden Split seam took the picture's arrows in v4)
    property Item opener: null
    function repairFocus() {
        var w = panel.Window.window, f = w ? w.activeFocusItem : null
        if (!f || f.visible) return
        for (var a = f.parent; a; a = a.parent) if (a === body.contentItem) {
            if (opener && opener.visible) { opener.forceActiveFocus(Qt.OtherFocusReason); return }
            panel.focusFirst()
            return
        }
    }
    function focusFirst() {
        function walk(it) {
            if (!it || !it.visible) return null
            if (it.activeFocusOnTab && it !== panel) return it
            var kids = it.children || []
            for (var i = 0; i < kids.length; ++i) { var r = walk(kids[i]); if (r) return r }
            return null
        }
        var first = Ae.keyboardMode ? walk(content) : null
        if (first) first.forceActiveFocus(Qt.TabFocusReason); else panel.forceActiveFocus(Qt.OtherFocusReason)
    }
    // a disclosure that opens brings what it revealed into view, its last field 8 px above the cost band, by pointer or
    // keyboard (v4 left both fields under the bands at 1280 x 800)
    onFoldOpenChanged: { if (foldOpen) Qt.callLater(revealFold); else tailRoom = 0 }
    property real tailRoom: 0           // room past the content's end that an opened fold's snapped edge needs
    function revealFold() {
        if (!foldOpen) return
        foldCol.forceLayout(); settingsCol.forceLayout(); content.forceLayout()
        var last = foldCol.children[foldCol.children.length - 1]
        var first = foldCol.children[0]
        if (last) {
            var bottom = last.mapToItem(body.contentItem, 0, 0).y + last.height
            var top = first.mapToItem(body.contentItem, 0, 0).y
            var want = bottom - body.height + Ae.sp8
            if (want > body.contentY) {
                // the top edge falls between two controls, 8 px above the first one wholly shown, never through one:
                // every control of the body is a candidate, the Upscale section's included (at 1920 x 1080 the 79 px
                // the fold needed cut the scale control's cells under the navigator)
                var tops = []
                var walk = function (it) {
                    if (!it || !it.visible) return
                    var named = String(it.objectName || "")
                    if (it !== content && it.height > 0 && (it.activeFocusOnTab || named.indexOf("panel_") === 0)) tops.push(it.mapToItem(body.contentItem, 0, 0).y - Ae.sp8)
                    var kids = it.children || []
                    for (var i = 0; i < kids.length; ++i) walk(kids[i])
                }
                walk(content)
                tops.sort(function (a, b) { return a - b })
                var snap = want
                for (var k = 0; k < tops.length; ++k) if (tops[k] >= want - 0.5) { snap = tops[k]; break }
                snap = Math.min(snap, top - Ae.sp8)
                // the body gets the few pixels of room the snapped edge needs past its end (at 1920 x 1080 the content
                // ran out 5 px short, and the edge fell through the Output well)
                var room = Math.max(0, body.contentHeight - tailRoom - body.height)
                tailRoom = Math.max(0, Math.ceil(snap - room))
                body.contentY = Math.max(0, snap)
            }
        }
        lastChange = { kind: "disclose", view: shownView, revealed: ["panel_variation", "panel_description"] }
    }
    function noteScroll(f) { if (f === body) lastChange = { kind: "scroll", view: shownView, revealed: [] } }
    function bodyReport() {
        var p = body.mapToItem(null, 0, 0)
        return { top: Math.round(p.y * 10) / 10, bottom: Math.round((p.y + body.height) * 10) / 10, contentY: Math.round(body.contentY * 10) / 10 }
    }
    readonly property real dpr: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
    readonly property var s: session
    readonly property bool hasScope: s && s.scope.length > 0
    readonly property var shownView: protectOpen ? "protect" : (!hasScope && s && s.viewed && !s.isEditable(s.viewed) ? "record" : (hasScope ? view : "list"))
    readonly property var scope: s ? s.scope : []
    // the images a typed Variation or Description is for: those checked when the typing began
    property var fieldIds: []
    function scopeIds() { return scope.map(function (im) { return im.id }) }
    readonly property var mode: s ? L.sharedMode(scope) : null
    readonly property string modeOpen: mode || (scope.length ? scope[0].settings.mode : "standard")
    // the limits the controls draw: the checked images' own mode, or with modes mixed the widest of them (Redux when any
    // is Redux; with Bolt and Turbo images only, the union of their modes' limits, mode "mixed"), never the first
    // image's for all; a value an image's mode can't make is fitted to that mode when it is chosen, with Undo (Session.edit).
    // One rule with the Look menu's reasons (Session.limitsFor)
    readonly property var limits: s ? s.limitsFor(scope) : ({ mode: "standard", rules: null })
    readonly property string limitsMode: limits.mode
    readonly property var rules: s ? limits.rules : null
    // the modes' limits (L.modeRules on /health), Halo Reduction (beta)'s caveat (/api/controls), the output's colour
    // (/health output); a figure the service has not given is left out of the words
    readonly property var health: s ? s.health : null
    // what the service has said (every word with a scale or a Look in it reads these; [] while nothing has answered) ...
    readonly property var scalesSaid: L.scalesSaid(health, s ? s.controls : null, s ? s.images : [])
    readonly property var looksSaid: L.looksSaid(health, s ? s.controls : null)
    // ... and the cells the controls draw: the same lists, or the design's cells before any answer
    readonly property var scaleChoices: L.scaleChoices(health, s ? s.controls : null, s ? s.images : [])
    readonly property var lookChoices: L.lookChoices(health, s ? s.controls : null)
    // the service's own words for the checked images' small cards (/api/inputs scales[s].warnings, small_card): in the
    // mode rows' tooltips, each message once
    readonly property var cardWords: L.cardWarnings(scope)
    function joinTips(list) { return list.filter(function (t) { return !!t }).join(" ") }
    // triggers and bands the window and the capture's real input reach by name
    readonly property alias costBand: cost
    readonly property alias commitBand: commit
    readonly property alias modeMenuTrigger: modeMenuButton
    readonly property alias lookTrigger: lookControl
    readonly property alias scaleControl: scaleCells
    readonly property alias scaleLine: scaleSlot
    // the scale line says a mode's move only while it is on screen; otherwise the toast says it (Session.edit)
    Binding { target: panel.s; property: "scaleLineShown"; value: panel.visible && scaleSlot.visible && !panel.protectOpen && panel.shownView !== "record"; when: !!panel.s }
    width: Ae.wPanel
    // at the supported floor and on short panels the navigator folds to a strip, so both mode rows and a record's actions
    // stand clear of the cost band at rest (at 1280 x 672 Bolt's row sat wholly behind it)
    readonly property int navShown: height < 700 ? 96 : Ae.navH
    // ------------------------------------------------------------------ the short form
    // The Halo Reduction (beta) switch stands whole above the cost band at rest from the 1280 x 672 floor up with this
    // build's two mode rows, and from 1280 x 800 up with Turbo's row too (at the floor with Turbo's row, 34 px of the
    // 56 px row are under the band and the Mode title says its state): when the list's full measures can't hold the
    // mode rows and the switch over the bands, the panel
    // takes its short form, decided by the window's height and the rows the engine shows, never by what a state says
    // (G6): the Upscale section 8 px apart with its title row 24, Mode's title row 24, the mode rows at a 56 px pitch.
    // Version 6 appended the switch under the stack, wholly under the band at the floor.
    readonly property int rowsShown: s ? 1 + (s.rulesFast.shown ? 1 : 0) + (s.rulesTurbo.shown ? 1 : 0) : 2
    readonly property real bodyRoom: height - navShown - 1 - 2 * Ae.hBand
    // the list at full measures: Upscale (4 + 12 + 32 + 12 + 32 + 12 + 32 + 12 + 16 + 12 + 32 + 12 + 4), the rule,
    // Mode's title (12 + 32 + 4), the rows, 4 and the switch's 56
    readonly property real fullNeed: 224 + 1 + 48 + rowsShown * Ae.hModeRow + Ae.sp4 + Ae.hSettingRow
    readonly property bool shortForm: bodyRoom < fullNeed
    readonly property int modePitch: shortForm ? 56 : Ae.hModeRow
    // the short list: Upscale (8 + 24 + 8 + 32 + 8 + 32 + 8 + 16 + 8 + 32 + 8), the rule, Mode's title (8 + 24 + 4)
    readonly property real shortNeed: 184 + 1 + 36 + rowsShown * 56 + Ae.sp4 + Ae.hSettingRow
    // below the floor even the short form can't hold the switch: the Mode title says its state while it is out of view
    readonly property bool haloRowHidden: shortForm && bodyRoom < shortNeed
    // ------------------------------------------------------------------ Halo Reduction (beta)
    // one set of bindings for both switch rows (the mode list's and every mode's settings), from the session's one rule
    // (Session.haloOn): chosen when every image the panel edits runs with it, mixed when some do (drawn mixed),
    // unavailable with its reason while the service does not list it; one line, the hint shortened to one
    // line, its 4x caveat in its place when a checked image is at 4x or more, the brief's whole words in the
    // tooltip with what a click does when mixed
    readonly property bool haloListed: !!(s && s.haloAdvertised)
    // v6 Turbo (turbo:qa-fix): the images the switch can run it on; a checked Turbo image is not one of them until
    // the service runs it on Turbo (/health engine.turbo.halo), so the switch is never drawn On for it
    readonly property var haloScope: s ? scope.filter(function (im) { return s.haloTakes(im) }) : []
    readonly property int haloTurboOut: haloListed ? scope.length - haloScope.length : 0
    readonly property int haloOnCount: s ? scope.filter(function (im) { return s.haloOn(im) }).length : 0
    readonly property bool haloMixed: haloListed && haloOnCount > 0 && haloOnCount < haloScope.length
    readonly property bool haloAll: haloListed && haloScope.length > 0 && haloOnCount === haloScope.length
    // its caveat's scale is the service's listing's (/api/controls halo_reduction caveat_from_factor; the design wrote "4×")
    readonly property int haloFrom: L.haloCaveatFrom(s ? s.controls : null)
    readonly property int topScale: scope.reduce(function (m, im) { return Math.max(m, im.settings.scale) }, 0)
    readonly property bool haloAt4: haloFrom > 0 && topScale >= haloFrom
    // (n: the images it can run on; while the service does not list it, every checked image, so its line is its reason)
    readonly property string haloSentence: L.haloSentence(haloListed, haloOnCount, haloListed ? haloScope.length : scope.length, topScale, haloFrom, haloTurboOut)
    readonly property string haloTip: L.haloTip(haloFrom, haloMixed, haloScope.length, haloTurboOut)
    // the switch's reason when it can't be used: nothing checked, the service does not list it, or every checked image is in
    // Turbo, which it has not been tested with yet
    readonly property bool haloDisabled: scope.length === 0 || !haloListed || haloScope.length === 0
    readonly property string haloReason: scope.length === 0 ? Ae.say.noneReady : (!haloListed ? "This engine can't reduce halos yet." : L.HALO_TURBO_REASON)
    readonly property string haloNote: haloRowHidden && haloOnCount > 0
                                       ? "Halo Reduction (beta) on" + (haloOnCount < scope.length ? " for " + L.grouped(haloOnCount) + " of " + L.grouped(scope.length) : "") : ""
    readonly property alias haloSwitch: haloSwitch
    Rectangle { anchors.fill: parent; color: Ae.panel }
    Rectangle { width: 1; height: parent.height; color: Ae.line }

    // ------------------------------------------------------------------ navigator
    AeNavigator {
        id: nav
        objectName: "panel_navigator"
        x: 1
        width: parent.width - 1
        height: panel.navShown
        source: s && s.viewed ? s.service.mediaUrl(s.viewed.proxyPath) : ""
        view: panel.canvas ? panel.canvas.viewRect : Qt.rect(0, 0, 1, 1)
        onMoved: (r) => { if (panel.canvas) panel.canvas.setView(r) }
        Connections {
            target: nav.hoverArea
            function onPressed(m) { panel.navTo(m) }
            function onPositionChanged(m) { if (nav.hoverArea.pressed) panel.navTo(m) }
        }
    }
    function navTo(m) {
        if (!canvas) return
        var px = Ae.sp16, pw = nav.width - 2 * Ae.sp16, py = Ae.sp8, ph = nav.height - 2 * Ae.sp8
        var ar = canvas.vw / Math.max(1, canvas.vh)
        var dw = Math.min(pw, ph * ar), dh = dw / ar
        var ox = px + (pw - dw) / 2, oy = py + (ph - dh) / 2
        canvas.cx = Math.max(0, Math.min(1, (m.x - ox) / dw))
        canvas.cy = Math.max(0, Math.min(1, (m.y - oy) / dh))
        canvas.clampCentre()
    }
    Rectangle { y: panel.navShown; x: 1; width: parent.width - 1; height: 1; color: Ae.line }

    // ------------------------------------------------------------------ body
    Flickable {
        id: body
        x: 1
        y: panel.navShown + 1
        width: parent.width - 1
        height: parent.height - y - 2 * Ae.hBand
        contentHeight: content.height + Ae.sp16 + panel.tailRoom
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        onContentYChanged: Ae.layoutTick++
        // the body's own ground, so the swap's frozen copy (ghost) is opaque panel, never the renderer's black, and the
        // cross-fade mixes the two views without darkening
        Rectangle { z: -1; width: body.width; height: Math.max(body.height, body.contentHeight); color: Ae.panel }
        Column {
            id: content
            x: Ae.panelInset - 1
            width: Ae.panelContent
            // ---------------------------------------------- Upscale
            Column {
                visible: panel.shownView === "list" || panel.shownView === "settings"
                transform: Translate { x: panel.upscaleShared ? 0 : panel.swapShift }
                width: parent.width
                spacing: panel.shortForm ? Ae.sp8 : Ae.sp12
                Item { width: 1; height: panel.shortForm ? 0 : Ae.sp4 }
                // when the checked images' scales differ, the title row says so where the scope note sits, as every other
                // Mixed control says it (no cell is chosen and nothing said Mixed)
                AeSectionTitle { objectName: "panel_upscaleTitle"; text: "Upscale"; height: panel.shortForm ? Ae.sp24 : Ae.hControl
                                 note: panel.app && panel.app.scopeNote() !== "" ? panel.app.scopeNote() : (scaleCells.mixed ? "Mixed scales" : "") }
                AeSegmented { controlled: true;
                    id: scaleCells
                    objectName: "panel_scale"
                    width: parent.width
                    label: "Scale"
                    readonly property var imgs: panel.scope
                    // the service's scale choices (L.scaleChoices), each with its reason when it can't be used
                    cells: panel.scaleChoices.map(function (sc) {
                        var why = panel.rules ? L.scaleReason(sc, panel.limitsMode, panel.rules, imgs) : ""
                        return { text: L.scaleWord(sc), value: sc, reason: why }
                    })
                    readonly property var sharedScale: L.shared(panel.scope, "scale")
                    current: sharedScale ? panel.scaleChoices.indexOf(sharedScale) : 0
                    mixed: panel.scope.length > 0 && sharedScale === null
                    disabled: panel.scope.length === 0
                    disabledReason: Ae.say.noneReady
                    onPicked: (i, v) => panel.s.setScale(v)
                }
                AeWell {
                    objectName: "panel_output"
                    width: parent.width
                    label: "Output"
                    readonly property var one: panel.outputOne()
                    value: one ? L.sizeWords(one[0], one[1]) : (panel.scope.length > 1 ? "Mixed sizes" : "")
                    unit: one ? "px" : ""
                }
                AeText {
                    width: parent.width
                    role: "meta"
                    tabular: true
                    readonly property var one: panel.outputOne()
                    readonly property var big: panel.outputLargest()
                    text: Ae.nb(one ? Ae.paperLine(one[0], one[1]) : (big ? "Largest " + L.sizeWords(big[0], big[1]) + " px, " + Ae.mpWords(big[0], big[1]) : ""))
                    color: Ae.ink("text3", Ae.panel)
                }
                // The scale line: two lines under the scales in every list and settings state, nothing checked included,
                // so the Mode list and the settings never move (G6), and never
                // blank: in order, the note a mode's move left with its Undo, the
                // mode's own limit ("4× and above are Redux only.") with the scales the planner refuses, the
                // scales the planner refuses, or what every checked image can take.
                Item {
                    id: scaleSlot
                    objectName: "panel_scaleLine"
                    width: parent.width
                    height: 2 * Ae.lineOf("meta")
                    readonly property var moved: panel.s && panel.s.movedNote && panel.s.undoStack.length === panel.s.movedNote.depth ? panel.s.movedNote : null
                    // the fact in its whole form when its two lines hold it, else its short form (the service's lighter
                    // setting first, which is what will happen at the chosen scale; the cells keep each refused scale's
                    // reason): measured as the line draws it, so the slot never needs a third line
                    readonly property var facts: panel.scaleFacts()
                    readonly property string text: moved ? moved.text : (facts.short === "" || scaleMeter.lineCount <= 2 ? facts.whole : facts.short)
                    readonly property bool undoShown: !!moved
                    AeText {
                        id: scaleMeter
                        visible: false
                        Accessible.ignored: true
                        width: parent.width
                        role: "meta"
                        tabular: true
                        wrapMode: Text.Wrap
                        elide: Text.ElideNone
                        text: Ae.nb(scaleSlot.facts.whole)
                    }
                    AeText {
                        width: parent.width - (undoMoved.visible ? undoMoved.width + Ae.sp8 : 0)
                        height: parent.height
                        verticalAlignment: scaleSlot.moved ? Text.AlignVCenter : Text.AlignTop
                        role: "meta"
                        tabular: true
                        wrapMode: Text.Wrap
                        elide: Text.ElideNone
                        text: Ae.nb(scaleSlot.text)
                        color: Ae.ink(scaleSlot.moved ? "text1" : "text2", Ae.panel)
                    }
                    AeButton {
                        id: undoMoved
                        objectName: "panel_undoMoved"
                        visible: !!scaleSlot.moved
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        kind: "quiet"
                        text: "Undo"
                        onActivated: panel.s.undo()
                    }
                }
                Item { width: 1; height: panel.shortForm ? 0 : Ae.sp4 }
            }
            Rectangle {
                visible: panel.shownView === "list" || panel.shownView === "settings"
                x: -Ae.panelInset + 1
                width: panel.width - 1
                height: 1
                color: Ae.line
            }
            // ---------------------------------------------- Mode as rows
            Column {
                visible: panel.shownView === "list"
                transform: Translate { x: panel.swapShift }
                width: parent.width
                spacing: 0
                Item { width: 1; height: panel.shortForm ? Ae.sp8 : Ae.sp12 }
                AeSectionTitle { objectName: "panel_modeTitle"; text: "Mode"; height: panel.shortForm ? Ae.sp24 : Ae.hControl
                                 note: panel.haloNote !== "" ? panel.haloNote : (panel.matchEarlier ? "Match earlier results on" : "") }
                Item { width: 1; height: Ae.sp4 }
                Repeater {
                    model: ["standard", "fast", "turbo"]
                    AeModeRow {
                        required property string modelData
                        readonly property var r: panel.s ? panel.s.rulesOf(modelData) : null
                        readonly property var est: panel.s && panel.s.estimate && panel.s.estimate.modes ? panel.s.estimate.modes[modelData] : null
                        readonly property int over: panel.overLimit(modelData)
                        // the checked images set above the scale this mode makes: its row says the scale it would make,
                        // beside the time for that scale (v3 set Bolt's 2× time beside Redux's 4× with only its standing
                        // line)
                        readonly property int overScale: panel.overScale(modelData)
                        readonly property bool sizeBites: over > 0 && over < panel.scope.length
                        objectName: "modeRow_" + modelData
                        visible: !!r && r.shown
                        x: -Ae.sp8
                        width: Ae.panelContent + Ae.sp16
                        pitch: panel.modePitch
                        mode: modelData
                        chosen: panel.mode === modelData
                        // the mode's job and its limits, built from the service's figures (L.jobLine, L.limitsLine):
                        // the design's words. Turbo's words: the job line keeps its caveat within the row's 220 px, the whole line and the
                        // limits in the tooltip. The tooltip also carries the service's own sentences:
                        // why it refuses an image for memory, and a small card's message
                        readonly property string standing: L.limitsLine(modelData, r, panel.scalesSaid, panel.looksSaid)
                        jobLine: L.jobLine(modelData, r, panel.scalesSaid, panel.looksSaid)
                        jobTip: panel.joinTips([modelData === "turbo" ? panel.joinTips([L.TURBO_JOB_LINE, standing]) : ""].concat(panel.cardWords))
                        limitsTip: panel.joinTips(L.refusalMessages(panel.scope, modelData, r).concat([standing]).concat(panel.cardWords))
                        // the service's time for exactly the checked images in this mode, limits included
                        // never a blank slot: the time for the images this mode can take, "None fit" when the
                        // planner refuses all of them at their scale, "Time not known" when the engine could not say
                        time: panel.scope.length === 0 ? "" : (est ? (est.available ? (est.placeholder ? est.placeholder
                              : (est.known === false ? "Time not known" : (est.counted === 0 ? "None fit" : L.durationWords(est.minutes)))) : "") : "Estimating…")
                        busy: !!r && r.checking
                        busyText: "Checking " + Ae.modeLabel(modelData) + "'s files…"
                        disabled: !!r && r.unusable
                        disabledReason: Ae.modeUnusable(modelData)
                        disabledLine: Ae.say.repairShort
                        dimmed: over > 0 && over === panel.scope.length
                        dimmedText: over === 1 ? "The checked image is too large for " + Ae.modeLabel(modelData) + "." : "All " + over + " checked images are too large for " + Ae.modeLabel(modelData) + "."
                        error: sizeBites || (!dimmed && overScale > 0)
                        errorKind: "limit"
                        // the size figure only when every image it refuses is refused for its size (1.3 B: a refusal
                        // for this computer's memory is not about megapixels)
                        errorText: sizeBites ? L.staysWords(over, panel.scope.length, modelData, L.staysFigure(panel.scope, modelData, r)) : panel.scaleMoveWords(modelData, overScale)
                        lineShort: sizeBites ? L.grouped(over) + " of " + L.grouped(panel.scope.length) + (over === 1 ? " stays" : " stay") + " in Redux."
                                             : (overScale > 0 ? panel.scaleMoveWords(modelData, overScale) : "")
                        onActivated: { if (!dimmed) panel.s.setMode(modelData); panel.view = "settings" }
                    }
                }
                // Halo Reduction (beta), directly under the Mode rows:
                // per image
                // like the mode, off by default, its one line in plain words and no promise that halos go. Mixed when
                // the checked images differ (said in its line; turning it on sets it for all). Unavailable, with its
                // reason, until the service lists it (Session.haloAdvertised).
                Item { width: 1; height: Ae.sp4 }
                AeSwitchRow {
                    id: haloSwitch
                    objectName: "panel_halo"
                    x: -Ae.sp8
                    width: Ae.panelContent + Ae.sp16
                    controlled: true
                    text: "Halo Reduction (beta)"
                    chosen: panel.haloAll
                    mixed: panel.haloMixed
                    reasonInSentence: true
                    sentence: panel.haloSentence
                    tip: panel.haloTip
                    // above the row where the cost band is near (under it, the tip covered the band's time)
                    tipBelow: panel.height >= 900
                    disabled: panel.haloDisabled
                    disabledReason: panel.haloReason
                    onToggled: (v) => panel.s.setHalo(panel.haloMixed ? true : v)
                }
            }
            // ---------------------------------------------- a mode's settings, opened in place
            // the settings fit the panel at 1920 x 1080 with the scale line filled (v2 cut its last row 19 px under the
            // foot): 12 px under the divider, Fine-tuning's title and sliders as one group 4 px apart, and
            // the 24 px of air the direction gives between Fine-tuning and Protect (v2 drew 36)
            Column {
                id: settingsCol
                visible: panel.shownView === "settings"
                transform: Translate { x: panel.swapShift }
                width: parent.width
                spacing: Ae.sp12
                Item { width: 1; height: 0 }
                Item {
                    width: parent.width
                    height: Ae.hControl
                    // the back arrow's stroke sits on the content line: its 32 px button bleeds 8 px left
                    Row {
                        x: -Ae.sp8
                        spacing: Ae.sp8
                        anchors.verticalCenter: parent.verticalCenter
                        AeIconButton { id: backButton; objectName: "settingsBack"; iconName: "back"; label: "Back to the modes"; onActivated: panel.view = "list" }
                        AeModeMark { mode: panel.modeOpen; chosen: true; color: Ae.text1; anchors.verticalCenter: parent.verticalCenter }
                        AeText { role: "title"; text: panel.mode ? Ae.modeLabel(panel.mode) : Ae.say.mixed; anchors.verticalCenter: parent.verticalCenter; elide: Text.ElideNone }
                    }
                    AeIconButton {
                        id: modeMenuButton
                        objectName: "panel_modeMenu"
                        anchors.right: parent.right
                        iconName: "more"
                        label: "Mode menu"
                        opensMenu: false
                        onActivated: panel.app.openModeMenu(modeMenuButton)
                        onMenuRequested: panel.app.openModeMenu(modeMenuButton)
                    }
                }
                // Halo Reduction (beta) under the mode's header, as under the mode rows, so a click on a mode row never
                // takes it out of sight: the same bindings, its own name for the capture
                AeSwitchRow {
                    id: haloSwitchSettings
                    objectName: "panel_haloSettings"
                    x: -Ae.sp8
                    width: Ae.panelContent + Ae.sp16
                    controlled: true
                    text: "Halo Reduction (beta)"
                    chosen: panel.haloAll
                    mixed: panel.haloMixed
                    reasonInSentence: true
                    sentence: panel.haloSentence
                    tip: panel.haloTip
                    // above the row where the cost band is near (under it, the tip covered the band's time)
                    tipBelow: panel.height >= 900
                    disabled: panel.haloDisabled
                    disabledReason: panel.haloReason
                    onToggled: (v) => panel.s.setHalo(panel.haloMixed ? true : v)
                }
                AeSegmented { controlled: true;
                    width: parent.width
                    objectName: "panel_look"
                    label: "Look"
                    labelRow: true
                    readonly property var lk: L.sharedLook(panel.scope)
                    // all five Looks in sight, three over two, each with its state and, on hover, its line,
                    // on one
                    // grid, Heavy and Extreme under Light and Default, the hovered Look's line written
                    // in the line under the Look, never in a floating box over it
                    wrapRows: true
                    equalCells: true
                    hintInLine: true
                    cells: panel.lookChoices.map(function (l) { return { text: l, value: l, reason: panel.rules ? L.lookReason(l, panel.limitsMode, panel.rules) : "", hint: L.LOOK_LINES[l] || "" } })
                    current: lk && lk !== "Custom" ? panel.lookChoices.indexOf(lk) : -1
                    mixed: panel.scope.length > 0 && lk === null
                    noneText: lk === "Custom" ? "Custom" : ""
                    generalTip: "How much new detail the engine invents. Light keeps planting's species; Extreme adds the most."
                    onPicked: (i, v) => panel.s.setLook(v)
                    onOpenRequested: panel.app.openLookMenu(lookControl, cells)
                    id: lookControl
                }
                // one line under the Look in every settings state, so nothing below it moves: what the chosen Look does,
                // that the sliders match no Look (Custom), or that the images differ (Mixed)
                AeText {
                    objectName: "panel_lookLine"
                    width: parent.width
                    role: "meta"
                    text: lookControl.lineHint !== "" ? lookControl.lineHint : (panel.scope.length ? L.lookLine(L.sharedLook(panel.scope)) : "")
                    color: Ae.ink("text2", Ae.panel)
                    elide: Text.ElideNone
                }
                Column {
                    width: parent.width
                    spacing: Ae.sp4
                AeSectionTitle { objectName: "panel_fineTuning"; height: Ae.sp24; titleRole: "bodyStrong"; text: "Fine-tuning"; note: panel.limitsMode !== "standard" ? "Redux only" : "" }
                Repeater {
                    model: [["creativity", "Creativity", "How much new detail is invented. Example: 50 adds new brick texture; 80 may add new joints."],
                            ["resemblance", "Resemblance", "How closely shapes, edges and layout follow your original. Example: 80 keeps every mullion where it is."],
                            ["restoration", "Restoration", "How much fresh detail plain surfaces and protected areas get. High values can add artefacts."]]
                    AeSlider { controlled: true;
                        required property var modelData
                        objectName: "panel_slider_" + modelData[0]
                        readonly property var v: L.shared(panel.scope, modelData[0])
                        width: Ae.panelContent
                        label: modelData[1]
                        from: 0; to: 100
                        value: v === null ? 50 : v
                        mixed: panel.scope.length > 1 && v === null
                        lookValue: L.lookValues(L.shared(panel.scope, "look") || "Default")[["creativity", "resemblance", "restoration"].indexOf(modelData[0])]
                        disabled: panel.limitsMode !== "standard"
                        disabledReason: "Fine-tuning is Redux only."
                        tip: modelData[2]
                        onMoved: (val) => { if (v === null || Math.round(val) !== v) panel.s.setSlider(modelData[0], val) }
                    }
                }
                }
                // one divider in the panel: Fine-tuning and Protect are parted by 24 px of air, not a rule;
                // every row's words sit on the one 16 px content line, its hover body bleeding 8 px past it
                Item { width: 1; height: 0 }
                AeSwitchRow { controlled: true;
                    x: -Ae.sp8
                    width: parent.width + Ae.sp16
                    objectName: "panel_protect"
                    text: "Protect"
                    readonly property var areas: L.shared(panel.scope, "protect")
                    readonly property var on: L.shared(panel.scope, "protectOn")
                    chosen: on === true
                    sentence: panel.protectSentence(areas)
                    sentenceOff: "Every area may change."
                    onToggled: (v) => { panel.s.setProtectOn(v); chosen = Qt.binding(function () { return L.shared(panel.scope, "protectOn") === true }) }
                }
                AeButton {
                    objectName: "editAreas"
                    kind: "secondary"
                    text: "Edit areas…"
                    onActivated: panel.openProtect()
                }
                AeDisclosureRow {
                    x: -Ae.sp8
                    width: parent.width + Ae.sp16
                    objectName: "panel_variationRow"
                    label: "Variation and description"
                    readonly property var sd: L.shared(panel.scope, "seed")
                    value: sd === null ? Ae.say.mixed : String(sd)
                    chosen: panel.foldOpen
                    onActivated: panel.foldOpen = !panel.foldOpen
                }
                Column {
                    id: foldCol
                    visible: panel.foldOpen
                    width: parent.width
                    spacing: Ae.sp12
                    // both are taken on Enter, when the focus leaves them and before Upscale opens, for the images that
                    // were checked when the typing began; a refresh of the images never replaces what is being typed, and
                    // they hold no more than the service takes (19 digits, 400 characters)
                    AeField {
                        width: parent.width
                        objectName: "panel_variation"
                        label: "Variation"
                        numeric: true
                        grouping: false
                        maxLength: 19
                        value: { var sd = L.shared(panel.scope, "seed"); return sd === null ? "" : String(sd) }
                        placeholder: Ae.say.mixed
                        tip: "A number that picks one of the possible results. The same number gives the same result."
                        onEditingChanged: if (editing) panel.fieldIds = panel.scopeIds()
                        onCommitted: (t) => panel.s.setSeed(L.seedOf(t), panel.fieldIds)
                    }
                    AeField {
                        width: parent.width
                        objectName: "panel_description"
                        label: "Description"
                        maxLength: L.PROMPT_MAX
                        value: { var pr = L.shared(panel.scope, "prompt"); return pr === null ? "" : pr }
                        placeholder: "For example: oak, brass"
                        tip: "Words added to what the engine is told about the image. Up to 400 characters."
                        onEditingChanged: if (editing) panel.fieldIds = panel.scopeIds()
                        onCommitted: (t) => panel.s.setPrompt(t, panel.fieldIds)
                    }
                }
            }
            // ---------------------------------------------- Made with (read-only)
            // The record of the version shown: in Compare it follows the active pane, and its title names
            // that version ("Redux 2×, Strong"), or Before with the source's own facts (P11, v2 showed the latest version
            // whatever pane was outlined). Its actions are one row directly under its
            // last row, scrolling with it (v2 pinned a two-row strip above the cost band, 250 px below a final's
            // record and with an empty second row): the version's next step leads (Upscale again in Redux for a
            // draft; Upscale again… for a final) and the rest are in its More menu.
            Column {
                visible: panel.shownView === "record"
                transform: Translate { x: panel.swapShift }
                width: parent.width
                spacing: Ae.sp12
                Item { width: 1; height: Ae.sp4 }
                Item {
                    width: parent.width
                    height: Ae.hControl
                    AeText { role: "title"; text: panel.recordBefore ? "Before" : "Made with"; anchors.verticalCenter: parent.verticalCenter }
                    Row {
                        visible: !panel.recordBefore
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: Ae.sp8
                        AeModeMark { mode: panel.recordMode; color: Ae.text2; anchors.verticalCenter: parent.verticalCenter }
                        AeText { objectName: "panel_recordVersion"; text: Ae.nb(panel.recordVersionWords()); color: Ae.ink("text1", Ae.panel); tabular: true; elide: Text.ElideNone }
                    }
                }
                AeRecord {
                    width: parent.width
                    rows: panel.recordRows()
                    busy: panel.recordRunning
                    statusText: ""
                    actions: []
                }
                Row {
                    id: recordActionRow
                    objectName: "panel_recordActions"
                    readonly property var acts: panel.recordActions()
                    visible: acts.length > 0
                    spacing: Ae.sp8
                    AeButton {
                        objectName: "panel_recordLead"
                        kind: "secondary"
                        text: recordActionRow.acts.length ? recordActionRow.acts[0].text : ""
                        onActivated: panel.recordAct(recordActionRow.acts[0].text)
                    }
                    AeIconButton {
                        id: recordMore
                        objectName: "panel_recordMore"
                        visible: recordActionRow.acts.length > 1
                        iconName: "more"
                        label: "More for this version"
                        opensMenu: false
                        onActivated: panel.app.openRecordMenu(recordMore, recordActionRow.acts.slice(1).map(function (a) {
                            return { text: a.text, act: function () { panel.recordAct(a.text) } } }))
                    }
                }
            }
            // ---------------------------------------------- the Protect workspace
            Column {
                visible: panel.shownView === "protect"
                transform: Translate { x: panel.swapShift }
                width: parent.width
                spacing: Ae.sp12
                Item { width: 1; height: Ae.sp4 }
                Item {
                    width: parent.width
                    height: Ae.hControl
                    Row {
                        x: -Ae.sp8                  // the back arrow's stroke on the content line
                        spacing: Ae.sp8
                        anchors.verticalCenter: parent.verticalCenter
                        AeIconButton { objectName: "panel_protectBack"; iconName: "back"; label: "Back to the settings"; onActivated: panel.closeProtect() }
                        AeText { role: "title"; text: "Protected areas"; anchors.verticalCenter: parent.verticalCenter; elide: Text.ElideNone }
                    }
                    Row {
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        AeIconButton { objectName: "panel_protectUndo"; iconName: "undo"; label: "Undo"; shortcut: "Ctrl+Z"; disabled: panel.s && panel.s.undoStack.length === 0; disabledReason: "Nothing to undo."; onActivated: panel.s.undo() }
                        AeIconButton { objectName: "panel_protectRedo"; iconName: "redo"; label: "Redo"; shortcut: "Ctrl+Y"; disabled: panel.s && panel.s.redoStack.length === 0; disabledReason: "Nothing to redo."; onActivated: panel.s.redo() }
                    }
                }
                // paragraphs wrap to the column's full width
                AeLines {
                    width: parent.width
                    running: true
                    // the Protect row's own words ("stay as drawn"), so the paragraph runs to the measure
                    // ("…their shape and features." broke after "shape", a short first line)
                    words: "Checked areas stay as drawn. Everything else may gain new detail."
                    color: Ae.ink("text2", Ae.panel)
                }
                Repeater {
                    model: L.PROTECT_ORDER
                    AeCheckBox { controlled: true;
                        required property string modelData
                        objectName: "panel_area_" + modelData
                        readonly property var areas: L.shared(panel.scope, "protect")
                        width: parent.width
                        text: panel.protectLabel(modelData)
                        chosen: !!areas && areas.indexOf(modelData) >= 0
                        mixed: areas === null && panel.scope.some(function (im) { return im.settings.protect.indexOf(modelData) >= 0 })
                        tip: panel.protectHint(modelData)
                        onToggled: (on) => {
                            panel.toggleArea(modelData, on)
                            chosen = Qt.binding(function () { var a = L.shared(panel.scope, "protect"); return !!a && a.indexOf(modelData) >= 0 })
                            mixed = Qt.binding(function () { return L.shared(panel.scope, "protect") === null && panel.scope.some(function (im) { return im.settings.protect.indexOf(modelData) >= 0 }) })
                        }
                    }
                }
                Item { width: 1; height: Ae.sp12 }
                AeSwitchRow { controlled: true;
                    x: -Ae.sp8
                    width: parent.width + Ae.sp16
                    objectName: "panel_showAreas"
                    text: "Show the areas on the picture"
                    chosen: panel.canvas ? panel.canvas.protectTint : false
                    sentence: "A tint marks the protected areas."
                    sentenceOff: "The picture shows no tint."
                    onToggled: (v) => { if (panel.canvas) panel.canvas.protectTint = v; chosen = Qt.binding(function () { return panel.canvas ? panel.canvas.protectTint : false }) }
                }
                // the tint's strength ("Tint with its opacity")
                AeSlider { controlled: true;
                    width: Ae.panelContent
                    objectName: "panel_tint"
                    label: "Tint"
                    unit: "%"
                    from: 10; to: 80
                    value: panel.canvas ? Math.round(panel.canvas.tintOpacity * 100) : 25
                    lookValue: 25
                    disabled: !(panel.canvas && panel.canvas.protectTint)
                    disabledReason: "Turn on Show the areas on the picture to set the tint."
                    tip: "How strongly the tint covers the protected areas. Each area also keeps a 1 px edge."
                    onMoved: (val) => { if (panel.canvas) panel.canvas.tintOpacity = Math.round(val) / 100 }
                }
                // the engine's fixed edge, said as a fact (Feathering): the service
                // takes no per-image value (engine/controls.py PROTECT_SAM feather 4.0), so there is no slider to move
                AeWell {
                    objectName: "panel_feathering"
                    fact: true
                    width: parent.width
                    label: "Feathering"
                    value: "4"
                    unit: "px"
                    tip: "Each area's edge is softened by 4 px. The engine sets it."
                }
                AeLines {
                    width: parent.width
                    running: true
                    words: "Areas come from the engine's detection."
                    role: "meta"
                    color: Ae.ink("text3", Ae.panel)
                }
            }
        }
    }
    // the old view during a swap: a copy of the body as last drawn, frozen when the view changes. At rest it is live at
    // 0.1 % opacity, which no 8-bit pixel shows: a copy at 0 % is not drawn, so it would hold a stale frame
    ShaderEffectSource {
        id: ghost
        readonly property real rest: 0.001
        property real frozenY: 0
        x: body.x
        y: body.y
        width: body.width
        height: Math.max(0, body.height)
        sourceItem: body.contentItem
        sourceRect: Qt.rect(0, live ? body.contentY : frozenY, body.width, Math.max(1, body.height))
        hideSource: false
        live: true
        opacity: rest
        Accessible.ignored: true
    }
    ParallelAnimation {
        id: swapAnim
        // exits are faster than entrances: the old view is gone in two thirds of the swap
        NumberAnimation { target: ghost; property: "opacity"; from: 1; to: ghost.rest; duration: Math.round(Ae.durSwap * 2 / 3); easing.type: Easing.BezierSpline; easing.bezierCurve: Ae.ease }
        NumberAnimation { target: content; property: "opacity"; from: 0; to: 1; duration: Ae.durSwap; easing.type: Easing.BezierSpline; easing.bezierCurve: Ae.ease }
        NumberAnimation { target: panel; property: "swapShift"; from: panel.swapDir * Ae.swapTravel; to: 0; duration: Ae.durSwap; easing.type: Easing.BezierSpline; easing.bezierCurve: Ae.ease }
        onStopped: { ghost.opacity = ghost.rest; content.opacity = 1; panel.swapShift = 0; ghost.live = true }
    }
    AeScrollBar {
        // the track (drawn 2 px left of the bar's box) sits at 290 to 293, 2 px clear of a row's body, which ends at
        // 288: a controlEdge thumb never touches a raised row (the design's never-draw pair; G3 found it at 800 px high)
        x: parent.width - Ae.sp4
        y: body.y
        width: Ae.scrollTrack
        height: body.height
        visible: body.contentHeight > body.height + 0.5
        size: body.visibleArea.heightRatio
        position: body.visibleArea.yPosition
        onMoved: (p) => body.contentY = p * body.contentHeight
    }
    Rectangle { x: 1; y: body.y; width: parent.width - 1; height: 1; color: Ae.line; visible: body.contentY > 0.5 }
    Rectangle { x: 1; y: body.y + body.height - 1; width: parent.width - 1; height: 1; color: Ae.line; visible: body.contentY + body.height < body.contentHeight - 0.5 }

    // ------------------------------------------------------------------ the foot: cost band over the commit band
    AeCostBand {
        id: cost
        objectName: "costBand"
        x: 1
        width: parent.width - 1
        y: parent.height - 2 * Ae.hBand
        readonly property var c: panel.app ? panel.app.costState() : ({ line1: "", line2: "" })
        line1: c.line1 || ""
        line2: c.line2 || ""
        batchState: c.batchState || ""
        // the scale the window's tight-memory test names (Main.tightMemory), never one of the panel's own
        tightScale: c.tightScale || ""
        tightLine: c.tightLine || ""
        // the deck's words ("Little graphics memory is free. 4× may fail." with Use less memory): the button turns on Use less
        // memory (one name everywhere) for the next images and says so; the title fits beside it
        tightAction: "Use less memory"
        tightTitle: "Low graphics memory"
        tip: c.tip || ""
        // the foot's tooltips open left of the panel, level with their band, so neither covers the other band's words
        // (the commit's reason covered the cost band's time)
        tipLeft: true
        line1Short: c.line1Short || ""
        line2Short: c.line2Short || ""
        waiting: c.waiting || 0
        busy: !!c.busy
        error: !!c.error
        stopped: !!c.stopped
        disabled: !!c.disabled
        onPauseRequested: { if (panel.s.paused) panel.s.resume(); else panel.s.pause() }
        onMenuRequested: panel.app.openBatchMenu(cost)
        onLessMemoryRequested: panel.app.useLessMemory()
    }
    AeCommitBand {
        id: commit
        objectName: "commitBand"
        x: 1
        width: parent.width - 1
        y: parent.height - Ae.hBand
        readonly property int n: panel.s ? panel.s.readyChecked.length : 0
        text: panel.shownView === "protect" ? "Done" : (n === 0 ? "Upscale" : L.commitWords(n, L.shared(panel.s.readyChecked, "scale"), L.shared(panel.s.readyChecked, "mode"), panel.s.running))
        disabled: panel.shownView !== "protect" && n === 0
        disabledReason: panel.app ? panel.app.commitReason() : Ae.say.noneReady
        tip: panel.app ? panel.app.commitTip() : ""
        tipLeft: true
        onActivated: { if (panel.shownView === "protect") panel.closeProtect(); else panel.app.openUpscale(commit) }
    }

    Connections {
        target: panel.Window.window
        function onActiveFocusItemChanged() { panel.keepFocusInView() }
    }
    function keepFocusInView() {
        var w = panel.Window.window, f = w ? w.activeFocusItem : null
        if (!f) return
        for (var a = f.parent; a; a = a.parent) if (a === body.contentItem) {
            var y = f.mapToItem(body.contentItem, 0, 0).y, y0 = body.contentY
            if (y < body.contentY) body.contentY = Math.max(0, y - Ae.sp8)
            else if (y + f.height > body.contentY + body.height)
                body.contentY = Math.max(0, Math.min(body.contentHeight - body.height, y + f.height - body.height + Ae.sp8))
            if (body.contentY !== y0) lastChange = { kind: "focus", view: shownView, revealed: [String(f.objectName || "")] }
            return
        }
    }
    // ------------------------------------------------------------------ helpers
    // what the settings view shows against what the images it edits hold, for the Mixed gate:
    // each slider as drawn (its value, Mixed) and each image's effective values (its Look's, unless Custom)
    function valuesReport() {
        var sliders = []
        function walk(it) {
            if (!it || !it.visible) return
            var n = String(it.objectName || "")
            if (n.indexOf("panel_slider_") === 0) sliders.push({ key: n.replace("panel_slider_", ""), value: it.value, mixed: !!it.mixed, disabled: !!it.disabled })
            var kids = it.children || []
            for (var i = 0; i < kids.length; ++i) walk(kids[i])
        }
        walk(body.contentItem)
        return { view: shownView, sliders: sliders,
                 look: L.sharedLook(scope), scale: L.shared(scope, "scale"),
                 effective: scope.map(function (im) { var s = im.settings; return { id: im.id, look: L.lookShown(s), scale: s.scale,
                     creativity: L.effectiveValue(s, "creativity"), resemblance: L.effectiveValue(s, "resemblance"), restoration: L.effectiveValue(s, "restoration") } }) }
    }
    // what the scale line says when no move waits to be undone: a fact, never a blank where
    // the service has given one. In order: the mode's own limit ("4× and above are Redux only.") with the scales the
    // planner refuses, or the scales the planner refuses, or what every checked image can take, each from the service's
    // figures (the design wrote "8×"); before them, the service's lighter setting for memory when it applies at the chosen scale
    // (a supersample lightened to fit memory always comes with a note that says so). `whole` is all of it;
    // `short` is the lighter setting alone, for when the whole does not fit the slot's two lines.
    function scaleFacts() {
        if (!s || !s.hasImages) return { whole: "", short: "" }
        if (scope.length === 0) return { whole: "Check images to set their scale.", short: "" }
        var refusal = rules ? L.scaleLimitLine(scope, limitsMode, rules) : ""
        var fact
        if (limitsMode !== "standard" && rules) fact = (L.reduxOnlyLine(limitsMode, rules, scalesSaid) + (refusal !== "" ? " " + refusal : "")).trim()
        else fact = refusal !== "" ? refusal : L.canGoUpTo(scope.length, L.reduxTop(s.rulesRedux, scalesSaid))
        var lighter = L.lighterLine(scope)
        if (lighter === "") return { whole: fact, short: "" }
        return { whole: (lighter + " " + fact).trim(), short: fact !== "" ? lighter : "" }
    }
    function scaleFact() { return scaleSlot.text }
    // the list's names, so a cut file name in the record keeps the words that tell it from the others
    function nameNeighbours() {
        var own = recordImage ? recordImage.id : ""
        return s ? s.images.filter(function (im) { return im.id !== own }).map(function (im) { return im.name }) : []
    }
    function outputOne() {
        var list = scope.length ? scope : (s && s.viewed ? [s.viewed] : [])
        if (list.length === 0) return null
        var w = list[0].w * list[0].settings.scale, h = list[0].h * list[0].settings.scale
        for (var i = 1; i < list.length; ++i) if (list[i].w * list[i].settings.scale !== w || list[i].h * list[i].settings.scale !== h) return null
        return [w, h]
    }
    // the largest result that will be made: a plan the planner refuses at its scale ("Too large for 4×") makes none, so
    // it is left out (v3 said "Largest 16,384 × 11,264 px, 185 MP" for a refused plan)
    function outputLargest() {
        var best = null
        for (var i = 0; i < scope.length; ++i) {
            var plan = scope[i].scales ? scope[i].scales[String(scope[i].settings.scale)] : null
            if (plan && plan.ok === false) continue
            var w = scope[i].w * scope[i].settings.scale, h = scope[i].h * scope[i].settings.scale
            if (!best || w * h > best[0] * best[1]) best = [w, h]
        }
        return best
    }
    // how many images the panel edits are set above the largest scale a mode makes, and the line that says what choosing
    // it would do: "Sets 2× for these images." / "Sets 2× for 3 of 12."
    function overScale(mode) {
        if (mode === "standard" || !s) return 0
        var r = s.rulesOf(mode), n = 0
        if (!(r.maxScale > 0)) return 0                  // the service has not said the mode's largest scale
        for (var i = 0; i < scope.length; ++i) if (scope[i].settings.scale > r.maxScale) ++n
        return n
    }
    function scaleMoveWords(mode, n) {
        if (n <= 0) return ""
        var w = L.scaleWord(s.rulesOf(mode).maxScale)
        if (n === scope.length) return "Sets " + w + (n === 1 ? " for this image." : " for these images.")
        return "Sets " + w + " for " + L.grouped(n) + " of " + L.grouped(scope.length) + "."
    }
    function overLimit(mode) {
        if (mode === "standard" || !s) return 0
        var n = 0
        var rules = s.rulesOf(mode)
        for (var i = 0; i < scope.length; ++i) if (L.refusesSize(scope[i], mode, rules)) ++n
        return n
    }
    function protectLabel(k) {
        var c = s && s.controls ? s.controls.protect : null
        if (c) for (var i = 0; i < c.length; ++i) if (c[i].key === k) return c[i].label
        return L.PROTECT_LABELS[k]
    }
    function protectHint(k) {
        var c = s && s.controls ? s.controls.protect : null
        if (c) for (var i = 0; i < c.length; ++i) if (c[i].key === k) return c[i].hint
        return ""
    }
    // U4: the sentence is built from the engine's own labels (planting is never protected)
    function protectSentence(areas) {
        if (areas === null) return "The checked images protect different areas."
        if (!areas || areas.length === 0) return "No area is protected."
        var labels = areas.map(function (k) { return panel.protectLabel(k) })
        return Ae.joinLabels(labels) + (labels.length === 1 ? " keeps its shape." : " keep their shape.")
    }
    function toggleArea(k, on) {
        var cur = L.shared(scope, "protect")
        var list = (cur || L.PROTECT_DEFAULT).slice().filter(function (x) { return x !== k })
        if (on) list.push(k)
        s.setProtectAreas(L.PROTECT_ORDER.filter(function (x) { return list.indexOf(x) >= 0 }))
    }
    function openProtect() { protectOpen = true; if (canvas) canvas.protectTint = true }
    function closeProtect() { protectOpen = false; if (canvas) canvas.protectTint = false }
    readonly property var recordImage: s ? s.viewed : null
    readonly property bool roomyRecord: body.height >= 600       // px of panel body: the whole areas list fits with the actions
    // the version the record describes: the latest, or in Compare the active pane's; Before has the source's facts
    readonly property bool inCompare: !!canvas && canvas.viewMode === "compare" && !!canvas.versionsShown && canvas.versionsShown.length > 0
    readonly property bool recordBefore: inCompare && canvas.activePane === 0
    readonly property var recordVersion: {
        if (!recordImage) return null
        if (inCompare) return canvas.activePane > 0 ? (canvas.versionsShown[canvas.activePane - 1] || null) : null
        var vs = recordImage.versions || []
        return vs.length ? vs[vs.length - 1] : null
    }
    readonly property bool recordPaused: !inCompare && !!(recordImage && L.isPausedRun(recordImage.run))
    readonly property bool recordRunning: !inCompare && (!!(recordImage && recordImage.run && ["preparing", "running", "finishing", "queued"].indexOf(recordImage.run.state) >= 0) || recordPaused)
    readonly property var recordEff: {
        if (!recordImage || recordBefore) return null
        if (!inCompare && recordImage.run && recordImage.run.effective) return recordImage.run.effective
        return recordVersion ? recordVersion.effective : null
    }
    // the run the record describes, { jobId, itemId }: Session.upscaleAgain keeps the mode the person chose when it is
    // the image's last run
    readonly property var recordRunKey: {
        if (!recordImage || recordBefore) return null
        if (!inCompare && recordImage.run && recordImage.run.effective) return { jobId: recordImage.run.jobId, itemId: recordImage.run.itemId }
        return recordVersion ? { jobId: recordVersion.jobId, itemId: recordVersion.itemId } : null
    }
    readonly property string recordMode: recordEff ? (recordEff.mode || "standard") : "standard"
    // the version in words, as its chip and its row say it: "Redux 2×, Strong"
    function recordVersionWords() {
        var e = recordEff
        if (!e) return ""
        // the record's own scale; a record without one names none (never a default figure)
        var sc = Number(e.scale) > 0 ? Number(e.scale) : 0
        return Ae.modeLabel(e.mode || "standard") + (sc > 0 ? " " + L.scaleWord(sc) : "") + ", " + (e.preset || "Default")
    }
    // tolerantly: absent, the record says nothing of it)
    readonly property var recordPlan: {
        if (!recordImage || recordBefore) return null
        if (!inCompare && recordImage.run && recordImage.run.effective && recordImage.run.plan) return recordImage.run.plan
        return recordVersion && recordVersion.plan ? recordVersion.plan : null
    }
    readonly property var recordEngine: {
        if (!recordImage || recordBefore) return null
        if (!inCompare && recordImage.run && recordImage.run.effective && recordImage.run.engine) return recordImage.run.engine
        return recordVersion && recordVersion.engine ? recordVersion.engine : null
    }
    // whether the run or the version matched earlier results, as the service froze its run (null: not said)
    readonly property var recordMatched: {
        if (!recordImage || recordBefore) return null
        if (!inCompare && recordImage.run && recordImage.run.effective) return recordImage.run.matchEarlier === undefined ? null : recordImage.run.matchEarlier
        return recordVersion && recordVersion.matchEarlier !== undefined ? recordVersion.matchEarlier : null
    }
    function recordRows() {
        var e = recordEff, im = recordImage
        if (!im) return []
        if (recordBefore) {
            var icc = String(im.icc || "").toLowerCase()
            return [{ label: "File", value: im.name, file: true, neighbours: panel.nameNeighbours() },
                    { label: "Size", value: Ae.sizeLine(im.w, im.h) },
                    // the source's own facts (/api/inputs bit_depth, icc): a depth the service has not read is not said
                    { label: "Format", value: (im.format || "Image") + (im.bitDepth > 0 ? ", " + im.bitDepth + "-bit" : "") },
                    { label: "Colour", value: icc === "srgb" || icc === "" ? L.colourName("srgb") : (icc === "adobe" || icc.indexOf("adobe") >= 0 ? L.colourName("adobe") : (icc.indexOf("p3") >= 0 ? L.colourName("p3") : im.icc)) }]
        }
        if (!e) return []
        var sc = Number(e.scale) > 0 ? Number(e.scale) : 0
        var rows = [{ label: "Scale", value: sc > 0 ? L.scaleWord(sc) : "Not recorded" },
                    { label: "Output", value: sc > 0 ? Ae.sizeLine(im.w * sc, im.h * sc) : "Not recorded" },
                    { label: "Look", value: e.preset || "Default" },
                    { label: "Creativity", value: String(e.creativity) },
                    { label: "Resemblance", value: String(e.resemblance) },
                    { label: "Restoration", value: String(e.restoration) },
                    // one area on each line, in the engine's own words, no commas (v2 wrapped one comma list with
                    // capitals inside it); the record never drops an area. Where the panel is
                    // short (under 600 px of body: 1280 x 800 and smaller) the count stands in, with every name in its
                    // tooltip and accessible name, so the record and its actions are whole at rest
                    (e.protect || []).length ? (panel.roomyRecord ? { label: "Protected areas", list: e.protect.map(function (k) { return panel.protectLabel(k) }) }
                                                                  : { label: "Protected areas", value: L.plural(e.protect.length, "area", "areas"),
                                                                      tip: Ae.joinLabels(e.protect.map(function (k) { return panel.protectLabel(k) })) + "." })
                                             : { label: "Protected areas", value: "None" },
                    { label: "Variation", value: String(e.seed || "") }]
        // the optional rows, in this order; on a short panel they share one line (L.foldRecordRows)
        var extra = []
        if (e.prompt_extra) extra.push({ label: "Description", value: e.prompt_extra })
        // Halo Reduction (beta), as the service's record of the run says it (shown once the service echoes it in the
        // run's effective settings; the build script's, with its parameter)
        // v6b:integrate: by the plan it ran with; a clamp the memory could not hold reads "Not applied" with the
        // service's note (L.haloRecordRow)
        extra.push(L.haloRecordRow(e, panel.recordPlan, !inCompare && im.run && im.run.effective ? im.run.notes
                                                                  : (recordVersion ? recordVersion.notes : null)))
        // Match earlier results, as the run that made it was frozen, never the Preferences switch of today
        extra.push(L.matchedRecordRow(panel.recordMatched))
        // the service lightened the run's plan to fit this computer's memory (its plan's ram_limited; 1.3 A): said where
        // the run is described, after the run as before it
        extra.push(L.lighterRecordRow(panel.recordPlan))
        // which engine ran it, when it is not the arrangement's default (5.0.2's arrangement: the Large-image engine;
        // REPLACE: the Classic engine taking a plan instead), in 5.0.2's words (v6's task: "which engine ran each job")
        extra.push(L.engineRecordRow(panel.recordEngine, panel.health))
        rows = rows.concat(L.foldRecordRows(extra, panel.roomyRecord))
        // the rows every state has come first, then two rows of the state's own, so the action row under them keeps its
        // top between running, paused and done (G6; C6). The colour is the service's output fact (/health output.colour)
        var colour = L.savedColour(panel.health)
        if (colour !== "") rows.push({ label: "Colour", value: colour })
        var r = im.run
        // "Not yet" only for an image that has not started; one on a card with no start time recorded says so (v4
        // said "Not yet" beside "GPU 1, adding detail 40 %")
        var started = r && r.started ? L.clockOnly(new Date(r.started), s.clock24) : (r && r.state !== "queued" ? "Not known" : "Not yet")
        if (recordPaused && r) {
            // the service's parts in the window's word for them ("pass" names the engine's passes)
            var pm = L.pauseWords(r.message)
            rows.push({ label: "Paused", value: pm !== "" ? pm.charAt(0).toUpperCase() + pm.slice(1) : "Held by Pause" })
            rows.push({ label: "Started", value: started })
        } else if (recordRunning && r) {
            rows.push({ label: "Running", value: r.state === "queued" ? "Queued" : (L.gpuWord(r.cards) || "Starting") })
            rows.push({ label: "Started", value: started })
        } else {
            var v = recordVersion
            // a draft says it is in Drafts on the row that names its file (W6): one row either way,
            // so the action row keeps its top (G6)
            var inDrafts = !!(v && v.output && /[\\/]Drafts[\\/][^\\/]*$/.test(v.output))
            // "In Drafts", so the draft's name has the room for one cut from the word that tells it apart
            rows.push({ label: inDrafts ? "In Drafts" : "Saved as", value: v && v.output ? v.output.replace(/^.*[\\/]/, "") : "Not saved", file: !!(v && v.output),
                        neighbours: panel.nameNeighbours() })
            rows.push({ label: "Took", value: v && v.tookS > 0 ? L.tookWords(v.tookS).replace(/^Took /, "") : "Not recorded" })
        }
        return rows
    }
    // the record's actions, its next step first: a draft's is its Redux final, a final's another version
    function recordActions() {
        if (recordBefore || !recordEff) return []
        if (recordRunning) return [{ text: "Use these settings" }]
        if (recordMode !== "standard") return [{ text: "Upscale again in Redux" }, { text: "Use these settings" }, { text: "Upscale again…" }]
        return [{ text: "Upscale again…" }, { text: "Use these settings" }]
    }
    function recordAct(t) {
        if (t === "Use these settings") s.useSettingsOf(L.settingsOfEffective(recordEff))
        // from the version the record shows
        else if (t === "Upscale again…") s.upscaleAgain(recordImage.id, false, recordEff, recordRunKey)
        else if (t === "Upscale again in Redux") s.upscaleAgain(recordImage.id, true, recordEff, recordRunKey)
    }
}
