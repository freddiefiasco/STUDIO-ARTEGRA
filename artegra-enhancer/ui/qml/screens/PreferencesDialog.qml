import QtQuick
import QtQuick.Window
import "../ae"
import "logic.js" as L

// Preferences: one modal dialog with a page tree at the left:
// General, New images, Output, Upscaling, Graphics, Shortcuts, Maintenance, About. Each page is built from settings
// rows (a title, one helper that adds a fact, the control). "Reset this page" and Save stay disabled until something
// differs; Save is the only white, and only once something changed. Everything is stored with the state folder it
// belongs to: a demo or a capture never writes the production preferences.
// Faster ("Speed up upscaling") is not in this build's interface; Match earlier results stays, alone.
// every row's words sit on the page's one content line, a row's hover body bleeding 8 px past it
// a page that runs past the dialog shows its scroll track and a rule on the pinned edge; a
// control that can't act says why beside it; the Look is the panel's select;
// Maintenance is settings rows with disk use and Show folder; About matches the About dialog.
ScreenDialog {
    id: prefs
    // Page Up and Page Down scroll the page (ScreenDialog)
    function pageScroll(dir) { pageArea.scrollBy(dir * Math.max(Ae.hControl, pageArea.height - Ae.hControl)); return true }
    property var app: null
    property var session: null
    property string page: "General"
    property var saved: ({})
    property var draft: ({})
    readonly property var pages: ["General", "New images", "Output", "Upscaling", "Graphics", "Shortcuts", "Maintenance", "About"]
    readonly property var defaults: ({ notify: true, holdSleep: true, reduceMotion: "windows", nMode: "standard", nLook: "Default", nScale: 2,
                                       nFormat: "png8", drafts: true, matchEarlier: false, memoryProfile: "auto", split: true, singleKeys: true })
    readonly property var pageKeys: ({ "General": ["notify", "holdSleep", "reduceMotion"], "New images": ["nMode", "nLook", "nScale"],
                                       "Output": ["drafts", "nFormat"], "Upscaling": ["matchEarlier"], "Graphics": ["memoryProfile", "split"],
                                       "Shortcuts": ["singleKeys"], "Maintenance": [], "About": [] })
    readonly property bool changed: JSON.stringify(draft) !== JSON.stringify(saved)
    readonly property bool pageDiffers: {
        var keys = pageKeys[page] || []
        for (var i = 0; i < keys.length; ++i) if (JSON.stringify(draft[keys[i]]) !== JSON.stringify(defaults[keys[i]])) return true
        return false
    }
    // the dialog's measures (named, not scattered)
    readonly property int treeW: Ae.prefsTree
    readonly property int keysW: 220              // the Shortcuts page's keycap column (four keycaps)
    // 520 where the window has room; below the floor the page takes what is left between the title and the foot and
    // scrolls, its track shown (at 960 x 540 the last row and Cancel and Save lay below the frame)
    readonly property real pageH: Math.min(520, bodyRoom)
    readonly property real pageW: panelWidth - 2 * Ae.sp16 - treeW - 2 * Ae.sp16 - 1
    // New images' Mode, Look and Scale: one width, the five Looks' equal cells in one row (5 x (52 + 16) + 12)
    readonly property int newImagesW: 372
    readonly property real lineW: pageCol.width
    readonly property var disk: open && page === "Maintenance" && app ? app.diskUse() : null
    // a missing figure is left out of the words, never replaced by a constant). Bolt's scales and Looks come from
    // L.modeRules("fast", /health); the memory radio's figure from /health engine.memory.auto_balanced_max_gb, the
    // card size up to which Auto uses less memory (service/memory_policy.py choose_profile).
    readonly property var health: session ? session.health : null
    readonly property var fastRules: L.modeRules("fast", health)
    readonly property var reduxRules: L.modeRules("standard", health)
    readonly property var scaleCells: L.SCALES.filter(function (sc) { return !(reduxRules.maxScale > 0) || sc <= reduxRules.maxScale })
    // a scale Bolt can't make says from which scale Redux takes over, as the panel says it (Panel.qml scale line): the
    // first scale above Bolt's largest, "4× and above are Redux only." while Bolt makes 2× only
    // only once the engine has said Bolt's largest scale (/health engine.fast.max_factor): until then the figure is
    // unknown and no cell names one
    readonly property bool boltScaleKnown: !!(health && health.engine && health.engine.fast && Number(health.engine.fast.max_factor) > 0)
    function boltScaleReason(sc) {
        if (!boltScaleKnown || !(fastRules.maxScale > 0) || sc <= fastRules.maxScale) return ""
        var from = L.SCALES.filter(function (x) { return x > fastRules.maxScale })[0]
        return L.scaleWord(from) + " and above are Redux only."
    }
    function boltLookReason(look) { return fastRules.looks.length > 0 ? L.lookReason(look, "fast", fastRules) : "" }
    // v6 Turbo (turbo:qa-fix): New images may take Turbo once the engine reports it (its row shown, L.modeRules), with
    // Turbo's own limits on the Look and Scale cells, in Turbo's own words (L.lookReason, L.scaleReason: "Turbo works at
    // Default only.", "Turbo upscales 2× only.")
    readonly property var turboRules: L.modeRules("turbo", health)
    function turboLookReason(look) { return turboRules.looks.length > 0 ? L.lookReason(look, "turbo", turboRules) : "" }
    function turboScaleReason(sc) { return turboRules.maxScale > 0 && sc > turboRules.maxScale ? L.scaleReason(sc, "turbo", turboRules, []) : "" }
    readonly property var modeCells: [{ text: "Redux", value: "standard" },
                                      { text: "Bolt", value: "fast", reason: session && !session.rulesFast.available ? "Bolt is not ready on this computer." : "" }]
                                     .concat(turboRules.shown ? [{ text: "Turbo", value: "turbo", reason: !turboRules.available ? "Turbo is not ready on this computer." : "" }] : [])
    // the chosen cell: a stored mode this build does not offer (Turbo while it is off) reads as Redux, as an image added in it runs
    readonly property int modeIndex: Math.max(0, modeCells.map(function (c) { return c.value }).indexOf(draft.nMode || "standard"))
    function newLookReason(look) { return draft.nMode === "fast" ? boltLookReason(look) : draft.nMode === "turbo" && turboRules.shown ? turboLookReason(look) : "" }
    function newScaleReason(sc) { return draft.nMode === "fast" ? boltScaleReason(sc) : draft.nMode === "turbo" && turboRules.shown ? turboScaleReason(sc) : "" }
    readonly property real autoBalancedMaxGb: {
        var m = health && health.engine && health.engine.memory ? Number(health.engine.memory.auto_balanced_max_gb) : NaN
        return m > 0 ? m : 0
    }
    readonly property string lessMemoryDetail: (autoBalancedMaxGb > 0 ? "For cards up to " + autoBalancedMaxGb + " GB" : "For smaller cards")
                                               + " and very large images. Slower."
    // the computer's memory as the service reports it (/health limits); the design's Graphics page has no place that draws it,
    // so it is held here for the report and the tests
    readonly property var machine: {
        var lim = health && health.limits ? health.limits : null
        if (!lim || !(Number(lim.ram_gb) > 0)) return null
        return { ramGb: Number(lim.ram_gb), capGb: Number(lim.ram_cap_gb) || 0, classGb: Number(lim.ram_class_gb) || 0, measured: lim.measured === true }
    }
    title: "Preferences"
    dialogWidth: Ae.dialogPrefs
    bodyHeight: pageH
    readonly property bool nothingToSave: (page === "About" || page === "Maintenance") && !changed
    actions: nothingToSave ? [{ text: "Close", kind: "secondary", value: "cancel" }]
                           : [{ text: "Cancel", kind: "secondary", value: "cancel" },
                              { text: "Save", kind: changed ? "primary" : "secondary", value: "save", disabled: !changed, reason: "Nothing has changed." }]
    onOpenChanged: if (open) { saved = app ? app.prefsValues() : ({}); draft = JSON.parse(JSON.stringify(saved)) }
    onChose: (v) => { if (v === "save" && app) app.savePrefs(draft, saved) }
    onPageChanged: pageArea.contentY = 0
    function set(k, v) { var d = Object.assign({}, draft); d[k] = v; draft = d }
    function resetPage() { var d = Object.assign({}, draft); (pageKeys[page] || []).forEach(function (k) { d[k] = JSON.parse(JSON.stringify(defaults[k])) }); draft = d }
    function step(dir) { var i = pages.indexOf(page); page = pages[Math.max(0, Math.min(pages.length - 1, i + dir))] }

    // a settings row: what it is and what is true now at the left, its button at the right 
    component SettingRow: Item {
        id: sr
        property string title: ""
        property string sentence: ""
        property string reason: ""              // why the button can't act, said in place
        default property alias controls: slot.data
        width: prefs.lineW
        height: Math.max(Ae.hSettingRow, words.height + 2 * Ae.sp8)
        Column {
            id: words
            y: Ae.sp8
            width: sr.width - slot.width - Ae.sp16
            spacing: 2
            AeText { text: sr.title; color: Ae.ink("text1", Ae.float); width: parent.width; elide: Text.ElideNone }
            AeLines { running: true; visible: sr.sentence !== ""; role: "meta"; words: Ae.nb(sr.sentence); color: Ae.ink("text2", Ae.float); width: parent.width; elide: Text.ElideNone }
            AeLines { running: true; visible: sr.reason !== ""; role: "meta"; words: Ae.nb(sr.reason); color: Ae.ink("text2", Ae.float); width: parent.width; elide: Text.ElideNone }
        }
        Row { id: slot; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; spacing: Ae.sp8 }
    }

    Row {
        x: Ae.sp16
        height: prefs.pageH
        spacing: Ae.sp16
        // ---------------------------------------------- the page tree
        Column {
            width: prefs.treeW
            spacing: Ae.sp4
            Repeater {
                model: prefs.pages
                PageRow {
                    objectName: "pageRow"
                    required property string modelData
                    required property int index
                    text: modelData
                    chosen: prefs.page === modelData
                    activeFocusOnTab: chosen || activeFocus
                    onActivated: prefs.page = modelData
                    Keys.onUpPressed: { prefs.step(-1); Qt.callLater(function () { parent.children[prefs.pages.indexOf(prefs.page)].forceActiveFocus() }) }
                    Keys.onDownPressed: { prefs.step(1); Qt.callLater(function () { parent.children[prefs.pages.indexOf(prefs.page)].forceActiveFocus() }) }
                }
            }
        }
        Rectangle { width: 1; height: parent.height; color: Ae.floatEdge }
        Connections {
            target: prefs.Window.window
            function onActiveFocusItemChanged() {
                var f = prefs.Window.window ? prefs.Window.window.activeFocusItem : null
                for (var p = f; p; p = p.parent) if (p === pageArea.contentItem) { pageArea.show(f); return }
            }
        }
        // ---------------------------------------------- the page
        Item {
            width: prefs.pageW
            height: parent.height
            Flickable {
                id: pageArea
                objectName: "prefsPage"
                anchors.fill: parent
                contentHeight: pageCol.height + Ae.sp24
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                onContentYChanged: Ae.layoutTick++
                // Page Up and Page Down, and Home and End when no control takes them, scroll the page; a control the focus
                // moves to is brought into view (the Shortcuts page could be read past its first rows only with
                // a wheel)
                function scrollBy(dy) { contentY = Math.max(0, Math.min(Math.max(0, contentHeight - height), contentY + dy)) }
                function show(item) {
                    var y = item.mapToItem(pageCol, 0, 0).y + pageCol.y
                    if (y < contentY) contentY = Math.max(0, y - Ae.sp8)
                    else if (y + item.height > contentY + height) scrollBy(y + item.height + Ae.sp8 - contentY - height)
                }
                Column {
                    id: pageCol
                    x: Ae.sp8
                    width: pageArea.width - 2 * Ae.sp8 - Ae.scrollTrack - Ae.sp4
                    spacing: Ae.sp12
                    Item {
                        width: parent.width
                        height: Ae.hControl
                        AeText { role: "title"; text: prefs.page; anchors.verticalCenter: parent.verticalCenter; color: Ae.ink("text1", Ae.float) }
                        AeButton {
                            visible: (prefs.pageKeys[prefs.page] || []).length > 0
                            anchors.right: parent.right
                            anchors.rightMargin: -Ae.sp12      // a quiet button's word on the content edge
                            kind: "quiet"
                            onFloat: true
                            text: "Reset this page"
                            disabled: !prefs.pageDiffers
                            disabledReason: "This page has its usual settings."
                            onActivated: prefs.resetPage()
                        }
                    }
                    // ------------------------------ General
                    Column {
                        visible: prefs.page === "General"
                        width: parent.width
                        spacing: Ae.sp8
                        AeSwitchRow { controlled: true; x: -Ae.sp8; width: parent.width + Ae.sp16; onFloat: true; text: "Tell me when a batch finishes"; chosen: !!prefs.draft.notify
                                      sentence: "One Windows notification when the app is in the background."
                                      onToggled: (v) => prefs.set("notify", v) }
                        AeSwitchRow { controlled: true; x: -Ae.sp8; width: parent.width + Ae.sp16; onFloat: true; text: "Keep the computer awake while upscaling"; chosen: !!prefs.draft.holdSleep
                                      sentence: "Windows does not sleep while a batch runs. The screen can still turn off."
                                      onToggled: (v) => prefs.set("holdSleep", v) }
                        Item { width: 1; height: Ae.sp8 }
                        AeText { text: "Motion"; color: Ae.ink("text2", Ae.float) }
                        AeRadioRow { controlled: true; x: -Ae.sp8; width: parent.width + Ae.sp16; onFloat: true; text: "Follow Windows"; detail: "Uses the Animation effects setting in Windows."; chosen: prefs.draft.reduceMotion === "windows"; onPicked: prefs.set("reduceMotion", "windows") }
                        AeRadioRow { controlled: true; x: -Ae.sp8; width: parent.width + Ae.sp16; onFloat: true; text: "Reduce motion"; detail: "Fades only. Nothing slides or rises."; chosen: prefs.draft.reduceMotion === "on"; onPicked: prefs.set("reduceMotion", "on") }
                        AeRadioRow { controlled: true; x: -Ae.sp8; width: parent.width + Ae.sp16; onFloat: true; text: "Full motion"; detail: "Short slides when panels and dialogs change."; chosen: prefs.draft.reduceMotion === "off"; onPicked: prefs.set("reduceMotion", "off") }
                    }
                    // ------------------------------ New images
                    Column {
                        visible: prefs.page === "New images"
                        width: parent.width
                        spacing: Ae.sp12
                        AeLines { running: true; width: parent.width; words: "Images you add take these settings. Images already in the list keep theirs."; color: Ae.ink("text2", Ae.float) }
                        // Mode, Look and Scale at one width, wide enough for the five Looks in one row of equal cells
                        // where the page has room (version 6 wrapped the Look three over two with 340 px unused)
                        AeSegmented { objectName: "prefs_newMode"; controlled: true; width: Math.min(parent.width, prefs.newImagesW); onFloat: true; label: "Mode"; labelRow: true
                                      cells: prefs.modeCells
                                      current: prefs.modeIndex; onPicked: (i, v) => prefs.set("nMode", v) }
                        // the panel's Look control at the panel's width, so it takes the same select form
                        AeSegmented { id: prefsLook; controlled: true; width: Math.min(parent.width, prefs.newImagesW); onFloat: true; label: "Look"; labelRow: true; wrapRows: true; equalCells: true
                                      cells: L.LOOK_ORDER.map(function (l) { return { text: l, value: l, reason: prefs.newLookReason(l), hint: L.LOOK_LINES[l] || "" } })
                                      current: L.LOOK_ORDER.indexOf(prefs.draft.nLook || "Default"); onPicked: (i, v) => prefs.set("nLook", v)
                                      onOpenRequested: prefs.app.openPrefsLookMenu(prefsLook, prefs) }
                        AeSegmented { controlled: true; width: Math.min(parent.width, prefs.newImagesW); onFloat: true; label: "Scale"; labelRow: true
                                      cells: prefs.scaleCells.map(function (sc) { return { text: L.scaleWord(sc), value: sc, reason: prefs.newScaleReason(sc) } })
                                      current: prefs.scaleCells.indexOf(prefs.draft.nScale || 2); onPicked: (i, v) => prefs.set("nScale", v) }
                    }
                    // ------------------------------ Output
                    Column {
                        visible: prefs.page === "Output"
                        width: parent.width
                        spacing: Ae.sp12
                        Row {
                            spacing: Ae.sp8
                            AeField { width: prefs.lineW - browse.width - Ae.sp8; onFloat: true; label: "Save to"; path: true; readOnly: true; text: prefs.app ? prefs.app.outputFolder : "" }
                            AeButton { id: browse; kind: "secondary"; onFloat: true; text: "Browse…"; onActivated: prefs.app.chooseOutputFolder() }
                        }
                        // where results go, said from the window's one rule (Main.besideDefault; v5 said "Every result goes
                        // to this folder" while images from several folders were saved beside each)
                        readonly property bool beside: !!prefs.app && prefs.app.besideDefault
                        AeLines { objectName: "prefs_saveToLine"; running: true; width: parent.width; role: "meta"; color: Ae.ink("text2", Ae.float)
                                 words: parent.beside ? "Results go here when the images come from one folder. When they come from several, each result goes to a folder named Enhanced beside its image. The Upscale dialog shows where before you start. A result never replaces a file."
                                                      : "Every result goes to this folder. A result never replaces a file. A taken name gets the next free number." }
                        // Turbo is named only when the engine reports it (L1)
                        AeSwitchRow { controlled: true; x: -Ae.sp8; width: parent.width + Ae.sp16; onFloat: true; chosen: !!prefs.draft.drafts
                                      text: "Save " + (prefs.session && prefs.session.rulesTurbo.shown ? "Bolt and Turbo" : "Bolt") + " results in a Drafts subfolder"
                                      sentence: parent.beside ? "Drafts go to a Drafts folder inside the folder their finals go to, so finals and drafts never mix."
                                                              : "Drafts go to the Drafts folder inside the folder above, so finals and drafts never mix."
                                      sentenceOff: "Drafts go to the same folder as finals."
                                      onToggled: (v) => prefs.set("drafts", v) }
                        AeSegmented { controlled: true; width: parent.width; onFloat: true; label: "Format"; labelRow: true
                                      cells: ["png8", "png16", "tiff16", "jpeg"].map(function (f) { return { text: ({ png8: "PNG 8-bit", png16: "PNG 16-bit", tiff16: "TIFF 16-bit", jpeg: "JPEG" })[f], value: f } })
                                      current: ["png8", "png16", "tiff16", "jpeg"].indexOf(prefs.draft.nFormat || "png8"); onPicked: (i, v) => prefs.set("nFormat", v)
                                      onOpenRequested: prefs.app.openPrefsFormatMenu(this, prefs) }
                        AeWell { fact: true; width: parent.width; onFloat: true; label: "Settings file"; value: "Beside each result" }
                        // running text, no widow, the glossary's words
                        AeLines { width: parent.width; role: "meta"; running: true; color: Ae.ink("text2", Ae.float)
                                  words: "Written beside each result. Copies made with Save copies have none." }
                        Row {
                            spacing: Ae.sp8
                            AeField { width: prefs.lineW - browse2.width - Ae.sp8; onFloat: true; label: "Presets folder"; path: true; readOnly: true; text: prefs.app ? prefs.app.presetsFolder : "" }
                            AeButton { id: browse2; kind: "secondary"; onFloat: true; text: "Browse…"; onActivated: prefs.app.choosePresetsFolder() }
                        }
                        AeLines { running: true; width: parent.width; role: "meta"; color: Ae.ink("text2", Ae.float)
                                 words: "Your presets are files in this folder. Put it on the studio's network drive to share them. Studio presets come with the app and can only be copied." }
                        // the presets as they stand (Edit > Presets > Manage presets… opens this page)
                        Column {
                            width: parent.width
                            spacing: Ae.sp4
                            readonly property var all: typeof workspaceBridge !== "undefined" && workspaceBridge ? workspaceBridge.presets : []
                            AeText { text: "Studio presets"; color: Ae.ink("text2", Ae.float) }
                            AeLines { running: true; width: parent.width; color: Ae.ink("text1", Ae.float)
                                     words: parent.all.filter(function (p) { return p.studio }).map(function (p) { return p.name }).join(", ") }
                            Item { width: 1; height: Ae.sp4 }
                            AeText { text: "Your presets"; color: Ae.ink("text2", Ae.float) }
                            AeLines { running: true; width: parent.width; color: Ae.ink("text1", Ae.float)
                                     readonly property var mine: parent.all.filter(function (p) { return !p.studio })
                                     words: mine.length ? mine.map(function (p) { return p.name }).join(", ") : "None yet. Edit > Presets > Save as preset… keeps the viewed image's settings as one." }
                        }
                    }
                    // ------------------------------ Upscaling
                    Column {
                        visible: prefs.page === "Upscaling"
                        width: parent.width
                        spacing: Ae.sp12
                        AeSwitchRow { controlled: true; x: -Ae.sp8; width: parent.width + Ae.sp16; onFloat: true; text: "Match earlier results"; chosen: !!prefs.draft.matchEarlier
                                      sentence: "Results match the ones made before version 5 to the pixel. Upscaling takes longer."
                                      sentenceOff: "Turn it on to match results made before version 5 to the pixel. Upscaling then takes longer."
                                      onToggled: (v) => prefs.set("matchEarlier", v) }
                    }
                    // ------------------------------ Graphics
                    Column {
                        visible: prefs.page === "Graphics"
                        width: parent.width
                        spacing: Ae.sp8
                        AeText { text: "Graphics cards"; color: Ae.ink("text2", Ae.float) }
                        // the cards in use, as facts (they are not chosen here), with the rule in place
                        Repeater {
                            model: prefs.app ? prefs.app.cards() : []
                            Row {
                                required property var modelData
                                spacing: Ae.sp8
                                AeIcon { iconName: "check"; color: Ae.ink("text1", Ae.float); anchors.verticalCenter: parent.verticalCenter }
                                AeText { text: "GPU " + (modelData.index + 1); color: Ae.ink("text1", Ae.float); tabular: true }
                                AeText { text: modelData.name + ", " + Math.round(modelData.mem_total_gb) + " GB"; color: Ae.ink("text2", Ae.float); tabular: true }
                            }
                        }
                        AeLines { running: true; width: parent.width; role: "meta"; color: Ae.ink("text2", Ae.float)
                                 words: "The engine uses every card it finds when the app starts. Restart the app after adding or removing a card." }
                        Item { width: 1; height: Ae.sp12 }
                        AeText { text: "Graphics memory"; color: Ae.ink("text2", Ae.float) }
                        AeRadioRow { controlled: true; x: -Ae.sp8; width: parent.width + Ae.sp16; onFloat: true; text: "Auto"; chosen: prefs.draft.memoryProfile === "auto"; onPicked: prefs.set("memoryProfile", "auto")
                                     detail: prefs.app ? prefs.app.autoMemoryWords() : "Chooses for each card." }
                        AeRadioRow { controlled: true; x: -Ae.sp8; width: parent.width + Ae.sp16; onFloat: true; text: "Original settings"; detail: "Fastest. Uses the most graphics memory."; chosen: prefs.draft.memoryProfile === "reference"; onPicked: prefs.set("memoryProfile", "reference") }
                        AeRadioRow { controlled: true; x: -Ae.sp8; width: parent.width + Ae.sp16; onFloat: true; text: "Use less memory"; detail: prefs.lessMemoryDetail; chosen: prefs.draft.memoryProfile === "balanced"; onPicked: prefs.set("memoryProfile", "balanced") }
                        Item { width: 1; height: Ae.sp12 }
                        // one card (the consumer machines, plan 3.4): the switch can't act, so it shows off and its sentence
                        // is the reason (AeSwitchRow: a disabled row says why in its sentence when that is the state); the
                        // setting itself is kept for the day a second card is added
                        AeSwitchRow { controlled: true; x: -Ae.sp8; width: parent.width + Ae.sp16; onFloat: true; text: "Use both GPUs for one image"
                                      readonly property bool oneCard: prefs.app ? prefs.app.cards().length < 2 : true
                                      chosen: !!prefs.draft.split && !oneCard
                                      disabled: oneCard
                                      reasonInSentence: oneCard
                                      disabledReason: "This computer has one graphics card."
                                      sentence: oneCard ? disabledReason : (prefs.app ? prefs.app.splitWords() : "")
                                      sentenceOff: oneCard ? disabledReason : "Each card upscales its own image."
                                      onToggled: (v) => prefs.set("split", v) }
                        // the service's rule for each: a memory change waits until no image runs
                        AeLines { running: true; width: parent.width; role: "meta"; color: Ae.ink("text2", Ae.float)
                                 words: "Graphics memory changes when no image is upscaling. Other changes apply to the next image a card starts." }
                    }
                    // ------------------------------ Shortcuts (generated from the live bindings)
                    Column {
                        visible: prefs.page === "Shortcuts"
                        width: parent.width
                        spacing: 0
                        AeSwitchRow { controlled: true; x: -Ae.sp8; width: parent.width + Ae.sp16; onFloat: true; text: "Single-key shortcuts in the picture"; chosen: prefs.draft.singleKeys !== false
                                      sentence: "+, −, 0, 1, B, S and Y act only while the picture has keyboard focus."
                                      sentenceOff: "Only shortcuts with Ctrl or a function key act."
                                      onToggled: (v) => prefs.set("singleKeys", v) }
                        Item { width: 1; height: Ae.sp12 }
                        Repeater {
                            model: prefs.app ? prefs.app.shortcutList() : []
                            Item {
                                required property var modelData
                                width: prefs.lineW
                                height: Ae.hControl
                                Rectangle { y: parent.height - 1; width: parent.width; height: 1; color: Ae.floatEdge }
                                AeText { anchors.verticalCenter: parent.verticalCenter; text: modelData.what; color: Ae.ink("text1", Ae.float); width: parent.width - prefs.keysW }
                                Row {
                                    anchors.right: parent.right
                                    anchors.verticalCenter: parent.verticalCenter
                                    spacing: Ae.sp4
                                    Repeater { model: modelData.keys; AeKeycap { required property string modelData; key: modelData; onFloat: true } }
                                }
                            }
                        }
                    }
                    // ------------------------------ Maintenance: settings rows, each with its reason in place
                    Column {
                        visible: prefs.page === "Maintenance"
                        width: parent.width
                        spacing: Ae.sp4
                        SettingRow {
                            title: "Updates"
                            sentence: (prefs.app ? prefs.app.updateLine() : "") + " The app asks GitHub only when you choose Check for updates."
                            AeButton { kind: "secondary"; onFloat: true; text: "Check for updates"; busy: prefs.app && prefs.app.updateState === "checking"; busyText: "Checking for updates…"
                                       onActivated: prefs.app.checkForUpdates() }
                        }
                        SettingRow {
                            title: "Repair installation"
                            sentence: "Checks every file the app needs and restores what is missing. Your images, results and settings stay."
                            reason: prefs.app && !prefs.app.repairAvailable() ? prefs.app.repairReason() : ""
                            AeButton { kind: "secondary"; onFloat: true; text: "Repair installation…"; disabled: !prefs.app || !prefs.app.repairAvailable(); disabledReason: prefs.app ? prefs.app.repairReason() : ""
                                       onActivated: prefs.app.askRepair() }
                        }
                        SettingRow {
                            title: "Disk use"
                            // the state folder holds the app's copies of your images and viewer copies of results too
                            // (PRIVACY.md), so its figure counts them
                            sentence: prefs.disk ? "Models " + prefs.app.gbWords(prefs.disk.models_bytes) + ". Logs, records and the app's copies of your images " + prefs.app.gbWords(prefs.disk.state_bytes) + "."
                                                 : "Not known."
                            AeButton { kind: "secondary"; onFloat: true; text: "Show folder"; disabled: !prefs.disk || !prefs.disk.models_folder; disabledReason: "The models' folder is not known."
                                       onActivated: prefs.app.showFolder(prefs.disk.models_folder) }
                        }
                        SettingRow {
                            title: "Support"
                            sentence: "A zip file of the app's logs and settings for Studio Artegra's support. It holds no images."
                            AeButton { kind: "quiet"; onFloat: true; text: "Open logs"; onActivated: prefs.app.openLogs() }
                            AeButton { kind: "secondary"; onFloat: true; text: "Save support details…"; onActivated: prefs.app.openSupport() }
                        }
                        SettingRow {
                            title: "Uninstall"
                            sentence: prefs.app && prefs.app.uninstallShown() ? "Removes the app. You choose whether the models, your settings and the app's copies of your images go too. Your results stay."
                                                                              : "This copy was not installed by the installer. Remove it by deleting its folder."
                            reason: prefs.app && prefs.app.uninstallShown() && prefs.session && prefs.session.running ? "Stop or finish the batch first. Uninstalling closes the app." : ""
                            AeButton { visible: prefs.app ? prefs.app.uninstallShown() : false; kind: "danger"; onFloat: true; text: "Uninstall…"
                                       disabled: prefs.session ? prefs.session.running : false; disabledReason: "Stop or finish the batch first. Uninstalling closes the app."
                                       onActivated: prefs.app.askUninstall() }
                        }
                    }
                    // ------------------------------ About: the About dialog's content (C19)
                    Column {
                        visible: prefs.page === "About"
                        width: parent.width
                        spacing: Ae.sp12
                        Row {
                            spacing: Ae.sp12
                            AeBrandmark { unit: 6; color: Ae.ink("text1", Ae.float); anchors.verticalCenter: parent.verticalCenter }
                            AeText { role: "bodyStrong"; text: typeof hostBridge !== "undefined" ? hostBridge.displayName : "Artegra Enhancer (Beta)"; color: Ae.ink("text1", Ae.float); anchors.verticalCenter: parent.verticalCenter }
                        }
                        AeText { tabular: true; text: "Version " + (typeof hostBridge !== "undefined" ? hostBridge.versionText : ""); color: Ae.ink("text2", Ae.float) }
                        AeLines { running: true; width: parent.width; color: Ae.ink("text2", Ae.float)
                                 words: "Upscales architectural renders on this computer's graphics cards. Your images never leave it." }
                        Row {
                            spacing: Ae.sp8
                            AeButton { kind: "secondary"; onFloat: true; text: "Check for updates"; busy: prefs.app && prefs.app.updateState === "checking"; busyText: "Checking for updates…"; onActivated: prefs.app.checkForUpdates() }
                            AeButton { kind: "quiet"; onFloat: true; text: "Release notes"; onActivated: prefs.app.openPage("release") }
                            AeButton { kind: "quiet"; onFloat: true; text: "Source on GitHub"; onActivated: prefs.app.openPage("source") }
                            AeButton { kind: "quiet"; onFloat: true; text: "Licences"; onActivated: prefs.app.openPage("licences") }
                        }
                        AeLines { running: true; visible: prefs.app && prefs.app.updateState !== "idle"; width: parent.width; elide: Text.ElideNone
                                 words: prefs.app ? prefs.app.updateLine() : ""; color: Ae.ink("text2", Ae.float) }
                    }
                }
            }
            // the page's scroll track and the pinned edge's rule, whenever the page runs past the dialog
            AeScrollBar {
                x: parent.width - width
                width: Ae.scrollTrack
                height: parent.height
                visible: pageArea.contentHeight > pageArea.height + 0.5
                size: pageArea.visibleArea.heightRatio
                position: pageArea.visibleArea.yPosition
                onMoved: (p) => pageArea.contentY = p * pageArea.contentHeight
            }
            Rectangle { y: parent.height - 1; width: parent.width - Ae.scrollTrack - Ae.sp4; height: 1; color: Ae.floatEdge
                        visible: pageArea.contentY + pageArea.height < pageArea.contentHeight - 0.5 }
            Rectangle { width: parent.width - Ae.scrollTrack - Ae.sp4; height: 1; color: Ae.floatEdge; visible: pageArea.contentY > 0.5 }
        }
    }
}
