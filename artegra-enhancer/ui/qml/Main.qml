import QtQuick
import QtQuick.Window
import "ae"
import "screens"
import "screens/logic.js" as L

// Artegra Enhancer v6: the window. The native Windows title
// bar stays; the client area starts with the menu bar (32), then the header (48), then the workspace: the
// canvas, the status row and the file table at the left and the 296 px panel at the right. Dialogs are modal over a
// scrim: while one is open the workspace is disabled and no shortcut reaches it (gate G5).
Window {
    id: window
    objectName: "artegraEnhancerWindow"
    visible: true
    width: Math.min(1440, Screen.desktopAvailableWidth)       // px: the first window, inside the desktop
    height: Math.min(900, Screen.desktopAvailableHeight)      // px: the first window, inside the desktop
    minimumWidth: Math.min(960, Screen.desktopAvailableWidth)
    minimumHeight: Math.min(540, Screen.desktopAvailableHeight)
    color: Ae.canvas
    // W2: the name with an en dash, never a middle dot
    title: session.viewed ? session.viewed.name + " – " + hostBridge.displayName : hostBridge.displayName

    // ------------------------------------------------------------------ the model
    Prefs { id: prefs }
    Service {
        id: service
        endpoint: hostBridge.endpoint
        token: hostBridge.token
        fixture: typeof stateFixture !== "undefined" ? stateFixture : null
        onRequestFailed: (m, p, e) => { if (m !== "GET") session.log("warning", e.message, m + " " + p) }
    }
    Session {
        id: session
        service: service
        prefs: prefs
        host: hostBridge
        presetStore: typeof workspaceBridge !== "undefined" ? workspaceBridge : null
        onNotice: (t, a, d) => window.toast(t, a, d)
        onAnnounce: (t, assertive) => window.announce(t, assertive)
    }
    readonly property var fixture: service.fixture
    readonly property var scene: fixture && fixture.scene ? fixture.scene : ({})
    // the smoke check and the QA driver read these
    readonly property bool tabLoaded: true
    readonly property bool tabConnected: service.connected && session.healthSeen
    readonly property bool fastAvailable: session.rulesFast.available
    readonly property bool imageWorkActive: session.running
    readonly property bool reduceMotionNow: Ae.reduceMotion
    // ------------------------------------------------------------------ window state
    property bool closingAccepted: false
    property int dragCount: 0
    property bool singleKeys: prefs.revision >= 0 && prefs.value("singleKeys", true)
    property bool matchEarlier: !!(session.serviceSettings && session.serviceSettings.match_earlier)
    property bool draftsOn: prefs.revision >= 0 && prefs.value("drafts", true)
    property var recentFolders: prefs.revision >= 0 ? prefs.value("recent", []) : []
    readonly property string outputFolder: fixture && fixture.output_dir ? fixture.output_dir : hostBridge.outputDir
    readonly property string updateState: updateBridge.state
    property int restartAttempt: 0
    // s: how long the window keeps reconnecting to a service that still runs before it offers Restart engine (the stated timeout; the window's own patience, not an engine figure: ten of /health's 6 s timeouts)
    readonly property int reconnectPatienceS: 60
    // the host still holds the engine's service (it started it and has not seen it end): a pause in its answers is a
    // reconnect, not a stop (a plain binding, so tests/test_early_wp5_window.py can stand in for the host)
    property bool engineHeld: hostBridge.ready && !hostBridge.crashed
    property bool engineWasReady: false
    // first-run setup shows wherever this copy has an installation to set up (installationBridge.available: an installed
    property bool setupShown: !service.fixtureMode && !!installationBridge.available && !installationBridge.complete
    // What's new, once after an update: the host says when it is due (host/whats_new.py) and is told when it was seen.
    // It waits for first-run setup, and a recording opens it only by its scene (sc.dialog "whatsNew").
    readonly property bool whatsNewWanted: !service.fixtureMode && !!hostBridge.whatsNewDue && !setupShown
    onWhatsNewWantedChanged: if (whatsNewWanted) whatsNew.open = true
    property bool repairShown: false
    readonly property bool dialogOpen: upscaleDialog.open || copiesDialog.open || prefsDialog.open || updateDialog.open || aboutDialog.open
                                       || savePresetDialog.open || managePresets.open || guideDialog.open
                                       || supportDialog.open || confirm.open || whatsNew.open || setupShown || repairShown || !!scene.setup
    // one switch for the window behind a dialog: the workspace is disabled and every shortcut is gated on it
    readonly property bool workspaceInteractive: !dialogOpen && !menus.open
    // the control a person was in before a dialog or menu took the keyboard (disabling the workspace drops its focus,
    // so it is remembered while it has it); focus goes back to it when the dialog closes (WCAG 2.4.3)
    property Item lastWorkspaceFocus: null
    onActiveFocusItemChanged: {
        for (var p = activeFocusItem; p; p = p.parent) if (p === workspace) { lastWorkspaceFocus = activeFocusItem; return }
    }
    onDialogOpenChanged: if (!dialogOpen) Qt.callLater(function () {
        if (lastWorkspaceFocus && lastWorkspaceFocus.visible && !confirm.open) lastWorkspaceFocus.forceActiveFocus(Qt.OtherFocusReason)
    })

    // ------------------------------------------------------------------ menu bar and header
    AeMenuBar {
        id: menuBar
        objectName: "menuBar"
        width: window.width
        enabled: !window.dialogOpen
        openIndex: menus.open && menus.barIndex >= 0 ? menus.barIndex : -1
        onOpenRequested: (i) => window.openBarMenu(i, false)
        Keys.onReturnPressed: window.openBarMenu(Math.max(0, focusIndex), true)
    }
    AeHeader {
        id: header
        objectName: "header"
        y: Ae.hMenuBar
        width: window.width
        version: hostBridge.versionText
        // Help comes first on the header's right
        helpButton: true
        onHelpRequested: menus.showAt(window.barItems(3), header.helpTrigger, false, true, true)
        updateAvailable: updateBridge.state === "available"
        readonly property var outSize: window.viewedOutput()
        outputShown: !!outSize
        output: outSize ? L.sizeWords(outSize[0], outSize[1]) : ""
        input: session.viewed ? L.sizeWords(session.viewed.w, session.viewed.h) : ""
        outputHovered: outHover.containsMouse
        onUpdateRequested: updateDialog.open = true
        MouseArea { id: outHover; anchors.right: parent.right; width: 220;   // px: the Output cell's hover area
                     height: parent.height; hoverEnabled: true; acceptedButtons: Qt.NoButton }
    }
    // ------------------------------------------------------------------ the workspace
    Workspace {
        id: workspace
        objectName: "workspace"
        y: Ae.hMenuBar + Ae.hBand
        width: window.width
        height: window.height - y
        session: session
        app: window
        enabled: window.workspaceInteractive || menus.open
        tableShown: prefs.revision >= 0 && prefs.value("tableShown", window.height >= 800)
    }
    DropArea {
        anchors.fill: parent
        enabled: window.workspaceInteractive
        onEntered: (d) => { window.dragCount = d.urls ? d.urls.length : 0 }
        onExited: window.dragCount = 0
        onDropped: (d) => {
            window.dragCount = 0
            var paths = (d.urls || []).map(function (u) { return L.localPathOf(u) })
            if (paths.length) window.addPaths(paths)
        }
    }
    // the Repair progress card over the canvas: the workspace is read-only meanwhile
    Item {
        visible: window.repairShown
        anchors.fill: parent
        AeScrim { anchors.fill: parent }
        RepairCard { anchors.centerIn: parent; app: window; scene: window.scene.repair || null }
    }
    // first run, Repair and missing files: setup is a real modal state; the workspace is not built behind it
    SetupFlow {
        id: setup
        visible: window.setupShown || !!window.scene.setup
        y: Ae.hMenuBar + Ae.hBand
        width: window.width
        height: window.height - y
        app: window
        scene: window.scene.setup || null
    }
    // ------------------------------------------------------------------ dialogs
    UpscaleDialog { id: upscaleDialog; session: session; app: window; onChose: (v) => { if (v === "start") window.startBatch() } }
    SaveCopiesDialog { id: copiesDialog; session: session; app: window }
    PreferencesDialog { id: prefsDialog; session: session; app: window }
    ScreenDialog {
        id: updateDialog
        title: updateBridge.state === "available" ? "Update available" : "Check for updates"
        dialogWidth: Ae.dialogQuestion + 80
        actions: updateBridge.state === "available" ? [{ text: "Not now", kind: "secondary", value: "later" }, { text: "Download", kind: "primary", value: "download" }]
                 : (updateBridge.state === "failed" ? [{ text: "Close", kind: "secondary", value: "close" }, { text: "Try again", kind: "primary", value: "retry", keepOpen: true }]
                    : [{ text: "Close", kind: "secondary", value: "close" }])
        onChose: (v) => { if (v === "download") updateBridge.openDownload(); else if (v === "retry") window.checkForUpdates() }
        Column {
            x: Ae.sp24
            width: updateDialog.panelWidth - 2 * Ae.sp24
            spacing: Ae.sp8
            Row {
                spacing: Ae.sp8
                AeIcon { iconName: updateBridge.state === "checking" ? "working" : (updateBridge.state === "available" ? "update" : (updateBridge.state === "failed" ? "warning" : "check")); color: Ae.ink("text2", Ae.float); y: 1 }
                AeLines { width: updateDialog.panelWidth - 2 * Ae.sp24 - Ae.icon - Ae.sp8; wrapMode: Text.Wrap; elide: Text.ElideNone; color: Ae.ink("text1", Ae.float)
                          words: Ae.nb(updateBridge.message !== "" ? updateBridge.message : "Checking for updates…") }
            }
            AeText { visible: updateBridge.state === "available"; text: "You have " + hostBridge.versionText + "."; color: Ae.ink("text2", Ae.float); tabular: true }
            AeLines { width: parent.width; role: "meta"; wrapMode: Text.Wrap; elide: Text.ElideNone; color: Ae.ink("text3", Ae.float)
                      words: updateBridge.state === "available" ? "Download opens the release page. Your images, results and settings are kept when you install it."
                                                                : "The app asks GitHub only when you choose Check for updates." }
            Item { width: 1; height: Ae.sp8 }
        }
    }
    ScreenDialog {
        id: aboutDialog
        title: "About Artegra Enhancer"
        brandHead: true
        dialogWidth: Ae.dialogForm
        actions: [{ text: "Close", kind: "secondary", value: "close" }]
        Column {
            x: Ae.sp24
            width: aboutDialog.panelWidth - 2 * Ae.sp24
            spacing: Ae.sp16
            Column {
                spacing: Ae.sp4
                AeText { role: "title"; text: hostBridge.displayName; color: Ae.ink("text1", Ae.float) }
                AeText { tabular: true; text: "Version " + hostBridge.versionText; color: Ae.ink("text2", Ae.float) }
            }
            AeLines { width: parent.width; wrapMode: Text.Wrap; elide: Text.ElideNone; color: Ae.ink("text2", Ae.float)
                      words: "Upscales architectural renders on this computer's graphics cards. Your images never leave it." }
            Row {
                spacing: Ae.sp8
                AeButton { kind: "secondary"; onFloat: true; text: "Check for updates"; busy: updateBridge.state === "checking"; busyText: "Checking for updates…"; onActivated: window.checkForUpdates() }
                AeButton { kind: "quiet"; onFloat: true; text: "Release notes"; onActivated: hostBridge.openPage("release") }
                AeButton { kind: "quiet"; onFloat: true; text: "Source on GitHub"; onActivated: hostBridge.openPage("source") }
                AeButton { kind: "quiet"; onFloat: true; text: "Licences"; onActivated: hostBridge.openPage("licences") }
            }
            AeText { visible: updateBridge.message !== ""; text: updateBridge.message; color: Ae.ink("text2", Ae.float); width: parent.width; wrapMode: Text.Wrap; elide: Text.ElideNone }
            Item { width: 1; height: Ae.sp4 }
        }
    }
    ScreenDialog {
        id: supportDialog
        title: "Save support details"
        dialogWidth: Ae.dialogQuestion + 80
        actions: [{ text: "Cancel", kind: "secondary", value: "cancel" }, { text: "Save…", kind: "primary", value: "save" }]
        // the save's own sentence as a toast (c: it no longer replaces the engine's reason)
        onChose: (v) => { if (v === "save") { var said = hostBridge.saveDiagnosticBundle(); if (said !== "") window.toast(said, "", -1) } }
        AeLines {
            x: Ae.sp24
            width: supportDialog.panelWidth - 2 * Ae.sp24
            running: true
            wrapMode: Text.Wrap
            elide: Text.ElideNone
            color: Ae.ink("text2", Ae.float)
            words: "A zip file with the app's logs, settings and engine records, for Studio Artegra's support. It holds no images. Review it before you share it."
        }
    }
    ScreenDialog {
        id: whatsNew
        title: "What's new in " + hostBridge.versionText
        dialogWidth: Ae.dialogForm
        actions: [{ text: "Close", kind: "secondary", value: "close" }]
        // closed by Close or Esc: the host marks this version's notes as seen, so the card shows once (host/whats_new.py)
        function seen() { if (hostBridge.whatsNewDue) hostBridge.whatsNewSeen() }
        onChose: seen()
        onRejected: seen()
        // a Studio render, a title, two lines, Close. The render is the release's own (an installed copy
        // bundles none yet: the build script's item), so a card with none shows the two lines alone.
        Column {
            x: Ae.sp24
            width: whatsNew.panelWidth - 2 * Ae.sp24
            spacing: Ae.sp16
            Image {
                readonly property string pic: window.scene.whatsNewPicture || ""
                visible: pic !== ""
                source: pic
                width: parent.width
                height: Math.round(parent.width * 10 / 16)    // px: the render at 16:10
                fillMode: Image.PreserveAspectCrop
                smooth: true
                mipmap: true
            }
            AeLines { width: parent.width; running: true; color: Ae.ink("text1", Ae.float)
                      words: "Each image keeps its own settings. Check images to change only those." }
            AeLines { width: parent.width; running: true; color: Ae.ink("text2", Ae.float)
                      words: "Results stack under their image, and Compare shows up to four side by side." }
            Item { width: 1; height: Ae.sp4 }
        }
    }
    // Save as preset… and Manage presets… (W7; P2-3: v3 saved a preset with no dialog under an invented name, and Manage
    // presets… opened a Preferences page). A preset is a file in the presets folder; the
    // studio presets come with the app and can only be duplicated; removing one of the person's own has Undo.
    ScreenDialog {
        id: savePresetDialog
        objectName: "savePresetDialog"
        title: "Save as preset"
        dialogWidth: Ae.dialogQuestion + 80
        initialFocus: presetName
        readonly property var st: session.presetSettingsOf(session.viewed)
        // a name is checked as it is typed: a studio preset's name can't be taken; one of the person's own is replaced,
        // and the dialog says so and names the act (never overwritten silently; AGENTS invariant 4's spirit)
        readonly property var all: typeof workspaceBridge !== "undefined" && workspaceBridge ? workspaceBridge.presets : []
        readonly property string typed: String(presetName.text).trim()
        readonly property var same: all.filter(function (p) { return p.name.toLowerCase() === typed.toLowerCase() })
        readonly property bool studioName: same.some(function (p) { return p.studio })
        readonly property bool replaces: same.length > 0 && !studioName
        actions: [{ text: "Cancel", kind: "secondary", value: "cancel" },
                  { text: replaces ? "Replace preset" : "Save preset", kind: "primary", value: "save", disabled: typed === "" || studioName,
                    reason: typed === "" ? "Give the preset a name." : "A studio preset has this name. Choose another name." }]
        // the name starts empty and Save preset waits for one (a name built from the settings gave every preset the
        // same kind of name)
        onOpenChanged: if (open) presetName.text = ""
        onChose: (v) => { if (v === "save") window.savePresetAs(presetName.text) }
        Column {
            x: Ae.sp24
            width: savePresetDialog.panelWidth - 2 * Ae.sp24
            spacing: Ae.sp12
            // a standard text box: its label above, the typed name from the left
            Column {
                width: parent.width
                spacing: Ae.sp4
                AeText { text: "Name"; color: Ae.ink("text2", Ae.float) }
                AeField { id: presetName; objectName: "presetName"; width: parent.width; onFloat: true; a11yName: "Name"; placeholder: "For example: Exterior, soft" }
            }
            AeText { visible: savePresetDialog.replaces || savePresetDialog.studioName; width: parent.width; role: "meta"; wrapMode: Text.Wrap; elide: Text.ElideNone
                     objectName: "presetNameNote"; color: Ae.ink("text2", Ae.float)
                     text: savePresetDialog.studioName ? "A studio preset has this name. Choose another name."
                                                       : "Your preset " + savePresetDialog.typed + " has this name. Saving replaces it." }
            AeLines { width: parent.width; running: true; color: Ae.ink("text2", Ae.float)
                      words: savePresetDialog.st ? "Keeps the viewed image's settings: " + window.presetWords(savePresetDialog.st) : "" }
            AeLines { width: parent.width; running: true; role: "meta"; color: Ae.ink("text3", Ae.float)
                      words: "Saved as a file in the presets folder, so the studio can share it from the network drive." }
            Item { width: 1; height: Ae.sp4 }
        }
    }
    ScreenDialog {
        id: managePresets
        objectName: "managePresetsDialog"
        title: "Presets"
        dialogWidth: Ae.dialogForm
        actions: [{ text: "Close", kind: "secondary", value: "close" }]
        readonly property var all: typeof workspaceBridge !== "undefined" && workspaceBridge ? workspaceBridge.presets : []
        readonly property int nameW: 192          // the presets' name column; the settings in words start 8 px after it
        Column {
            x: Ae.sp24
            width: managePresets.panelWidth - 2 * Ae.sp24
            spacing: Ae.sp4
            AeText { text: "Studio presets"; color: Ae.ink("text2", Ae.float) }
            Repeater {
                model: managePresets.all.filter(function (p) { return p.studio })
                Item {
                    required property var modelData
                    width: parent.width
                    height: Ae.hControl + Ae.sp4
                    Rectangle { y: parent.height - 1; width: parent.width; height: 1; color: Ae.floatEdge }
                    AeText { anchors.verticalCenter: parent.verticalCenter; text: modelData.name; color: Ae.ink("text1", Ae.float) }
                    AeText { anchors.verticalCenter: parent.verticalCenter; x: managePresets.nameW + Ae.sp8; role: "meta"; tabular: true; color: Ae.ink("text2", Ae.float)
                             text: Ae.nb(window.presetWords(modelData.settings, true)); width: parent.width - x - dupButton.width - Ae.sp8 }
                    AeButton { id: dupButton; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; kind: "quiet"; onFloat: true; text: "Duplicate"
                               onActivated: window.duplicatePreset(modelData) }
                }
            }
            AeLines { width: parent.width; running: true; role: "meta"; color: Ae.ink("text3", Ae.float)
                      words: "Studio presets come with the app. Duplicate one to make a preset you can change." }
            Item { width: 1; height: Ae.sp16 }
            AeText { text: "Your presets"; color: Ae.ink("text2", Ae.float) }
            Repeater {
                model: managePresets.all.filter(function (p) { return !p.studio })
                Item {
                    required property var modelData
                    width: parent.width
                    height: Ae.hControl + Ae.sp4
                    Rectangle { y: parent.height - 1; width: parent.width; height: 1; color: Ae.floatEdge }
                    AeText { anchors.verticalCenter: parent.verticalCenter; text: modelData.name; color: Ae.ink("text1", Ae.float); width: managePresets.nameW }
                    AeText { anchors.verticalCenter: parent.verticalCenter; x: managePresets.nameW + Ae.sp8; role: "meta"; tabular: true; color: Ae.ink("text2", Ae.float)
                             text: Ae.nb(window.presetWords(modelData.settings, true)); width: parent.width - x - removeButton.width - Ae.sp8 }
                    AeButton { id: removeButton; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; kind: "quiet"; onFloat: true; text: "Remove"
                               onActivated: window.removePreset(modelData) }
                }
            }
            AeLines { visible: managePresets.all.filter(function (p) { return !p.studio }).length === 0; width: parent.width; running: true; color: Ae.ink("text2", Ae.float)
                      words: "None yet. Edit > Presets > Save as preset… keeps the viewed image's settings as one." }
            Item { width: 1; height: Ae.sp12 }
            AeLines { width: parent.width; running: true; role: "meta"; color: Ae.ink("text3", Ae.float)
                      words: "Your presets are files in " + window.presetsFolder + ". Choose another folder in Preferences\u00A0>\u00A0Output." }
            Item { width: 1; height: Ae.sp4 }
        }
    }
    // A guide (Help > Quick guide, the import page's Guides; P2-3: v3 opened What's new for every guide):
    // a title and a few plain paragraphs, each true of this build, with Close. Keyboard shortcuts opens its own page.
    ScreenDialog {
        id: guideDialog
        objectName: "guideDialog"
        property var guide: null
        title: guide ? guide.title : ""
        dialogWidth: Ae.dialogForm
        actions: [{ text: "Close", kind: "secondary", value: "close" }]
        Column {
            x: Ae.sp24
            width: guideDialog.panelWidth - 2 * Ae.sp24
            spacing: Ae.sp12
            Repeater {
                model: guideDialog.guide ? guideDialog.guide.paras : []
                AeLines { required property var modelData; width: parent.width; running: true; color: Ae.ink(modelData.lead ? "text1" : "text2", Ae.float); words: modelData.text }
            }
            Item { width: 1; height: Ae.sp4 }
        }
    }
    // questions that lose work, and the close prompt
    Item {
        anchors.fill: parent
        visible: confirm.open
        AeScrim { anchors.fill: parent }
        AeDialog {
            id: confirm
            objectName: "confirmDialog"
            open: false
            // its paragraph runs on to the dialog's measure, never one sentence per line
            runningMessage: true
            anchors.centerIn: parent
            property var handler: null
            onChose: (v) => { var h = handler; handler = null; if (h) h(v) }
            onRejected: { handler = null }
        }
    }
    // ------------------------------------------------------------------ menus and toasts
    MenuLayer {
        id: menus
        objectName: "menus"
        onBarMove: (dir) => window.openBarMenu((menus.barIndex + dir + 4) % 4, true)
        onOpenChanged: if (!open) workspace.fileTable.table.menuRow = -1
    }
    AeToast {
        id: toastItem
        objectName: "toast"
        property int undoDepth: -1
        property var undoAct: null          // an Undo that is not the workspace's (a removed preset)
        x: Math.round((workspace.canvas.width - width) / 2)
        y: Ae.hMenuBar + Ae.hBand + workspace.canvas.height - height - Ae.sp16
        maxWidth: Math.max(240, workspace.canvas.width - 32)
        shown: false
        onActionTriggered: {
            shown = false
            if (undoAct) { var a = undoAct; undoAct = null; a(); return }
            if (undoDepth > 0 && session.undoStack.length === undoDepth) session.undo()
        }
        Timer { id: toastLife; interval: Ae.toastLife; onTriggered: if (!toastItem.hovered) toastItem.shown = false }
    }
    function toast(text, action, depth) {
        if (depth !== -2) toastItem.undoAct = null
        toastItem.text = text
        toastItem.actionText = action || ""
        toastItem.undoDepth = depth
        toastItem.shown = true
        toastLife.restart()
    }
    // the live region (WCAG 4.1.3): a failure is said assertively (an alert), the rest politely (a status); what was said
    // is kept for the G16 proof
    Item {
        id: liveRegion
        objectName: "announcer"
        property string text: ""
        property bool assertive: false
        Accessible.role: assertive ? Accessible.AlertMessage : Accessible.StatusBar
        Accessible.name: text
    }
    property var announced: []
    function announce(t, assertive) {
        liveRegion.assertive = !!assertive
        liveRegion.text = t
        announced = announced.concat([{ text: String(t), assertive: !!assertive }]).slice(-40)
    }

    // ------------------------------------------------------------------ keys: one list, the Shortcuts page reads it
    readonly property var keyMap: [
        { what: "Add images…", keys: ["Ctrl", "O"], seq: "Ctrl+O", act: function () { addImages(null) } },
        { what: "Add a folder…", keys: ["Ctrl", "Shift", "O"], seq: "Ctrl+Shift+O", act: function () { addFolder(null) } },
        { what: "Upscale (opens the Upscale dialog)", keys: ["Ctrl", "Enter"], seq: "Ctrl+Return", act: function () { openUpscale(null) } },
        { what: "Save copies…", keys: ["Ctrl", "Shift", "S"], seq: "Ctrl+Shift+S", act: function () { openCopies() } },
        { what: "Preferences…", keys: ["Ctrl", ","], seq: "Ctrl+,", act: function () { prefsDialog.open = true } },
        { what: "Keyboard shortcuts", keys: ["Ctrl", "/"], seq: "Ctrl+/", act: function () { openPrefsPage("Shortcuts") } },
        { what: "Undo", keys: ["Ctrl", "Z"], seq: "Ctrl+Z", act: function () { session.undo() } },
        { what: "Redo", keys: ["Ctrl", "Y"], seq: "Ctrl+Y", act: function () { session.redo() } },
        { what: "Check all", keys: ["Ctrl", "A"], seq: "Ctrl+A", act: function () { session.checkAll(true) } },
        { what: "Check none", keys: ["Ctrl", "Shift", "A"], seq: "Ctrl+Shift+A", act: function () { session.checkAll(false) } },
        { what: "Remove checked images", keys: ["Delete"], seq: "Delete", act: function () { session.removeChecked() } },
        { what: "Single", keys: ["Ctrl", "Alt", "1"], seq: "Ctrl+Alt+1", act: function () { workspace.canvas.chooseView("single") } },
        { what: "Split", keys: ["Ctrl", "Alt", "2"], seq: "Ctrl+Alt+2", act: function () { workspace.canvas.chooseView("split") } },
        { what: "Side by side", keys: ["Ctrl", "Alt", "3"], seq: "Ctrl+Alt+3", act: function () { workspace.canvas.chooseView("side") } },
        { what: "Zoom to fit", keys: ["Ctrl", "0"], seq: "Ctrl+0", act: function () { workspace.canvas.fit() } },
        { what: "Zoom to 100 %", keys: ["Ctrl", "1"], seq: "Ctrl+1", act: function () { workspace.canvas.actual() } },
        { what: "Zoom in", keys: ["Ctrl", "+"], seq: "Ctrl++", act: function () { workspace.canvas.zoomIn() } },
        { what: "Zoom out", keys: ["Ctrl", "−"], seq: "Ctrl+-", act: function () { workspace.canvas.zoomOut() } },
        { what: "Show or collapse the table", keys: ["Ctrl", "L"], seq: "Ctrl+L", act: function () { toggleTable() } },
        { what: "Make the table taller", keys: ["Ctrl", "Shift", "Up"], seq: "Ctrl+Shift+Up", act: function () { workspace.resizeTable(1) } },
        { what: "Make the table shorter", keys: ["Ctrl", "Shift", "Down"], seq: "Ctrl+Shift+Down", act: function () { workspace.resizeTable(-1) } },
        { what: "Hide or show the panels", keys: ["F11"], seq: "F11", act: function () { workspace.panelsHidden = !workspace.panelsHidden } },
        { what: "Move between regions", keys: ["F6"], seq: "F6", act: function () { cycleRegion(1) } },
        { what: "Move between regions, backwards", keys: ["Shift", "F6"], seq: "Shift+F6", act: function () { cycleRegion(-1) } }
    ]
    readonly property var pictureKeys: [
        { what: "Show Before while held (picture)", keys: ["Space"] }, { what: "Pan (picture)", keys: ["Arrows"] },
        { what: "Pan a screen (picture)", keys: ["Shift", "Arrows"] }, { what: "Zoom in, out, Fit, 100 % (picture)", keys: ["+", "−", "0", "1"] },
        { what: "Before, Split, Side by side (picture)", keys: ["B", "S", "Y"] }, { what: "Close a tooltip, menu or dialog", keys: ["Esc"] }]
    function shortcutList() { return keyMap.map(function (k) { return { what: k.what, keys: k.keys } }).concat(pictureKeys) }
    function keyOf(what) { for (var i = 0; i < keyMap.length; ++i) if (keyMap[i].what === what) return keyMap[i].keys.join("+"); return "" }
    Repeater {
        model: window.keyMap
        Item {
            required property var modelData
            Shortcut {
                sequences: [modelData.seq]
                context: Qt.WindowShortcut
                enabled: window.workspaceInteractive && !(modelData.seq === "Delete" && !workspace.fileTable.activeFocus && !window.tableHasFocus())
                onActivated: modelData.act()
            }
        }
    }
    Shortcut { sequences: ["Ctrl+Enter"]; enabled: window.workspaceInteractive; onActivated: window.openUpscale(null) }
    // Esc closes the topmost tooltip first, wherever the focus is: with nothing focused, or the picture or the
    // panel itself focused, no control's own Esc ran (found by G16). Enabled only while a tooltip shows,
    // so menus and dialogs keep their own Esc otherwise.
    Shortcut { sequences: ["Esc"]; enabled: Ae.shownTipOwner !== null && !!Ae.shownTipOwner.tipShown; onActivated: Ae.dismissTip() }
    function tableHasFocus() { for (var p = window.activeFocusItem; p; p = p.parent) if (p === workspace.fileTable) return true; return false }
    // F6 moves between the regions that are drawn: a collapsed table, the panels hidden by F11 and the workspace behind
    // the import page are skipped, and the import page is a region of its own
    function cycleRegion(dir) {
        var all = [menuBar, workspace.canvas, workspace.statusRow, workspace.fileTable.table, workspace.panel, workspace.importView]
        var regions = all.filter(function (r) { return r === menuBar || r.visible })
        var at = -1
        for (var p = window.activeFocusItem; p && at < 0; p = p.parent) at = regions.indexOf(p)
        var next = regions[(at + dir + regions.length) % regions.length]
        Ae.noteKeyboard()
        // the table: the viewed image's row, brought into view, else its first row shown, never the table itself, which
        // takes no keys and draws no ring (with row 0 scrolled away F6 left the focus on the container)
        if (next === workspace.fileTable.table) { if (focusTableRow()) return }
        if (next === workspace.importView) { focusFirstIn(next); return }
        next.forceActiveFocus(Qt.TabFocusReason)
        if (next === menuBar) menuBar.focusIndex = 0
    }
    function focusTableRow() {
        var ft = workspace.fileTable, view = ft.table.view
        var at = -1
        for (var i = 0; i < ft.entries.length && at < 0; ++i) if (ft.entries[i].kind === "image" && ft.entries[i].id === session.viewedId) at = i
        if (at < 0) {
            // the first row shown: the one under the top of the list's view
            var top = view.indexAt(1, view.contentY + 1)
            at = top >= 0 ? top : (ft.entries.length ? 0 : -1)
        }
        if (at < 0) return false
        view.positionViewAtIndex(at, ListView.Contain)
        view.forceLayout()
        var item = view.itemAtIndex(at)
        if (!item) return false
        item.forceActiveFocus(Qt.TabFocusReason)
        return true
    }
    // the first control a Tab would reach inside an item
    function focusFirstIn(region) {
        function walk(it) {
            if (!it || !it.visible) return null
            if (it.activeFocusOnTab && it !== region) return it
            var kids = it.children || []
            for (var i = 0; i < kids.length; ++i) { var r = walk(kids[i]); if (r) return r }
            return null
        }
        var first = walk(region)
        if (first) first.forceActiveFocus(Qt.TabFocusReason); else region.forceActiveFocus(Qt.TabFocusReason)
    }

    // ------------------------------------------------------------------ the menu bar's menus
    function barItems(i) {
        var s = session, none = !s.hasImages
        var finished = s.checkedImages.some(function (im) { return im.versions && im.versions.length })
        if (i === 0) return [
            { text: "Add images…", key: "Ctrl+O", act: function () { addImages(null) } },
            { text: "Add a folder…", key: "Ctrl+Shift+O", act: function () { addFolder(null) } },
            { text: "Recent folders", submenu: recentFolders.length ? recentFolders.slice(0, 5).map(function (f) { return { text: f, act: function () { addPaths([f]) } } })
                                                                    : [{ text: "No recent folders yet", disabled: true, reason: "Folders you add images from appear here." }] },
            { separator: true },
            { text: "Save copies…", key: "Ctrl+Shift+S", disabled: !finished, reason: "Check finished results to save copies of them.", act: openCopies },
            { separator: true },
            { text: "Preferences…", key: "Ctrl+,", act: function () { prefsDialog.open = true } },
            { separator: true },
            { text: "Exit", act: function () { window.close() } }]
        if (i === 1) return [
            { text: "Undo", key: "Ctrl+Z", disabled: s.undoStack.length === 0, reason: "Nothing to undo.", act: s.undo },
            { text: "Redo", key: "Ctrl+Y", disabled: s.redoStack.length === 0, reason: "Nothing to redo.", act: s.redo },
            { separator: true },
            { text: "Check all", key: "Ctrl+A", disabled: none, reason: "Add an image first.", act: function () { s.checkAll(true) } },
            { text: "Check none", key: "Ctrl+Shift+A", disabled: s.checkedCount === 0, reason: "No image is checked.", act: function () { s.checkAll(false) } },
            { separator: true },
            { text: "Apply these settings to all ready images", disabled: !s.viewed || !s.isEditable(s.viewed), reason: "View an image that has not started.", act: s.applyToAllReady },
            { text: "Presets", submenu: presetItems() },
            { separator: true },
            // the images it would remove are the ones the row menu removes (Session.heldReason)
            { text: "Remove checked", key: "Delete", disabled: s.removableChecked.length === 0,
              reason: s.checkedCount === 0 ? "Check the images to remove. Running images stay." : s.heldReason(s.checkedImages.filter(function (x) { return !s.removable(x) })[0]), act: s.removeChecked },
            { text: "Clear finished", disabled: !s.images.some(function (im) { return im.run && im.run.state === "done" }), reason: "No image has finished yet.", act: s.clearFinished }]
        if (i === 2) {
            var cv = workspace.canvas
            return [
            { text: "Before", key: "hold Space", checkable: true, checked: cv.beforeOn, disabled: !cv.hasResult, reason: "Before needs a result or a live preview.", act: function () { cv.toggleBefore() } },
            { text: "Single", key: "Ctrl+Alt+1", checkable: true, checked: cv.viewMode === "single", disabled: none, reason: "Add an image first.", act: function () { cv.chooseView("single") } },
            { text: "Split", key: "Ctrl+Alt+2", checkable: true, checked: cv.viewMode === "split", disabled: !cv.hasResult, reason: "Split needs a result or a live preview.", act: function () { cv.chooseView("split") } },
            { text: "Side by side", key: "Ctrl+Alt+3", checkable: true, checked: cv.viewMode === "side", disabled: !cv.hasResult, reason: "Side by side needs a result or a live preview.", act: function () { cv.chooseView("side") } },
            { text: "Compare versions…", checkable: true, checked: cv.viewMode === "compare", disabled: !cv.lastVersion, reason: "Compare needs a result.", act: function () { cv.chooseView("compare") } },
            { text: "Protected areas", checkable: true, checked: cv.protectTint, disabled: none, reason: "Add an image first.", act: function () { cv.protectTint = !cv.protectTint } },
            { separator: true },
            { text: "Zoom to fit", key: "Ctrl+0", disabled: none, reason: "Zoom needs an image.", act: cv.fit },
            { text: "Zoom to 100 %", key: "Ctrl+1", disabled: none, reason: "Zoom needs an image.", act: cv.actual },
            { text: "Zoom in", key: "Ctrl++", disabled: none, reason: "Zoom needs an image.", act: cv.zoomIn },
            { text: "Zoom out", key: "Ctrl+−", disabled: none, reason: "Zoom needs an image.", act: cv.zoomOut },
            { separator: true },
            { text: "Show table", key: "Ctrl+L", checkable: true, checked: workspace.tableShown, disabled: none, reason: "Add an image first.", act: toggleTable },
            { text: "Hide panels", key: "F11", checkable: true, checked: workspace.panelsHidden, act: function () { workspace.panelsHidden = !workspace.panelsHidden } }]
        }
        return [
            { text: "Quick guide", act: function () { openGuide(guides()[0]) } },
            { text: "Keyboard shortcuts", key: "Ctrl+/", act: function () { openPrefsPage("Shortcuts") } },
            { text: "Activity", act: function () { activityWindow.visible = true; activityWindow.raise() } },
            { separator: true },
            { text: "Save support details…", act: openSupport },
            { text: "Open logs", act: openLogs },
            { separator: true },
            { text: "Check for updates…", act: function () { updateDialog.open = true; checkForUpdates() } },
            { text: "Licences", act: function () { hostBridge.openPage("licences") } },
            { text: "About Artegra Enhancer", act: function () { aboutDialog.open = true } }]
    }
    function openBarMenu(i, fromKeyboard) {
        var t = menuBar.titleItem(i)
        var p = t ? t.mapToItem(menus, 0, 0) : Qt.point(Ae.sp4, 0)
        menus.open_(barItems(i), Qt.rect(p.x, p.y, t ? t.width : 0, Ae.hMenuBar), "below", "start", menuBar, fromKeyboard, i)
    }
    // Studio presets first under their heading, then the person's own under theirs
    function presetItems() {
        var all = typeof workspaceBridge !== "undefined" && workspaceBridge ? workspaceBridge.presets : []
        var studio = all.filter(function (p) { return p.studio }), mine = all.filter(function (p) { return !p.studio })
        var list = studio.concat(mine)
        var out = list.map(function (p) {
            return { text: p.name, disabled: session.scope.length === 0, reason: "Check images that have not started to give them a preset.",
                     // only what the preset holds, onto each image's own settings (Session.applyPreset)
                     act: function () { session.applyPreset(p.settings) } }
        })
        if (studio.length) out.splice(0, 0, { heading: "Studio presets" })
        if (mine.length) out.splice(studio.length + (studio.length ? 1 : 0), 0, { heading: "Your presets" })
        out.push({ separator: true })
        out.push({ text: "Save as preset…", disabled: !session.viewed, reason: "View an image first.", act: function () { savePresetDialog.open = true } })
        out.push({ text: "Manage presets…", act: function () { managePresets.open = true } })
        return out
    }
    function savePresetFromViewed() { savePresetDialog.open = true }
    // a preset's settings in words, as the record says them ("Redux 2×, Default, Protect on, PNG 16-bit"); Halo
    // Reduction (beta) only when the image would run with it (Session.haloOn)
    function presetWords(st, short, im) {
        if (!st) return ""
        var look = st.custom ? "Custom" : (st.look || "Default")
        var fmt = L.FORMAT_LABELS[st.outputFormat || "png8"] || ""
        var head = L.modeLabel(st.mode || "standard") + " " + L.scaleWord(st.scale || 2) + ", " + look
        if (short) return head + (fmt ? ", " + fmt : "")
        var vals = L.lookValues(look === "Custom" ? "Default" : look)
        var c = st.custom ? st.creativity : vals[0], r = st.custom ? st.resemblance : vals[1], t = st.custom ? st.restoration : vals[2]
        // Protect off is said whatever areas are kept for when it is on again
        var areas = st.protectOn === false ? 0 : (st.protect || []).length
        return head + " (Creativity " + c + ", Resemblance " + r + ", Restoration " + t + "), " + (areas ? "Protect on for " + L.plural(areas, "area", "areas") : "Protect off")
               + ((im ? session.haloOn(im) : session.haloRunsFor(st)) ? ", Halo Reduction (beta) on" : "") + (fmt ? ", " + fmt : "") + "."
    }
    function savePresetAs(name) {
        // the viewed image's settings as a preset keeps them: its run's for one started or finished, its chosen mode
        // (Session.presetSettingsOf), and Protect on or off
        var st = session.presetSettingsOf(session.viewed)
        if (!st) return
        // Halo Reduction (beta) is kept with the preset as the image would run with it, as its sentence says (version 6
        // left it out of the saved preset and out of the one applied)
        var why = workspaceBridge.savePreset(name, { mode: st.mode, look: st.look, custom: st.custom, creativity: st.creativity, resemblance: st.resemblance,
                                                     restoration: st.restoration, scale: st.scale, protect: st.protect, protectOn: st.protectOn !== false,
                                                     outputFormat: st.outputFormat, haloReduction: session.haloRunsFor(st) })
        toast(why === "" ? "Saved the preset " + String(name).trim() + "." : why, "", -1)
    }
    function duplicatePreset(p) {
        var base = String(p.name), settings = JSON.parse(JSON.stringify(p.settings))
        var taken = workspaceBridge.presets.map(function (x) { return x.name.toLowerCase() })
        var name = base + " copy", n = 2
        while (taken.indexOf(name.toLowerCase()) >= 0) name = base + " copy " + n++
        var why = workspaceBridge.savePreset(name, settings)
        toast(why === "" ? "Made " + name + ". Its file is in the presets folder." : why, "", -1)
    }
    function removePreset(p) {
        // the preset's name and settings are copied first: the list the preset came from changes when its file goes
        var name = String(p.name), settings = JSON.parse(JSON.stringify(p.settings))
        var why = workspaceBridge.deletePreset(name)
        if (why !== "") { toast(why, "", -1); return }
        // an Undo step of its own: Edit > Undo and Ctrl+Z bring it back, and the toast's Undo is that step
        session.removedPreset(name, settings)
        toast("Removed the preset " + name + ".", "Undo", session.undoStack.length)
    }

    // ------------------------------------------------------------------ the other menus
    // A recovery's words (Session.recoveriesOf), as the deck says them, and its menu item
    function recoveryText(r) {
        if (r.how === "memory") return Ae.say.lessMemory
        if (r.how === "one") return "Try again on one card"
        if (r.how === "redux") return "Try again in Redux"
        if (r.how === "two") return "Try again at " + L.scaleWord(r.scale) + " (smaller result)"
        return "Try again"
    }
    function recoveryItem(im, r) {
        return { text: recoveryText(r), disabled: !!r.disabled, reason: r.reason || "", act: function () { session.retry(im.id, r.how) } }
    }
    function rowItems(e) {
        var im = e.im, st = L.statusOf(im, null), s = session
        if (e.kind === "version") return [
            { text: "Show file", act: function () { showFile(e) } },
            { text: "Compare versions", act: function () { s.view(im.id); workspace.canvas.chooseView("compare") } },
            { text: "Use these settings for checked images", disabled: s.scope.length === 0, reason: "Check images that have not started.", act: function () { s.useSettingsOf(L.settingsOfEffective(e.version.effective)) } },
            // this row's version, whatever is chosen in Compare
            { text: "Save copies…", act: function () { openCopies({ id: im.id, version: e.version }) } },
            { text: "Copy file name", act: function () { workspaceBridge.copyText(e.version.output.replace(/^.*[\\/]/, "")) } }]
        var items = []
        if (st.status === "done") {
            items.push({ text: "Show file", act: function () { showFile(e) } })
            items.push({ text: "Compare versions", act: function () { s.view(im.id); workspace.canvas.chooseView("compare") } })
            items.push({ text: "Use these settings for checked images", disabled: s.scope.length === 0, reason: "Check images that have not started.", act: function () { s.view(im.id); useSettingsOfViewed() } })
            items.push({ text: "Upscale again…", act: function () { s.upscaleAgain(im.id, false) } })
            if (im.run && im.run.effective && im.run.effective.mode && im.run.effective.mode !== "standard") items.push({ text: "Upscale again in Redux", act: function () { s.upscaleAgain(im.id, true) } })
            items.push({ text: "Save copies…", act: function () { openCopies({ ids: [im.id] }) } })
        } else if (st.status === "failed") {
            // the recoveries that change something for this failure (Session.recoveriesOf, by the service's error.code)
            s.recoveriesOf(im).forEach(function (r) { items.push(recoveryItem(im, r)) })
            // and, as the status row's menu has them, the way to the details of the failure (G12: a failure the same
            // request repeats left Remove as the only way forward)
            items.push({ separator: true })
            items.push({ text: "Save support details…", act: openSupport })
            items.push({ text: "Open logs", act: openLogs })
        } else if (st.status === "tooLarge") {
            // at the smallest scale already, Use 2x would change nothing: it says why instead
            var low = s.smallestScale()
            items.push({ text: "Use " + L.scaleWord(low), disabled: !(im.settings.scale > low), reason: "This image is already at " + L.scaleWord(low) + ".",
                         act: function () { s.setScale(low, [im.id]) } })
        } else if (st.status === "working" || st.status === "starting") {
            items.push({ text: "Stop this image", act: function () { s.stopImage(im.id) } })
        } else if (st.status === "stopped") {
            items.push({ text: "Queue again", act: function () { s.queueAgain(im.id) } })
        } else if (st.status === "queued" || (st.status === "waiting" && im.run && im.run.state === "queued")) {
            // a queued image has not started: it leaves the batch and is Ready again, Not started (P10, v2 offered
            // "Stop this image" on an image that was not running)
            // ... and one that waits in the batch (for the engine, a mode's files or the processor check)
            items.push({ text: "Take out of this batch", act: function () { s.stopImage(im.id) } })
        } else if (st.status === "notStarted" && st.code === "bad_output_dir") {
            // a start the service refused for its output folder: the way on is another folder
            items.push({ text: "Choose another folder…", act: chooseFolderAfterRefusal })
        }
        items.push({ separator: true })
        items.push({ text: "Copy file name", act: function () { workspaceBridge.copyText(im.name) } })
        // a row being added back by Undo says that, not the running image's reason; one rule
        // and one reason for every door (Session.heldReason; a paused row said a running image's reason here while the
        // Delete key removed it)
        items.push({ text: "Remove", disabled: !s.removable(im), reason: s.heldReason(im),
                     act: function () { s.removeIds([im.id]) } })
        return items
    }
    // the row menu from its trigger: the "⋯" button (under it, right edges aligned, flipped above near the foot) or the
    // pointer of a right-click
    function openRowMenuFrom(e, trigger, x, y, pointer) {
        workspace.fileTable.table.menuRow = workspace.fileTable.entries.indexOf(e)
        if (pointer) menus.showFrom(rowItems(e), trigger, x, y, 0, 0, "below", "start", workspace.fileTable.table, false)
        else menus.showAt(rowItems(e), trigger, Ae.keyboardMode, true, true)
    }
    // the Status filter's menu at its header cell: under it when there is room, else above it (v2: it opened at the
    // table's left edge, 1,200 px from the cell, found in X-status-filter)
    function openFilterMenu(ft, cell) {
        var c = ft.counts()
        menus.showAt(["All", "Ready", "Queued", "Done", "Failed"].map(function (k) {
            // the count in the key column, right-aligned in text3, as a menu's keys are ("Done, 11" read as a cell)
            var empty = k !== "All" && c[k] === 0 && ft.filter !== k
            return { text: k, key: empty ? "" : L.grouped(c[k]), checkable: true, checked: ft.filter === k, disabled: empty,
                     reason: empty ? "No image is " + k.toLowerCase() + "." : "", act: function () { ft.filter = k } }
        }), cell || ft, false, true)
    }
    function openViewMenu(row) {
        var cv = workspace.canvas, narrow = row.form === "narrow"
        var items = [
            { text: "Single", key: "Ctrl+Alt+1", checkable: true, checked: cv.viewMode === "single", act: function () { cv.chooseView("single") } },
            { text: "Split", key: "Ctrl+Alt+2", checkable: true, checked: cv.viewMode === "split", disabled: !cv.hasResult, reason: "Split needs a result or a live preview.", act: function () { cv.chooseView("split") } },
            { text: "Side by side", key: "Ctrl+Alt+3", checkable: true, checked: cv.viewMode === "side", disabled: !cv.hasResult, reason: "Side by side needs a result or a live preview.", act: function () { cv.chooseView("side") } },
            { text: "Compare versions", checkable: true, checked: cv.viewMode === "compare", disabled: !cv.lastVersion, reason: "Compare needs a result.", act: function () { cv.chooseView(cv.viewMode === "compare" ? "single" : "compare") } }]
        if (narrow) items = items.concat([{ separator: true },
            { text: "Before", key: "hold Space", checkable: true, checked: cv.beforeOn, disabled: !cv.hasResult, reason: "Before needs a result or a live preview.", act: function () { cv.toggleBefore() } },
            { text: "Protected areas", checkable: true, checked: cv.protectTint, act: function () { cv.protectTint = !cv.protectTint } }])
        menus.showAt(items, row.viewMenuButton, false, false, true)
    }
    function openZoomMenu(row) {
        var cv = workspace.canvas
        var items = [{ text: "Fit", key: "Ctrl+0", checkable: true, checked: cv.zoom === 0, act: cv.fit }]
        ;[0.5, 1, 2, 4].forEach(function (z) { items.push({ text: Math.round(z * 100) + " %", key: z === 1 ? "Ctrl+1" : "", checkable: true, checked: Math.abs(cv.zoom - z) < 0.001, act: function () { cv.setZoom(z) } }) })
        menus.showAt(items, row.zoomButton, false, false, true)
    }
    function openAddMenu(row) {
        menus.showAt([{ text: "Add images…", key: "Ctrl+O", act: function () { addImages(row) } }, { text: "Add a folder…", key: "Ctrl+Shift+O", act: function () { addFolder(row) } }],
                     row.addButton, false, false, false)
    }
    function openStatusMore(row) {
        var st = statusState()
        var items = (st.more || []).slice()
        items.push({ text: "Save support details…", act: openSupport })
        items.push({ text: "Open logs", act: openLogs })
        menus.showAt(items, row.moreButton, false, false, true)
    }
    // the cost band's batch menu, above its "⋯" button
    function openBatchMenu(band) {
        var items = [{ text: session.paused ? "Resume" : "Pause after the current part", disabled: session.pausing || session.stopping,
                       reason: session.stopping ? Ae.say.pauseWhileStopping : Ae.say.pauseWhilePausing, act: function () { if (session.paused) session.resume(); else session.pause() } },
                     { separator: true },
                     { text: "Stop batch…", danger: true, act: askStopBatch }]
        menus.showAt(items, band.menuButton, false, false, true)
    }
    // the record's More menu, under its button: the record's other actions
    function openRecordMenu(btn, items) { menus.showAt(items, btn, Ae.keyboardMode, true, false) }
    function openModeMenu(btn) {
        var modes = ["standard", "fast", "turbo"].filter(function (m) { return session.rulesOf(m).shown })
        var items = modes.map(function (m) {
            var r = session.rulesOf(m)
            return { text: Ae.modeLabel(m), checkable: true, checked: L.shared(session.scope, "mode") === m, disabled: m !== "standard" && (!r.available || r.checking),
                     reason: r.checking ? "Checking " + Ae.modeLabel(m) + "'s files…" : Ae.modeUnusable(m), act: function () { session.setMode(m) } }
        })
        items.push({ separator: true })
        items.push({ text: "Compare versions", disabled: !workspace.canvas.lastVersion, reason: "Compare needs a result.", act: function () { workspace.canvas.chooseView("compare") } })
        items.push({ text: "Presets", submenu: presetItems() })
        items.push({ text: "Apply these settings to all ready images", disabled: !session.viewed || !session.isEditable(session.viewed), reason: "View an image that has not started.", act: session.applyToAllReady })
        menus.showAt(items, btn, false)
    }
    function openLookMenu(ctl, cells) {
        menus.showUnder(cells.map(function (c) { return { text: c.text, checkable: true, checked: L.sharedLook(session.scope) === c.value, disabled: !!c.reason, reason: c.reason || "",
                                                          hint: L.LOOK_LINES[c.value] || "", act: function () { session.setLook(c.value) } } }), ctl, false)
    }
    function openPrefsLookMenu(ctl, dlg) {
        menus.showUnder(L.LOOK_ORDER.map(function (l) { return { text: l, checkable: true, checked: dlg.draft.nLook === l, act: function () { dlg.set("nLook", l) } } }), ctl, false)
    }
    function openPrefsFormatMenu(ctl, dlg) {
        menus.showAt(["png8", "png16", "tiff16", "jpeg"].map(function (f) { return { text: L.FORMAT_LABELS[f], checkable: true, checked: dlg.draft.nFormat === f, act: function () { dlg.set("nFormat", f) } } }), ctl, false)
    }
    function openCopyFormatMenu(ctl, dlg) {
        // one order everywhere: PNG 8-bit, PNG 16-bit, TIFF 16-bit, JPEG
        menus.showAt(["png8", "png16", "tiff16", "jpeg"].map(function (f) { return { text: L.FORMAT_LABELS[f], checkable: true, checked: dlg.format === f, act: function () { dlg.format = f } } }), ctl, false)
    }
    function openFormatMenu(ctl, dlg) {
        menus.showAt(["png8", "png16", "tiff16", "jpeg"].map(function (f) { return { text: L.FORMAT_LABELS[f], checkable: true, checked: dlg.format === f, act: function () { dlg.format = f } } }), ctl, false)
    }
    // Save to ("In a subfolder named Enhanced"): with images from more than
    // one folder, a folder named Enhanced in each image's own folder is a choice, and the dialog opens on it, so one
    // Enter never sends one project's finals into another's client folder; the one output folder stays a choice
    property bool saveBeside: false
    readonly property bool besideDefault: true
    function openSaveToMenu(ctl) {
        var several = upscaleDialog.sourceFolders.length > 1
        var list = [{ text: outputFolder !== "" ? outputFolder : "No folder yet", checkable: true, checked: outputFolder !== "" && !(several && saveBeside),
                      disabled: outputFolder === "", reason: "Choose a folder.", act: function () { window.saveBeside = false } }]
        if (several) list.push({ text: "A folder named Enhanced in each image's folder", checkable: true, checked: saveBeside, act: function () { window.saveBeside = true } })
        // a chosen folder takes over only once it is chosen: a cancelled chooser leaves Save to as it was
        menus.showAt(list.concat([{ separator: true }, { text: "Choose a folder…", act: function () { if (chooseOutputFolder() !== "") window.saveBeside = false } }]), ctl, false)
    }

    // ------------------------------------------------------------------ acts
    function addPaths(paths) {
        session.addPaths(paths)
        var folders = recentFolders.slice()
        paths.forEach(function (p) {
            var f = /\.[a-z0-9]{2,5}$/i.test(p) ? p.replace(/[\\/][^\\/]*$/, "") : p
            folders = [f].concat(folders.filter(function (x) { return x !== f }))
        })
        prefs.setValue("recent", folders.slice(0, 5))
    }
    function addImages(opener) {
        if (service.fixtureMode) return
        var paths = workspaceBridge.pickImages()
        if (paths.length) addPaths(paths)
    }
    function addFolder(opener) {
        if (service.fixtureMode) return
        var f = workspaceBridge.pickFolder("Add a folder")
        if (f !== "") addPaths([f])
    }
    function pickFolder(title) { return service.fixtureMode ? "" : workspaceBridge.pickFolder(title) }
    function chooseOutputFolder() { var f = pickFolder("Save results to"); if (f !== "") hostBridge.rememberOutput(f); return f }
    // after a start refused for its folder: the folder chosen is the results' folder (the Upscale dialog's Save to),
    // and the toast says so
    function chooseFolderAfterRefusal() {
        var f = chooseOutputFolder()
        if (f === "") return
        saveBeside = false
        toast("The folder for results is now " + f + ".", "", -1)
    }
    function choosePresetsFolder() { var f = pickFolder("Keep presets in"); if (f !== "") workspaceBridge.setPresetsFolder(f) }
    function toggleTable() { workspace.tableShown = !workspace.tableShown; prefs.setValue("tableShown", workspace.tableShown) }
    // a text field being typed in is taken before the window acts on what it holds: Ctrl+Enter and the menus move no focus
    // (the job went out with the old Description while the field showed the typed one)
    function commitTyping() {
        for (var p = window.activeFocusItem; p; p = p.parent) if (p.aeField === true) { p.commit(); return }
    }
    function openUpscale(opener) {
        commitTyping()
        if (session.readyChecked.length === 0) return
        upscaleDialog.opener = opener
        saveBeside = besideDefault && upscaleDialog.sourceFolders.length > 1
        upscaleDialog.open = true
    }
    function startBatch() {
        var fmt = upscaleDialog.format
        session.readyChecked.forEach(function (im) { im.settings.outputFormat = fmt })
        // the session says "Upscaling …" once the service has taken the images (Session.startGroups)
        session.startGroups(outputFolder, draftsOn, true, saveBeside && upscaleDialog.sourceFolders.length > 1)
    }
    // only: { id, version } from a version's own row, so that version is the one copied. Every opening of
    // Save copies comes here, so none takes an earlier row's version (the dialog keeps it through its close; C2-1)
    // only.ids: the images to copy, whatever is checked (a row's own Save copies…, the batch summary's), so the
    // person's checks stay as they are; with no ids, the checked images
    function openCopies(only) {
        commitTyping()
        copiesDialog.onlyVersion = only && only.version ? { id: only.id, key: only.version.jobId + "/" + only.version.itemId } : null
        copiesDialog.onlyIds = only && only.ids ? only.ids.slice() : (only && only.version ? [only.id] : null)
        copiesDialog.open = true
    }
    // Save copies' Save to: with results from several folders, a folder named Copies beside each
    // result, which the dialog opens on, or one chosen folder
    function openCopiesSaveToMenu(ctl, dlg) {
        var list = [{ text: dlg.folder !== "" ? dlg.folder : "No folder yet", checkable: true, checked: dlg.folder !== "" && !dlg.beside,
                      disabled: dlg.folder === "", reason: "Choose a folder.", act: function () { dlg.beside = false } }]
        if (dlg.several) list.push({ text: "A folder named Copies beside each result", checkable: true, checked: dlg.beside, act: function () { dlg.beside = true } })
        menus.showAt(list.concat([{ separator: true }, { text: "Choose a folder…", act: function () { var f = pickFolder("Save copies to"); if (f !== "") { dlg.folder = f; dlg.folderChosen = true; dlg.beside = false } } }]), ctl, false)
    }
    function saveCopies(dlg) {
        commitTyping()
        var items = dlg.results.map(function (r) {
            var it = { path: r.v.output, stem: r.v.output.replace(/^.*[\\/]/, "").replace(/\.[^.]+$/, "") + dlg.suffix }
            if (dlg.beside) it.folder = dlg.copiesFolderOf(r.v.output)
            return it
        })
        // the window says the copies are being made, and that a second request waits its turn (it was
        // dropped with no word); the close prompt asks while any are left (copiesInFlight)
        var busy = workspaceBridge.copying
        workspaceBridge.saveCopies({ items: items, format: dlg.format, quality: dlg.quality, long_edge: dlg.longEdge, folder: dlg.beside ? "" : dlg.folder })
        if (items.length === 0) return
        copiesInFlight += 1
        toast(busy ? "Saving " + L.plural(items.length, "more copy", "more copies") + " after the ones being saved."
                   : "Saving " + L.plural(items.length, "copy", "copies") + "…", "", -1)
    }
    property int copiesInFlight: 0          // Save copies requests the host has not finished
    function copiesLeftWords() {
        var n = typeof workspaceBridge !== "undefined" && workspaceBridge ? workspaceBridge.copiesLeft : 0
        return n > 0 ? L.plural(n, "copy is", "copies are") + " not saved yet. Closing now stops them."
                     : "Copies are still being saved. Closing now stops them."
    }
    Connections {
        target: typeof workspaceBridge !== "undefined" ? workspaceBridge : null
        // r: the host's answer as an object (WorkspaceBridge.copiesFinished is QVariant; C2-2). The toast and the Activity
        // entry say the same words: what was saved, and why a copy was not
        function onCopiesFinished(r) {
            window.copiesInFlight = Math.max(0, window.copiesInFlight - 1)
            var f = (r && r.failed || []).length, words = copiesWords(r)
            toast(words, "", -1)
            session.log(f || copiesUnread(r) ? "warning" : "done", words, JSON.stringify(r).slice(0, 600))
        }
    }
    // what Save copies says when it ends: the copies saved, those that were not and why, and those saved as they were
    // because their colour profile could not be read (the host's profile_unread; the toast dropped that note)
    function copiesUnread(r) { return (r && r.saved || []).filter(function (x) { return x && x.profile_unread === true }).length }
    function copiesWords(r) {
        r = r || {}
        var n = (r.saved || []).length, f = (r.failed || []).length, u = copiesUnread(r)
        if (n === 0 && f === 0 && r.message) return r.message          // the host's own word for a request with nothing in it
        var w = f === 0 ? "Saved " + L.plural(n, "copy", "copies") + "." : "Saved " + n + ". " + L.plural(f, "copy was", "copies were") + " not saved: " + r.failed[0].reason
        if (u > 0) w += " " + L.grouped(u) + (u === 1 ? " is saved as it is: its colour profile could not be read."
                                                      : " are saved as they are: their colour profiles could not be read.")
        return w
    }
    function showFile(e) {
        var path = e.kind === "version" ? e.version.output : (e.im.versions && e.im.versions.length ? e.im.versions[e.im.versions.length - 1].output : "")
        // a result that was moved, renamed or deleted, or whose drive is away, is said with the service's sentence and its
        // log reference, as the Beta said it (the click did nothing)
        if (path && !service.fixtureMode) service.post("/api/open", { path: path }, function (err) {
            if (!err) return
            var words = "Could not open the file location. " + err.message
            toast(words, "", -1)
            session.log("warning", words, err.log_ref ? "log " + err.log_ref : "")
        }, { quiet: true })
    }
    function useSettingsOfViewed() {
        var im = session.viewed
        if (!im) return
        var eff = im.run && im.run.effective ? im.run.effective : (im.versions && im.versions.length ? im.versions[im.versions.length - 1].effective : null)
        session.useSettingsOf(eff ? L.settingsOfEffective(eff) : im.settings)
    }
    // a choice made here replaces a Graphics memory choice Preferences was holding, so the
    // held one is never applied over it later
    function useLessMemory() { service.post("/api/settings", { memory_profile: "balanced" }, function (err) { if (!err) session.holdMemory(""); toast(err ? err.message : "The next images use less memory.", "", -1) }) }
    function askStopBatch() {
        var waiting = session.activeImages.filter(function (im) { return im.run.state === "queued" }).length
        confirm.title = "Stop the batch?"
        // what happens to each kind of image, the ones in progress included: a stopped image is
        // ready again in the list, with its own settings
        var onCards = session.activeImages.filter(function (im) { return im.run.state !== "queued" }).length
        // the images Pause holds after a part are stopped too, and their finished parts go
        var held = session.images.filter(function (im) { return L.isPausedRun(im.run) }).length
        // and what of their work is lost, in the service's terms: Stop batch cancels them (service/runner.py
        // cancel_job, _end_cancelled) and their finished passes are removed
        confirm.message = L.stopWords(onCards, waiting, held)
        confirm.actions = [{ text: "Keep working", kind: "secondary", value: "keep" }, { text: "Stop batch", kind: "danger", value: "stop" }]
        confirm.focusIndex = 0
        confirm.handler = function (v) { if (v === "stop") session.stopBatch() }
        confirm.open = true
    }
    function askUninstall() {
        confirm.title = "Uninstall " + hostBridge.displayName + "?"
        // the glossary's words: results, never "enhanced images"
        // the uninstaller's options name the app's copies of your images
        confirm.message = "The app closes and Windows removes it. You can keep or remove the downloaded models, your settings and the app's copies of your images. Your results are never removed."
        confirm.actions = [{ text: "Keep it", kind: "secondary", value: "keep" }, { text: "Uninstall", kind: "danger", value: "uninstall" }]
        confirm.focusIndex = 0
        // an uninstaller that could not start says why, and Preferences opens again
        confirm.handler = function (v) {
            if (v !== "uninstall") return
            if (hostBridge.startUninstall()) { window.closingAccepted = true; window.close(); return }
            var why = hostBridge.uninstallProblem
            if (why !== "") window.toast(why, "", -1)
            prefsDialog.open = true
        }
        prefsDialog.close()
        confirm.open = true
    }
    function askRepair() {
        confirm.title = "Repair the installation?"
        confirm.message = "Checks every file the app needs and restores what is missing. Your images, results and settings stay. The engine stops while it runs."
        confirm.actions = [{ text: "Cancel", kind: "secondary", value: "cancel" }, { text: "Repair", kind: "primary", value: "repair" }]
        confirm.focusIndex = -1
        confirm.handler = function (v) { if (v === "repair") { prefsDialog.close(); repairShown = true; hostBridge.repair() } }
        confirm.open = true
    }
    // Repair is for a copy with an installation to repair (installationBridge.available: an installed copy, or a demo's
    function repairAvailable() { return !!installationBridge.available && !session.running }
    // the reason in place beside a disabled Repair
    function repairReason() { return !installationBridge.available ? "Repair is for installed copies. This copy runs from its folder." : "Stop or finish the batch first." }
    // what the app keeps on this computer: the models and the app's own folder, from the host
    function diskUse() {
        if (fixture) return fixture.disk_use || null
        return typeof workspaceBridge !== "undefined" && workspaceBridge ? workspaceBridge.diskUse(hostBridge.modelsDir) : null
    }
    function gbWords(bytes) {
        if (!(bytes >= 0)) return "not known"
        var gb = bytes / 1e9
        return gb >= 10 ? Math.round(gb) + " GB" : (gb >= 0.1 ? (Math.round(gb * 10) / 10) + " GB" : Math.max(1, Math.round(bytes / 1e6)) + " MB")
    }
    function showFolder(path) { if (!fixture && path) workspaceBridge.showFolder(path) }
    readonly property string presetsFolder: fixture && fixture.presets_folder ? fixture.presets_folder
                                            : (typeof workspaceBridge !== "undefined" && workspaceBridge ? workspaceBridge.presetsFolder : "")
    function uninstallShown() { return hostBridge.uninstallAvailable }
    function openSupport() { supportDialog.open = true }
    function openLogs() { hostBridge.openLogs() }
    function openPage(w) { hostBridge.openPage(w) }
    function openPrefsPage(p) { prefsDialog.page = p; prefsDialog.open = true }
    // The only update request: when a person asks for it (BP 6; one GET, never in the background)
    QtObject { id: updateAction; signal clicked(); onClicked: updateBridge.check() }
    function checkForUpdates() { updateAction.clicked() }
    function updateLine() {
        if (updateBridge.state === "idle") return "Not checked since the app started."
        return updateBridge.message
    }
    // The guides (Help > Quick guide, the import page's Guides): every limit and fact in
    // them is the service's, through the mode rules (L.modeRules on /health engine.standard, fast, turbo) and /health
    // output; a figure the service does not send is left out of the sentence, never filled with a constant.
    function guides() { return guideList(session.rulesRedux, session.rulesFast, session.rulesTurbo, session.health) }
    // a list from the service's answer as a JS array: a live answer's lists come from JSON.parse, but a recording the
    // host hands over (--state-fixture) reaches QML as a sequence, which Array.isArray does not take; [] for anything else
    function seq(v) { return v && typeof v === "object" && typeof v.length === "number" ? Array.prototype.slice.call(v) : [] }
    // a list of Looks in words: "every Look" when it is all of them, else "Light and Default"
    function looksWords(looks) {
        var l = (looks || []).slice()
        if (!l.length) return ""
        if (l.length === L.LOOK_ORDER.length && L.LOOK_ORDER.every(function (x) { return l.indexOf(x) >= 0 })) return "every Look"
        return l.length === 1 ? l[0] : l.slice(0, -1).join(", ") + " and " + l[l.length - 1]
    }
    // a mode's scales in words, from its smallest (the service's engine.standard.scales, else the panel's first cell)
    // to its rules' largest: "2× to 8×", "2× only" (only: the guide's own word), "" when the largest is not known
    function scaleSpan(rules, health, only) {
        var e = health && health.engine && health.engine.standard ? health.engine.standard : null
        var given = e ? seq(e.scales) : []
        var lo = given.length ? Math.min.apply(null, given) : L.SCALES[0]
        var hi = rules ? Number(rules.maxScale) || 0 : 0
        if (!(hi > 0)) return ""
        return hi === lo ? L.scaleWord(lo) + (only ? " only" : "") : L.scaleWord(lo) + " to " + L.scaleWord(hi)
    }
    // the colour and bit depth results are written in (/health output: colour, processing_bits); "" when not sent
    function outputWords(health) {
        var o = health && health.output ? health.output : null
        if (!o) return ""
        var names = { srgb: "sRGB", "display-p3": "Display P3", "adobe-rgb": "Adobe RGB" }
        var c = o.colour ? (names[String(o.colour).toLowerCase()] || String(o.colour)) : ""
        var b = Number(o.processing_bits) || 0
        var copyBits = 16                // the deepest copy Save copies writes (its formats: PNG 16-bit, TIFF 16-bit)
        return ((c !== "" ? "Results are saved in " + c + "." : "")
                + (b > 0 ? (c !== "" ? " " : "") + "The results are " + b + "-bit" + (b < copyBits ? ", so a " + copyBits + "-bit copy holds " + b + "-bit detail." : ".") : ""))
    }
    function guideList(redux, fast, turbo, health) {
        var tShown = !!(turbo && turbo.shown)
        var modes = tShown ? "Redux, Bolt and Turbo" : "Redux and Bolt"
        var rSpan = scaleSpan(redux, health, false), rLooks = looksWords(redux ? redux.looks : [])
        var fSpan = scaleSpan(fast, health, true), fLooks = looksWords(fast ? fast.looks : [])
        var fFacts = [fLooks, fSpan].filter(function (x) { return x !== "" }).join(", ")
        var fMp = fast && Number(fast.maxMp) > 0 ? Math.round(Number(fast.maxMp)) : 0
        var tSpan = scaleSpan(turbo, health, false)
        var tl = turbo ? (turbo.looks || []) : []
        var tLooks = tl.length ? "the " + looksWords(tl) + (tl.length === 1 ? " Look" : " Looks") : ""
        var tFacts = [tSpan, tLooks].filter(function (x) { return x !== "" }).join(" and ")
        var reduxMax = redux && Number(redux.maxScale) > 0 ? L.scaleWord(Number(redux.maxScale)) : ""
        var out = outputWords(health)
        return [{ title: "Choosing a Look", line: "What each Look changes, from Light to Extreme.", paras: [
                      { lead: true, text: "A Look sets how much new detail the engine invents. Every Look keeps the image's layout. The Looks differ in how far surfaces are redrawn." },
                      { text: "Light adds the least. Planting keeps its species, so it suits exteriors with planting and images close to final." },
                      { text: "Default adds new texture to plain surfaces and holds shapes. It is the usual choice for finals." },
                      { text: "Strong, Heavy and Extreme each add more, for soft or low-detail renders. Look closely at people, text and small objects before you deliver." },
                      { text: "Fine-tuning's three sliders change a Look's values, and the Look then reads Custom. Protect keeps the checked areas' shape and features at every Look." }] },
                { title: modes, line: "Which mode to use for finals and for drafts.", paras: [
                      { lead: true, text: "Redux makes finals: " + [rLooks, rSpan, "the results you deliver."].filter(function (x) { return x !== "" }).join(", ") },
                      { text: "Bolt makes drafts faster" + (fFacts !== "" ? ": " + fFacts : "") + (fMp > 0 ? ", for images up to about " + fMp + " MP" : "")
                              + ". Its results go to a Drafts folder." },
                      tShown ? { text: "Turbo is for large batches of drafts: " + (tFacts !== "" ? tFacts + ", with" : "with") + " small texture and colour differences." } : null,
                      { text: "Each mode's row says its time for the checked images. A draft's record has Upscale again in Redux, which makes the final with the same settings." }].filter(function (p) { return p !== null }) },
                { title: "Delivering for print", line: "Scale, paper sizes and ppi, and Save copies for clients.", paras: [
                      { lead: true, text: "The line under Output gives the result's size in pixels and the largest paper it prints at, with its ppi." },
                      { text: "Choose the scale that reaches the paper you need." + (reduxMax !== "" ? " Redux goes up to " + reduxMax + "; the" : " The") + " engine says which sizes each image can take." },
                      { text: "For a client, Save copies in the File menu makes JPEG, PNG or TIFF copies at a long edge you choose, with nothing upscaled again. The masters stay as they are." },
                      out !== "" ? { text: out } : null].filter(function (p) { return p !== null }) },
                { title: "Keyboard shortcuts", line: "Every key the app answers, from this build's own list.", paras: [] }]
    }
    function openGuide(g) {
        if (!g) return
        if (g.title === "Keyboard shortcuts") { openPrefsPage("Shortcuts"); return }
        guideDialog.guide = g
        guideDialog.open = true
    }

    // ------------------------------------------------------------------ Preferences values
    function cards() { return session.serviceSettings && session.serviceSettings.available_gpus ? session.serviceSettings.available_gpus : [] }
    function autoMemoryWords() {
        var p = session.health && session.health.engine && session.health.engine.memory ? session.health.engine.memory.profiles || [] : []
        if (!p.length) return "Chooses for each card when the engine starts."
        var same = p.every(function (x) { return x.name === p[0].name })
        var word = function (n) { return n === "reference" ? "the original settings" : "less memory" }
        return same ? "Uses " + word(p[0].name) + (p.length > 1 ? " on both GPUs now." : " now.") : p.map(function (x) { return "GPU " + (x.gpu + 1) + ": " + word(x.name) }).join(". ") + "."
    }
    function splitWords() {
        var sp = session.health && session.health.engine ? session.health.engine.split : null
        // what it does, never a speed it has not measured
        if (sp && sp.proven === false) return "A single image uses both GPUs only where that has been proven on this hardware."
        return "A single image uses both GPUs when both are free."
    }
    function prefsValues() {
        var ss = session.serviceSettings || {}
        return { notify: ss.notify !== false, holdSleep: ss.hold_sleep !== false, reduceMotion: prefs.value("reduceMotion", "windows"),
                 nMode: (prefs.value("newImages", {}) || {}).mode || "standard", nLook: (prefs.value("newImages", {}) || {}).look || "Default",
                 nScale: (prefs.value("newImages", {}) || {}).scale || 2, nFormat: (prefs.value("newImages", {}) || {}).outputFormat || "png8",
                 // a Graphics memory choice the service could not take yet is shown as chosen (Session.saveSettings)
                 drafts: prefs.value("drafts", true), matchEarlier: !!ss.match_earlier, memoryProfile: session.heldMemoryProfile || ss.memory_profile || "auto",
                 split: ss.split !== false, singleKeys: prefs.value("singleKeys", true) }
    }
    // d: the dialog's values; was: what it showed when it opened (PreferencesDialog.saved), else what is saved now
    function savePrefs(d, was) {
        prefs.setValue("reduceMotion", d.reduceMotion)
        prefs.setValue("newImages", { mode: d.nMode, look: d.nLook, scale: d.nScale, outputFormat: d.nFormat })
        prefs.setValue("drafts", d.drafts)
        prefs.setValue("singleKeys", d.singleKeys)
        if (d.reduceMotion === "on") Ae.reduceMotion = true
        else if (d.reduceMotion === "off") Ae.reduceMotion = false
        else Ae.reduceMotion = typeof aeReduceMotion !== "undefined" ? !!aeReduceMotion : false
        // only the service settings this Save changes, Graphics memory on its own (one request with all of them was
        // refused whole during a batch, after the dialog had closed)
        var ch = L.prefsChanges(d, was || prefsValues())
        session.saveSettings(ch.body, ch.memory, function (words) { toast(words, "", -1) })
    }

    // ------------------------------------------------------------------ what the bands and the status row say
    function viewedOutput() {
        var im = session.viewed
        if (!im) return null
        var v = im.versions && im.versions.length ? im.versions[im.versions.length - 1] : null
        if (v && v.outputSize && !session.isEditable(im)) return v.outputSize
        return [im.w * im.settings.scale, im.h * im.settings.scale]
    }
    function stageWords() {
        var im = session.viewed
        if (!im || !im.run) return ""
        var lv = session.live[im.run.jobId + "/" + im.run.itemId]
        var w = L.passWords(lv, im.run)
        var mode = im.run.effective ? im.run.effective.mode : im.settings.mode
        if (mode && mode !== "standard") w = Ae.modeLabel(mode) + ": " + w.charAt(0).toLowerCase() + w.slice(1)
        return w
    }
    function countWords() {
        var s = session, n = s.images.length
        if (s.running && s.batchIds.length) {
            var done = s.batchIds.filter(function (id) { var im = s.byId[id]; return im && im.run && im.run.state === "done" }).length
            return done + " of " + L.grouped(s.batchIds.length) + " done"
        }
        if (s.checkedCount > 0 && s.checkedCount < n) return s.checkedCount + " of " + L.grouped(n) + " checked"
        return L.plural(n, "image", "images")
    }
    // the panel's scope, said on its Upscale title whenever the checked images mix ones it edits with running or
    // finished ones: the count keeps the batch's "2 of 12 done"
    // (wireframe S04 note 6), and the panel says what it changes
    function scopeNote() {
        var s = session
        if (s.lockedChecked.length > 0 && s.editableChecked.length > 0)
            return "Editing " + L.grouped(s.editableChecked.length) + " of " + L.grouped(s.checkedCount) + " checked"
        return ""
    }
    // a first start come from /health engine.start. Before the service answers, the figure is the last answer's, kept
    // with this state folder's preferences (rememberEngineStart); with none kept, or an answer that sends none, the line
    // names no figure. The host hands the window its endpoint only once the engine is ready (host/app.py
    // startup_health), so a live first launch has no answer to take a figure from: that is the remembered figure's use.
    function engineStartFacts() {
        var h = session.health
        var st = session.healthSeen && h && h.engine && h.engine.start ? h.engine.start : null
        var kept = prefs.revision >= 0 ? prefs.value("engineStart", null) : null
        var said = st ? Number(st.first_start_s) : (!session.healthSeen && kept ? Number(kept.first_start_s) : 0)
        return { seconds: said > 0 ? said : 0, firstStart: !!session.firstStart || !!(st && st.first_start === true),
                 measured: !!(st ? st.measured : (kept && kept.measured)) }
    }
    function startTimeWords() { var f = engineStartFacts(); return f.seconds > 0 ? L.durationWords(f.seconds / 60) : "" }
    // every answer's figure is kept for the next launch (only when it changes, so the one-second poll writes nothing)
    function rememberEngineStart(h) {
        var st = h && h.engine && h.engine.start ? h.engine.start : null
        if (!st || !(Number(st.first_start_s) > 0)) return
        var kept = prefs.value("engineStart", null)
        if (kept && Number(kept.first_start_s) === Number(st.first_start_s) && !!kept.measured === !!st.measured) return
        prefs.setValue("engineStart", { first_start_s: Number(st.first_start_s), measured: !!st.measured })
    }
    Connections { target: session; function onHealthChanged() { window.rememberEngineStart(session.health) } }
    function importEngineLine() {
        // the S01 recording's own line (a fixture flag, kept until that recording carries engine.start)
        if (service.fixtureMode && scene.engineLine) return scene.engineLine
        if (session.healthSeen && !session.engineStarting) return ""
        var t = startTimeWords()
        return "The engine is starting." + (t !== "" ? " The first start takes " + t + "." : "") + " You can add images now."
    }
    // the time left is the batch's schedule (Session.schedule): the running images' own eta, then the queue on the cards
    // that can take work, the same schedule every row's clock reads, so the last row and "Done around" never disagree
    // (v3 divided the queue over both cards while one was off)
    function batchEtaS() {
        var sc = session.schedule
        return { s: sc.leftS, known: sc.known }
    }
    // Low graphics memory before a run: from /health, a card the batch would use
    // that reports less free graphics memory than the service's own floor for an image (engine.split.floor_gb, the
    // free memory it asks of a card before sharing an image with it). The words name the scale the checked images are
    // set to (the largest when they differ) and the card that is short, never a scale nobody chose.
    // A card is judged by the free memory the next image will find there (nextImageFreeGb), never by the card's raw
    // reading: this app's idle engine holds memory it reuses for the next image (a warm 5090 read 17 GB raw free under
    // the 19 GB floor after every run, while the service's own figure read 30.7 GB, so every run that followed another
    // was told "2× may fail", and the band's one button changed the results for good).
    function tightMemory() {
        var s = session
        if (s.running || s.readyChecked.length === 0 || !s.health || !s.health.engine) return null
        var e = s.health.engine
        var floor = e.split && e.split.floor_gb ? Number(e.split.floor_gb) : 0
        if (!(floor > 0)) return null
        // a card the service runs in its lighter memory profile (engine.memory.profiles[i].changes_output: cards up to
        // 24 GB) works in smaller pieces by design, so the floor is not its limit and its free memory is no warning; what
        // such a card does instead is the band's small-card sentence (smallCardNotes). Version 7 told every 12 and 16 GB
        // card "2× may fail" before every run.
        var small = smallCardGpus()
        var low = (e.workers || []).filter(function (w) { if (w.state === "failed" || w.state === "working" || small.indexOf(w.gpu) >= 0) return false
                                                          var f = nextImageFreeGb(w, e); return f !== null && f < floor })
        if (!low.length) return null
        var sc = 0
        s.readyChecked.forEach(function (im) { sc = Math.max(sc, im.settings.scale) })
        var g = low[0].gpu + 1, free = nextImageFreeGb(low[0], e)
        return { scale: L.scaleWord(sc), gpu: g, free: free,
                 line: L.scaleWord(sc) + " may fail on GPU " + g, tip: "GPU " + g + " has " + (Math.round(free * 10) / 10) + " GB of graphics memory free." }
    }
    // The free graphics memory the next image on a worker's card will find: the service's own figure for the
    // card, /health engine.split.cards[i].vram_free_gb, which is the driver's reading plus what this app's own engines
    // hold there at that moment (service/runner.py _split_cards: an idle engine's memory is the next image's to use, and
    // a stopped engine's memory is freed). The worker's vram_free_gb is the raw reading: it leaves that memory out, and
    // for a stopped engine it can be a reading taken while the engine still held the card. The raw figure is used only
    // when the service sends no figure for the card (an older service, a recording without it); null when neither says.
    function nextImageFreeGb(w, e) {
        var rows = e && e.split ? seq(e.split.cards) : []
        for (var i = 0; i < rows.length; ++i) {
            var r = rows[i]
            if (r && r.gpu === w.gpu && r.vram_free_gb !== null && r.vram_free_gb !== undefined) return Number(r.vram_free_gb)
        }
        return w.vram_free_gb !== null && w.vram_free_gb !== undefined ? Number(w.vram_free_gb) : null
    }
    // service's sentence for each (/health engine.memory.profiles[i]: changes_output, message)
    function smallCardProfiles() {
        var h = session.health
        var p = h && h.engine && h.engine.memory ? seq(h.engine.memory.profiles) : []
        return p.filter(function (x) { return x && x.changes_output === true })
    }
    function smallCardGpus() { return smallCardProfiles().map(function (x) { return x.gpu }) }
    // What the band's tooltip says for small cards, for these images: each image's plan at its scale names the cards a
    // small-card warning applies to (scales[s].warnings, code small_card), said in that card's profile sentence (the
    // warning's own message when the profile has none; one sentence once). An answer whose plans carry no warnings list
    // falls back to the profiles of the cards that take work. Only the service's words: none when it sends none.
    function smallCardNotes(images) {
        var said = {}
        smallCardProfiles().forEach(function (x) { if (x.message) said[x.gpu] = String(x.message) })
        var out = [], planFacts = false
        function add(t) { if (t && out.indexOf(t) < 0) out.push(t) }
        ;(images || []).forEach(function (im) {
            var sc = im && im.scales && im.settings ? im.scales[String(im.settings.scale)] : null
            if (!sc || sc.warnings === undefined || sc.warnings === null) return
            planFacts = true
            seq(sc.warnings).forEach(function (w) {
                if (!w || w.code !== "small_card") return
                var gpus = seq(w.gpus)
                if (gpus.length) gpus.forEach(function (g) { add(said[g] || String(w.message || "")) })
                else add(String(w.message || ""))
            })
        })
        if (!planFacts && (images || []).length) session.workingCards.forEach(function (w) { add(said[w.gpu]) })
        return out
    }
    // a tooltip with the small-card sentences after it (the band's words stay; a visible line for it is a design
    // question)
    // ... and the service's spill warnings for them (L.spillNotes)
    function withCardNotes(tip, images) {
        var n = smallCardNotes(images)
        L.spillNotes(images).forEach(function (t) { if (n.indexOf(t) < 0) n.push(t) })
        return n.length ? (tip ? tip + " " : "") + n.join(" ") : (tip || "")
    }
    // The batch's finish, one source for every place that says it: the cost band, the close
    // prompt, the Stop dialog and the tray read this one binding, so one batch never shows two clocks (v2 rounded the same
    // estimate twice, a second apart, and said 12:41 in the close prompt over 12:42 in the band)
    readonly property var batchFinish: {
        var e = batchEtaS(), ms = session.nowMs + e.s * 1000
        return { s: e.s, known: e.known, ms: ms, clock: session.clockText(ms), left: L.durationWords(e.s / 60) }
    }
    // the finish if the checked images started now (the cost band before a run, the Upscale dialog)
    readonly property var startNowFinish: {
        var est = session.estimate
        if (!est || !est.known) return { known: false, clock: "", minutes: 0 }
        return { known: true, minutes: est.minutes, clock: session.clockText(session.nowMs + est.minutes * 60000) }
    }
    // The engine gave up: three restarts failed and nothing restarts it until a person presses Restart engine: set when
    // the third restart's engine has ended too (hostBridge.onChanged below)
    property bool engineGaveUp: false
    readonly property bool gaveUpNow: session.lostEngine && (engineGaveUp || !!scene.engineGaveUp)
    // What the cost band says, fitted to its room in every state: line 1
    // holds the batch's state or cost, line 2 when it is done or why nothing can start, each with a shorter form the band
    // draws when the whole one does not fit (AeCostBand.line1Short, line2Short); what a short form leaves out is in the
    // band's tooltip. Rooms at 100 %: about 263 px with no buttons, 195 beside Pause and the batch menu, 239 for line 1
    // after the warning glyph, about 126 beside Save GPU memory (tests/test_v6_band.py renders every variant at the
    // longest clocks at 100, 125 and 150 %).
    function costState() {
        var s = session
        var tm = tightMemory()
        // where the service says an image needs more graphics memory than the card has, it runs it slowly, partly in shared
        // memory, as 5.0.1 does: the band says that, not that it may fail
        var spillCount = s.running ? 0 : s.readyChecked.filter(function (im) { return L.spillNote(im) !== "" }).length
        if (tm && spillCount > 0) return { batchState: "tightMemory", tightScale: tm.scale, tightLine: tm.scale + " may run slowly on GPU " + tm.gpu,
                                           line2Short: tm.scale + " may run slowly", tip: withCardNotes(tm.tip, s.readyChecked) }
        if (tm) return { batchState: "tightMemory", tightScale: tm.scale, tightLine: tm.line, line2Short: Ae.mayFailLine(tm.scale), tip: withCardNotes(tm.tip, s.readyChecked) }
        if (s.lostEngine || (s.healthSeen && !s.engineReady && s.running)) {
            var waiting = s.images.filter(function (im) { return im.run && ["queued", "preparing", "running", "finishing", "interrupted"].indexOf(im.run.state) >= 0 }).length
            // after the third failed restart nothing will carry on by itself: the band says what to do
            if (gaveUpNow) return { line1: "The engine stopped", line2: "Restart it to carry on with " + L.plural(waiting, "image", "images"), error: true, stopped: true, busy: false,
                                    tip: "Restart engine is in the status row." }
            return { line1: Ae.say.engineWaiting, line2: Ae.engineAwayLine(waiting), error: true, busy: false }
        }
        if (s.running) {
            if (s.stopping) return { batchState: "stopping", busy: true }
            // the service says paused at once and lets the images on the cards finish their pass: pausing while any
            var onCards = s.activeImages.some(function (im) { return ["preparing", "running", "finishing"].indexOf(im.run.state) >= 0 })
            // what Pause waits for, in the words of the images on the cards ("Pausing after the current part" beside
            // two images made in one part each named a part nowhere on screen): the part an image in parts is
            // in, else the running images themselves
            if (s.pausing || (s.paused && onCards)) {
                var oncard = s.activeImages.filter(function (im) { return ["preparing", "running", "finishing"].indexOf(im.run.state) >= 0 })
                var parted = oncard.filter(function (im) { return (im.run.stages || 1) > 1 })
                var waitFor = parted.length ? "After part " + ((parted[0].run.stage || 0) + 1) + " of " + parted[0].run.stages
                            : (oncard.length === 1 ? "When the running image finishes" : "When the running images finish")
                return { batchState: "pausing", busy: true, line1: "Pausing…", line2: waitFor }
            }
            // the images that carry on at Resume: the queued ones and the ones Pause held after a pass
            if (s.paused) return { batchState: "paused", busy: true, waiting: s.images.filter(function (im) { return im.run && (im.run.state === "queued" || L.isPausedRun(im.run)) }).length }
            // the service holds the queued images for its processor check (or its runtime read): the hold, not a clock,
            // since when they start is not known; the service's sentence, with its upper bound, in the tooltip
            if (s.checkHold !== "") {
                var hw = L.checkWait({ message: s.checkHold })
                return { line1: hw, line1Short: hw === L.CHECK_PREFIX ? "Waiting for a check" : hw, line2: "Time known when it ends",
                         line2Short: "Time not known yet", busy: true, tip: withCardNotes(s.checkHold, s.activeImages) }
            }
            var f = batchFinish
            if (s.failedCards.length > 0 && s.cardCount > 1) {
                var ok = s.workers.filter(function (w) { return w.state !== "failed" })
                var g = ok.length ? ok[0].gpu + 1 : 2
                // the same test as the status row (Session.cardRetry): a card the service is still trying is not
                // "off"; the time is for the cards working now either way, as the schedule counts only those
                var gOff = s.failedCards[0].gpu + 1, trying = s.cardRetry(s.failedCards[0]).retrying
                var offWords = trying ? "Trying GPU " + gOff + " again" : "GPU " + gOff + " is off for this batch"
                // the finish clock stays at rest with a card off, its day with it (v4 drew no clock and kept "Done around
                // 3:41 am tomorrow" in the tooltip); the status row says which card is off
                if (!f.known) return { line1: offWords, line2: "Estimating the time…", error: true, busy: true }
                return { line1: capital(f.left) + " left on GPU " + g, line1Short: capital(f.left) + " left", line2: "Done around " + f.clock,
                         line2Short: "Done " + f.clock, error: true, busy: true,
                         tip: withCardNotes(trying ? "GPU " + gOff + " could not start and is being tried again. GPU " + g + " carries on alone until it starts."
                                                   : "GPU " + gOff + " is off for this batch. GPU " + g + " carries on alone.", s.activeImages) }
            }
            if (!f.known) return { batchState: "estimating", busy: true, tip: withCardNotes("", s.activeImages) }
            // a batch on a small card: the service's sentence for it in the tooltip (its time is not measured yet)
            return { line1: capital(f.left) + " left", line2: "Done around " + f.clock, line2Short: "Done " + f.clock, busy: true, tip: withCardNotes("", s.activeImages) }
        }
        if (s.readyChecked.length === 0) {
            var runningOnly = s.checkedCount > 0 && s.checkedImages.every(function (im) { return im.run && ["preparing", "running", "finishing"].indexOf(im.run.state) >= 0 })
            if (runningOnly) return { line1: Ae.say.runningLocked, line2: Ae.say.checkReady, disabled: true }
            var idle = idleReason()
            return { line1: idle.line1, line2: idle.line2, line2Short: idle.line2Short || "", tip: idle.tip || "", disabled: true }
        }
        var st = startNowFinish
        if (!st.known) return { batchState: "estimating" }
        // while the engine starts, the batch waits for it: no finish clock is true yet
        if (s.engineStarting) return { line1: capital(L.durationWords(st.minutes)) + " for " + L.plural(s.readyChecked.length, "image", "images"),
                                       line1Short: capital(L.durationWords(st.minutes)), line2: "Waits for the engine",
                                       tip: withCardNotes("A batch started now begins when the engine is ready.", s.readyChecked) }
        var n = s.readyChecked.length
        var inBolt = s.readyChecked.filter(function (im) { return im.settings.mode === "fast" }).length
        var stays = s.readyChecked.filter(function (im) { return im.limit }).length
        var stayFigure = L.staysFigure(s.readyChecked.filter(function (im) { return im.limit }), "fast", s.rulesFast)
        var cost = capital(L.durationWords(st.minutes))
        // before a run the band's time is what starting now would take: said once, in its tooltip; with Halo
        // Reduction (beta) on for some of the images, the tooltip says for how many
        var halo = s.readyChecked.filter(function (im) { return s.haloOn(im) }).length
        var tip = "If the batch starts now." + (halo > 0 ? " Halo Reduction (beta) is on for " + (halo === n ? (n === 1 ? "it" : "all " + L.grouped(n)) : L.grouped(halo) + " of them") + "." : "")
        // the service's spill warning: line 2 says it with the warning's mark, so the time is read as a floor; the
        // finish clock and the service's sentence are in the tooltip
        if (spillCount > 0)
            return { line1: cost + " for " + L.plural(n, "image", "images"), line1Short: cost,
                     line2: spillCount === n ? "May run slowly: low graphics memory" : L.plural(spillCount, "image", "images") + " may run slowly",
                     line2Short: "May run slowly", error: true,
                     tip: withCardNotes(tip + " Done around " + st.clock + "." + (stays > 0 && inBolt > 0 ? " " + inBolt + " in Bolt, " + stays + " in Redux." : ""), s.readyChecked) }
        if (stays > 0 && inBolt > 0)
            return { line1: cost + ": " + inBolt + " in Bolt, " + stays + " in Redux", line1Short: cost + " for " + L.plural(n, "image", "images"),
                     line2: "Done around " + st.clock, line2Short: "Done " + st.clock,
                     // Bolt's size figure as the mode row and the table's cell say it (engine.fast.max_mp, 9.4): one
                     // figure everywhere the window says it (the service's own sentence still says "about 9")
                     // an image Bolt refuses for memory is not over the size figure, so with any such image the tip
                     // keeps the no-figure form, as the mode row's stay line does 
                     tip: withCardNotes(tip + " " + L.plural(stays, "image is", "images are") + (stayFigure > 0 ? " over " + stayFigure + " MP" : " too large for Bolt") + " and " + (stays === 1 ? "runs" : "run") + " in Redux.", s.readyChecked) }
        return { line1: cost + " for " + L.plural(n, "image", "images"), line1Short: cost, line2: "Done around " + st.clock, line2Short: "Done " + st.clock, tip: withCardNotes(tip, s.readyChecked) }
    }
    function capital(t) { return t ? t.charAt(0).toUpperCase() + t.slice(1) : t }
    // Why nothing can start, said from what the list holds (v3 told a finished batch to "Check an image marked
    // Ready" when no image was Ready): a Ready image to check when there is one; else the failed image
    // to try again; else every image is done, and more can be added (another version is Upscale again… in a record)
    // v5: "Every image is done" only when every image is done; images still in the batch (queued,
    // on a card, held by Pause, waiting to resume) are said as that, never as done
    function inBatchRun(im) {
        return !!im.run && (["queued", "preparing", "running", "finishing", "interrupted"].indexOf(im.run.state) >= 0 || L.isPausedRun(im.run))
    }
    function idleReason() {
        var s = session
        var ready = s.images.filter(function (im) { return s.isReadyToStart(im) && !(im.run && im.run.state === "failed") }).length
        var failed = s.images.filter(function (im) { return im.run && im.run.state === "failed" }).length
        var done = s.images.filter(function (im) { return im.run && im.run.state === "done" }).length
        var inBatch = s.images.filter(inBatchRun).length
        if (ready > 0) return { line1: Ae.say.noneReady.replace(/\.$/, ""), line2: Ae.say.checkReady.replace(/\.$/, "") }
        if (failed > 0) return { line1: "No image is ready to upscale", line2: failed === 1 ? "Check the failed image to try it again" : "Check a failed image to try it again",
                                 line2Short: "Check a failed image" }
        if (!s.images.length) return { line1: "No images yet", line2: "Add images to upscale more", line2Short: "Add images", tip: "" }
        // every image left to start is one the service's planner refuses at its scale (a 32 GB PC today):
        // the band says so in the table's own word ("Too large for 2×"), and its tooltip and the commit's reason
        // give the planner's own sentence, with its figures
        var rest = s.images.filter(function (im) { return !(im.run && im.run.state === "done") && !inBatchRun(im) })
        var refused = rest.filter(function (im) { return !!im.tooLarge })
        if (rest.length > 0 && refused.length === rest.length) {
            var scs = []
            refused.forEach(function (im) { if (scs.indexOf(im.settings.scale) < 0) scs.push(im.settings.scale) })
            var at = scs.length === 1 ? " for " + L.scaleWord(scs[0]) : (rest.length === 1 ? " at its scale" : " at their scales")
            var all = rest.length === s.images.length
            var who = all ? (rest.length === 1 ? "The image is" : (scs.length === 1 ? "Every image is" : "The images are")) : (rest.length === 1 ? "The other image is" : "The others are")
            var why = String((refused.filter(function (im) { return im.id === s.viewedId })[0] || refused[0]).tooLarge)
            return { line1: "No image is ready to upscale", line2: who + " too large" + at, line2Short: "Too large" + (scs.length === 1 ? at : ""),
                     tip: why, why: why }
        }
        if (done === s.images.length)
            return { line1: "Every image is done", line2: "Add images to upscale more", line2Short: "Add images",
                     tip: "To make another version of an image, use Upscale again… in its record." }
        if (inBatch > 0 && done + inBatch === s.images.length)
            return { line1: "No image is ready to upscale", line2: "The rest are in this batch", line2Short: "The rest are in it" }
        return { line1: "No image is ready to upscale", line2: "Add images to upscale more", line2Short: "Add images" }
    }
    // the commit's reason while it cannot start, in one sentence pair, and, while a batch runs, that the checked
    // images are in it already
    // the commit's tooltip while it is live but the engine is not ready ("Waits for the engine")
    // said once (v4 repeated the band's "Waits for the engine" before it)
    function commitTip() { return session.engineStarting || (session.lostEngine && !gaveUpNow) ? "A batch started now begins when the engine is ready." : "" }
    // v5: the reason is chosen from the checked images' own states first: all in this batch; some done
    // and the rest in it (said with both counts); all done; only then the list's idle reason (v4 fell to "Every image
    // is done" whenever a done image was checked beside queued ones)
    function commitReason() {
        var s = session
        if (s.readyChecked.length > 0) return ""
        var n = s.checkedCount
        if (n > 0) {
            var inBatch = s.checkedImages.filter(inBatchRun).length
            var done = s.checkedImages.filter(function (im) { return im.run && im.run.state === "done" }).length
            if (inBatch === n)
                return n === 1 ? "The checked image is already in this batch." : "The " + L.grouped(n) + " checked images are already in this batch."
            if (inBatch > 0 && done + inBatch === n)
                return L.grouped(done) + " of the " + L.grouped(n) + " checked images " + (done === 1 ? "is" : "are") + " done. "
                       + (inBatch === 1 ? "The other is in this batch." : "The other " + L.grouped(inBatch) + " are in this batch.")
            if (done === n && s.images.some(function (im) { return s.isReadyToStart(im) && !(im.run && im.run.state === "failed") }))
                return (n === 1 ? "The checked image is done. " : "The checked images are done. ") + Ae.say.checkReady
        }
        var idle = idleReason()
        // with the planner's own sentence when every image is refused (its figures are the service's)
        return idle.line1 + ". " + idle.line2 + "." + (idle.why ? " " + idle.why : "")
    }
    // the result name the Upscale dialog shows for an image (the service's rule); tests compare it with the file
    function expectedResult(id) {
        var im = session.byId[id]
        return im ? L.resultName(im.name, im.settings.scale, im.settings.mode, im.settings.outputFormat || "png8", {}) : ""
    }
    // why a scale or Look cell can't be used for the images the panel edits (the cells' own reasons)
    function cellReason(kind, value) {
        var lim = session.limitsFor(session.scope)          // the panel's own limits
        return kind === "scale" ? L.scaleReason(value, lim.mode, lim.rules, session.scope) : L.lookReason(value, lim.mode, lim.rules)
    }
    function dialogTimeWords() {
        var est = session.estimate
        if (!est || !est.known) return "Estimating the time…"
        // the cards it is said for are the ones that can take work: "on GPU 2" while GPU 1 is off
        var w = session.workingCards
        var cards = session.cardCount > 1 ? (w.length > 1 ? " on both GPUs" : (w.length === 1 ? " on GPU " + (w[0].gpu + 1) : "")) : ""
        return capital(L.durationWords(est.minutes)) + cards + ". Done around " + startNowFinish.clock + "."
    }
    property var statusMore: []
    // The engine could not start before the window's first answer: the host stopped it for a problem the
    // service named (/health problems[0], which the host keeps as its status: a models folder that can't be reached,
    // missing model files, a start that took too long), or it ended on its own. The service's own sentence is said
    // with Try again, and Repair installation where a repair can run ("Models missing or unreadable"); an engine that
    // ended says "The engine stopped." with Restart engine. Version 7 said "The engine stopped." for both, so a person
    // with missing models was never told why nor offered Repair. host: hostBridge (a plain object in tests).
    function startFailure(host, setupOpen, repairOk) {
        if (!(host.engineStarted && !host.busy && !host.ready && !setupOpen)) return null
        var why = String(host.status || "")
        if (!host.crashed && why !== "")
            return { middle: "failure", words: why, shortWords: "The engine could not start", actions: [{ text: "Try again" }], act: ["restart"],
                     more: repairOk ? [{ text: "Repair installation…", act: askRepair }] : [] }
        return { middle: "failure", words: Ae.say.engineStopped, shortWords: Ae.say.engineStoppedShort, actions: [{ text: "Restart engine" }], act: ["restart"] }
    }
    function statusState() {
        var s = session, im = s.viewed
        if (!service.fixtureMode && !s.healthSeen) {
            var sf0 = startFailure(hostBridge, setupShown, repairAvailable())
            if (sf0) return sf0
            return { middle: "engine", words: "Starting the engine…", shortWords: "Starting the engine…" }
        }
        if (s.lostEngine) {
            var attempt = scene.restartAttempt || restartAttempt
            if (attempt > 0 && attempt <= 3 && !gaveUpNow)
                return { middle: "engine", words: "The engine stopped. Restarting it (attempt " + attempt + " of 3)…", shortWords: "Restarting the engine (" + attempt + " of 3)…" }
            // the engine's service still runs (the host holds it ready) but its answers stopped: the window keeps asking
            // and says so ("Reconnecting"); Restart engine is offered only after reconnectPatienceS without an
            // answer. Version 7 reached this state only from a recording's flag, so a live pause in the answers
            // read "The engine stopped." with a Restart engine that did nothing while the host held the service.
            // counted from when the answers stopped (a loss the window marked itself, at a restart, has no start yet: now)
            var lostS = scene.reconnecting && scene.lostSeconds !== undefined ? Number(scene.lostSeconds)
                        : Math.max(1, Math.round((s.nowMs - (s.lostSince > 0 ? s.lostSince : s.nowMs)) / 1000))
            if (scene.reconnecting || (engineHeld && lostS < reconnectPatienceS))
                return { middle: "engine", words: "Reconnecting to the engine… " + lostS + " s", shortWords: "Reconnecting…" }
            return { middle: "failure", words: Ae.say.engineStopped, shortWords: Ae.say.engineStoppedShort, actions: [{ text: "Restart engine" }], act: ["restart"],
                     more: [] }
        }
        // every card failed to start: nothing will start by itself, so the row says so with its one act
        if (s.allCardsFailed && !s.lostEngine)
            return { middle: "failure", words: s.cardCount > 1 ? "No graphics card could start the engine." : "The graphics card could not start the engine.",
                     shortWords: "The engine could not start", actions: [{ text: "Try again" }], act: ["retryCard"] }
        if (s.engineStarting) {
            var secs = Math.max(1, Math.round((s.nowMs - s.engineStartMs) / 1000))
            // a first start says its expected time, from /health engine.start; with no figure sent it says none
            var sf = engineStartFacts(), first = sf.firstStart && sf.seconds > 0 ? L.durationWords(sf.seconds / 60) : ""
            return { middle: "engine", words: "Starting the engine… " + secs + " s" + (first !== "" ? ". The first start takes " + first + "." : ""),
                     shortWords: "Starting the engine… " + secs + " s" + (first !== "" ? " of " + first : "") }
        }
        if (s.failedCards.length > 0 && s.cardCount > 1) {
            var g = s.failedCards[0].gpu + 1, other = s.workers.filter(function (w) { return w.state !== "failed" })
            // whether the service is still trying the card is its own fact (/health workers[i].retrying), the
            // one test the cost band reads too; the count of tries is said only with the service's limit
            var tries = s.cardRetry(s.failedCards[0])
            // before a run there is no batch to name: the other card upscales alone, and every time is said for it
            var g2 = other.length ? other[0].gpu + 1 : 2
            // Try GPU n again stays while the service retries: it skips the service's back-off (up to 5 min), and
            // /api/engine/retry has no other route in the window
            if (tries.retrying)
                return { middle: "warning", words: "GPU " + g + " could not start. Trying again" + (tries.limit > 0 ? " (" + Math.min(tries.failures, tries.limit) + " of " + tries.limit + ")" : "") + ".",
                         shortWords: "Trying GPU " + g + " again", actions: [{ text: "Try GPU " + g + " again", shortText: "Try GPU " + g }], act: ["retryCard"] }
            return { middle: "warning", words: s.running ? "GPU " + g + " is off for this batch. GPU " + g2 + " carries on."
                                                         : "GPU " + g + " is off. Every image runs on GPU " + g2 + ".",
                     shortWords: "GPU " + g + " is off", actions: [{ text: "Try GPU " + g + " again", shortText: "Try GPU " + g }], act: ["retryCard"] }
        }
        // (by the row's own status: a failed image whose new start the service refused says that refusal, not the
        // failure's recoveries)
        if (im && im.run && im.run.state === "failed" && L.statusOf(im, null).status === "failed") {
            // the service's own sentence; the first recovery that changes something, the others under More
            var fs = L.statusOf(im, null)
            var recs = s.recoveriesOf(im)
            var first = recs.filter(function (r) { return !r.disabled })[0] || { how: "same" }
            var act1 = first.how === "memory" ? { text: Ae.say.lessMemory, shortText: Ae.say.lessMemoryShort } : { text: recoveryText(first) }
            return { middle: "failure", words: fs.sentence,
                     shortWords: fs.cause === "oom" || fs.cause === "ram" ? Ae.say.outOfMemoryCell : (fs.cause === "disk" ? Ae.say.driveFullCell : "Failed"),
                     actions: [act1], act: ["retry:" + first.how],
                     more: recs.filter(function (r) { return r !== first }).map(function (r) { return recoveryItem(im, r) }) }
        }
        // held by Pause: the service's own words, no bar and no Stop
        if (im && L.isPausedRun(im.run)) {
            var ps = L.statusOf(im, null)
            return { middle: "engine", kind: "info", words: ps.sentence + " It carries on when you press Resume.", shortWords: "Paused " + ps.measure }
        }
        if (s.paused && im && im.run && im.run.state === "queued") return { middle: "engine", kind: "info", words: "Paused. This image waits for Resume.", shortWords: "Paused" }
        // held by the service for its processor check: the service's sentence, with its upper bound
        if (im && im.run && im.run.state === "queued" && L.checkWait(im.run) !== "") {
            var cs = L.statusOf(im, null)
            return { middle: "engine", kind: "info", words: cs.sentence, shortWords: cs.word }
        }
        if (im && im.run && ["running", "preparing", "finishing"].indexOf(im.run.state) >= 0) {
            var lv = s.live[im.run.jobId + "/" + im.run.itemId]
            return { middle: "stage", words: stageWords(), progress: im.run.state === "finishing" ? 1 : (im.run.progress || 0),
                     passBoundary: L.partTick(im.run) }
        }
        // the service's spill warning for the viewed image that waits or is about to start
        var spill = im && !(im.run && ["running", "preparing", "finishing"].indexOf(im.run.state) >= 0) && !(s.lastSummary && !s.running) ? L.spillNote(im) : ""
        if (spill !== "") return { middle: "engine", kind: "warning", words: spill, shortWords: "May run slowly" }
        if (s.lastSummary && !s.running) {
            var a = []
            if (s.lastSummary.failed > 0) a.push({ text: "Show failed" })
            a.push({ text: "Save copies…" })
            return { middle: "summary", kind: s.lastSummary.failed > 0 ? "partial" : "done", words: s.summaryWords(),
                     shortWords: s.summaryCounts(), actions: a,
                     act: s.lastSummary.failed > 0 ? ["showFailed", "copies"] : ["copies"] }
        }
        return { middle: "none" }
    }
    function statusAction(i) {
        var st = statusState(), what = st.act ? st.act[i] : ""
        var im = session.viewed
        // a service that stopped answering while the host still holds it is stopped first: the host's start() does
        // nothing while it reports ready (host/app.py Bridge.start)
        if (what === "restart") { restartAttempt = 0; engineGaveUp = false; if (hostBridge.ready) hostBridge.stop(); hostBridge.start() }
        else if (what.indexOf("retry:") === 0 && im) session.retry(im.id, what.slice(6))
        else if (what === "retryCard") service.post("/api/engine/retry", {}, null, { quiet: true })
        else if (what === "showFailed") workspace.fileTable.filter = "Failed"
        else if (what === "copies") openCopies({ ids: session.batchIds.filter(function (id) { var x = session.byId[id]; return !!x && !!x.run && x.run.state === "done" }) })
    }

    // ------------------------------------------------------------------ the engine: restarts and the window's close
    Connections {
        target: hostBridge
        function onChanged() {
            // only an engine that ended on its own is restarted, never one the app stopped (Repair, closing, quitting)
            // an engine that ended on its own, or a restart of one that ended before it was ready, is started again up
            // to three times; after the third the window stops and says so, and Restart engine is the person's
            // (v2 restarted only an engine that had been ready and reset the count when one was, so attempts 2 and 3
            // and the giving up could not happen live)
            var ended = hostBridge.crashed && !hostBridge.ready && !hostBridge.busy && !window.closingAccepted && !window.repairShown
            if (ended && (window.engineWasReady || (session.lostEngine && window.restartAttempt > 0 && !window.engineGaveUp))) {
                if (window.restartAttempt < 3) {
                    window.restartAttempt++
                    if (!session.lostEngine) session.lostSince = session.nowMs
                    session.lostEngine = true
                    hostBridge.start()
                }
                else window.engineGaveUp = true
            }
            if (hostBridge.ready) { window.restartAttempt = 0; window.engineGaveUp = false }
            window.engineWasReady = hostBridge.ready
        }
    }
    onClosing: (close) => {
        if (installationBridge.busy) { close.accepted = false; installationBridge.requestClose(); return }
        // copies being written are asked about, when no batch holds the window (the app ended with a copy half
        // written and the rest never made, with no word)
        if (!closingAccepted && !session.running && copiesInFlight > 0) {
            close.accepted = false
            confirm.title = "Copies are still being saved"
            confirm.message = Qt.binding(function () { return window.copiesLeftWords() })
            confirm.actions = [{ text: "Close anyway", kind: "danger", value: "close" }, { text: "Keep open", kind: "primary", value: "keep" }]
            confirm.focusIndex = 1
            confirm.handler = function (v) { if (v === "close") { window.closingAccepted = true; window.close() } }
            confirm.open = true
            return
        }
        if (closingAccepted || !session.running) return
        // a window brought back from the tray: the person already chose Finish in the background
        if (inTray) { close.accepted = false; hide(); return }
        close.accepted = false
        // a paused batch: Finish in the background carries it on, and the other choice
        // keeps it paused for the next start, so the prompt says so and the kept pause is the first choice
        var held = session.paused
        batchClosePrompt = true
        confirm.title = held ? "The batch is paused" : Ae.stillUpscaling(session.activeImages.length)
        // bound to the band's own finish, so the two never say different clocks while the prompt is open
        confirm.message = Qt.binding(function () {
            var done = session.batchIds.filter(function (id) { var im = session.byId[id]; return im && im.run && im.run.state === "done" }).length
            return done + " of " + session.batchIds.length + " done." + (held ? " Finish in the background carries the batch on; Close keeps it paused for the next start."
                   : (window.batchFinish.known ? " The rest finish around " + window.batchFinish.clock + "." : ""))
        })
        confirm.actions = held ? [{ text: "Keep open", kind: "secondary", value: "keep" }, { text: "Finish in the background", kind: "secondary", value: "finish" },
                                  { text: "Close", kind: "primary", value: "stop" }]   // three labels fit the prompt (DRAWN-dialog-fit)
                               : [{ text: "Keep open", kind: "secondary", value: "keep" }, { text: "Stop and close", kind: "danger", value: "stop" },
                                  { text: "Finish in the background", kind: "primary", value: "finish" }]
        confirm.focusIndex = 2
        confirm.handler = function (v) {
            batchClosePrompt = false
            if (v === "keep") return
            // Finish in the background on a paused batch: the service carries the batch on before it answers, so the batch
            // stays running here until the jobs answer after it shows the images queued again (Session.resuming)
            var resumes = v === "finish" && held
            if (resumes) session.resumeAsked()
            service.post("/api/lifecycle/close", { choice: v }, function () {
                if (resumes) session.resumeAnswered()
                // Finish in the background: the engine ends with this process, so the window
                // hides and the application stays open until the batch ends, with the tray icon and its progress
                // where Windows has a notification area (v1 closed the window, which ended the batch with it)
                if (v === "finish" && typeof trayBridge !== "undefined" && trayBridge) {
                    trayBridge.hold(true)
                    trayBridge.show(trayText())
                    window.inTray = true
                    window.hide()
                } else { window.closingAccepted = true; window.close() }
            }, { timeoutMs: 5000 })
        }
        confirm.open = true
    }
    // ------------------------------------------------------------------ the tray while a batch finishes in the background
    property bool inTray: false
    property bool batchClosePrompt: false
    // the window back from the tray (its menu, or the app opened again: host/app.py activate shows the window): the tray
    // goes, and the service hears that the window is back, so it keeps the engine warm and drops the close choice
    // (POST /api/lifecycle/reopen)
    function backFromTray() {
        if (!inTray) return
        inTray = false
        if (typeof trayBridge !== "undefined" && trayBridge) { trayBridge.hide(); trayBridge.hold(false) }
        service.post("/api/lifecycle/reopen", {}, function () {}, { quiet: true })
    }
    onVisibleChanged: if (visible && inTray) backFromTray()
    function trayText() {
        var done = session.batchIds.filter(function (id) { var im = session.byId[id]; return im && im.run && im.run.state === "done" }).length
        var f = batchFinish
        return "Artegra Enhancer: " + done + " of " + session.batchIds.length + " done" + (f.known && session.running ? ", " + f.left + " left, done around " + f.clock : "")
    }
    Timer { interval: 2000; repeat: true; running: window.inTray; onTriggered: trayBridge.setText(window.trayText()) }
    Connections {
        target: typeof trayBridge !== "undefined" ? trayBridge : null
        function onOpenRequested() { window.backFromTray(); window.show(); window.raise(); window.requestActivate() }
        function onQuitRequested() { window.leaveTray() }
    }
    function leaveTray() { trayBridge.hide(); trayBridge.hold(false); window.inTray = false; window.closingAccepted = true; window.close(); Qt.callLater(Qt.quit) }
    // the batch ended while the window was hidden: the service has sent its notification; the app closes, which frees
    // the graphics cards. The end is the service's as well as the window's: the batch reads as ended
    // here, and the service no longer says a batch runs in the background (/health lifecycle.in_background, cleared when
    // the batch ends there, before its last image reads done: service/runner.py _end_batch_first), each read again as
    // the answers come. A service that says neither way (a recording) leaves it to the window's read, as before; one
    // that keeps saying so with nothing running here is believed for up to 60 s.
    property real trayIdleSince: 0
    function serviceInBackground() {
        var lc = session.health ? session.health.lifecycle : null
        return !!lc && lc.in_background === true
    }
    function maybeLeaveTray() {
        if (!window.inTray || session.running) { trayIdleSince = 0; return }
        if (trayIdleSince === 0) trayIdleSince = Date.now()
        if (!serviceInBackground() || Date.now() - trayIdleSince > 60000) window.leaveTray()
    }
    Connections { target: session; function onRunningChanged() { window.maybeLeaveTray() } function onHealthChanged() { window.maybeLeaveTray() } }
    // the close prompt dismisses itself if the batch ends meanwhile
    Connections { target: session; function onRunningChanged() { if (!session.running && confirm.open && window.batchClosePrompt) { window.batchClosePrompt = false; confirm.close() } } }
    // The uninstaller asked the app to close: stop and close without a prompt (host/app.py, run_record).
    function quitForUninstall() {
        window.closingAccepted = true
        if (installationBridge.busy) installationBridge.requestClose()
        else window.close()
    }
    Connections { target: installationBridge; function onCloseReady() { window.closingAccepted = true; window.close() } }

    // ------------------------------------------------------------------ Activity, its own window
    Window {
        id: activityWindow
        objectName: "activityWindow"
        title: "Activity – " + hostBridge.displayName
        width: 720            // px: Activity's own window, first opened at this size
        height: 520           // px: Activity's own window
        color: Ae.panel
        visible: false
        AeActivityWindow {
            anchors.fill: parent
            entries: session.activity
            onCopyRequested: workspaceBridge.copyText(session.activity.map(function (e) { return e.time + "  " + e.text }).join("\n"))
        }
    }

    // ------------------------------------------------------------------ demo fixtures and captures
    Component.onCompleted: {
        if (fixture) {
            if (fixture.platform && fixture.platform.system_colours) Ae.systemColours = fixture.platform.system_colours
            session.loadFixture(fixture)
        } else session.chosenVersions = prefs.value("chosenVersions", {}) || {}
        // an upgrade keeps the v5 tab's remembered choices as the settings new images take (the preferences file, once)
        if (prefs.value("newImages", null) === null) {
            var old = prefs.legacy("CreativeUpscalerTab", "settings")
            if (old) {
                try {
                    var o = JSON.parse(old)
                    prefs.setValue("newImages", { mode: o.mode === "fast" ? "fast" : "standard", look: o.preset || "Default", custom: !!o.custom,
                                                  creativity: o.creativity, resemblance: o.resemblance, restoration: o.restoration,
                                                  scale: o.scale || 2, protect: o.protect, outputFormat: o.outputFormat || "png8" })
                } catch (e) { session.log("warning", "The earlier version's remembered settings could not be read.", String(e)) }
            }
        }
        var rm = prefs.value("reduceMotion", "windows")
        if (rm === "on") Ae.reduceMotion = true
        else if (rm === "off") Ae.reduceMotion = false
        if (whatsNewWanted) whatsNew.open = true
        sayOutputNotice()
    }
    // Setup or Repair moved an output folder that could not be used (host/installation.py OUTPUT_MOVED, its
    // output-moved.json): said once, when the window next opens, and after a setup run
    function sayOutputNotice() {
        if (fixture || typeof hostBridge === "undefined" || !hostBridge) return
        var said = hostBridge.takeOutputNotice()
        if (said !== "") toast(said, "", -1)
    }
    Connections { target: installationBridge; function onCompleted() { window.sayOutputNotice() } }
    property string sceneRequest: ""
    property int sceneReportAsk: 0
    property string sceneReport: ""
    readonly property bool sceneMoving: upscaleDialog.moving || copiesDialog.moving || prefsDialog.moving || updateDialog.moving || aboutDialog.moving
                                        || menus.moving || workspace.panel.swapping      // v5: the menu fade and the panel's cross-fade
                                        || savePresetDialog.moving || managePresets.moving || guideDialog.moving
                                        || toastItem.opacity > 0 && toastItem.opacity < 1
    onSceneRequestChanged: { try { applyScene(JSON.parse(sceneRequest)) } catch (e) { console.warn("scene: " + e) } }
    onSceneReportAskChanged: sceneReport = JSON.stringify(zoneReport())
    function applyScene(sc) {
        if (sc.reset) {
            menus.close(); upscaleDialog.open = false; copiesDialog.open = false; prefsDialog.open = false; updateDialog.open = false
            aboutDialog.open = false; supportDialog.open = false; confirm.open = false; whatsNew.open = false; repairShown = false
            toastItem.shown = false
            activityWindow.visible = false
            return
        }
        if (sc.activity) { activityWindow.visible = true }
        if (sc.tableShown !== undefined) workspace.tableShown = sc.tableShown
        if (sc.tableShare !== undefined) workspace.tableShare = sc.tableShare      // the table dragged taller, as a person can
        if (sc.viewMode) workspace.canvas.viewMode = sc.viewMode
        if (sc.zoom !== undefined) { workspace.canvas.zoom = sc.zoom; if (sc.cx !== undefined) { workspace.canvas.cx = sc.cx; workspace.canvas.cy = sc.cy } }
        if (sc.beforeOn !== undefined) workspace.canvas.beforeOn = sc.beforeOn
        if (sc.protectTint !== undefined) workspace.canvas.protectTint = sc.protectTint
        if (sc.regionFailed) workspace.canvas.regionFailed = true
        if (sc.panelView) workspace.panel.view = sc.panelView
        if (sc.protect) workspace.panel.openProtect()
        if (sc.fold) workspace.panel.foldOpen = true
        if (sc.panelsHidden !== undefined) workspace.panelsHidden = sc.panelsHidden
        if (sc.filter) workspace.fileTable.filter = sc.filter
        if (sc.toast) toast(sc.toast, sc.toastAction || "", -1)
        if (sc.dialog === "upscale") openUpscale(null)
        else if (sc.dialog === "copies") { session.checkOnly(function (x) { return x.versions && x.versions.length > 0 }); openCopies() }
        else if (sc.dialog === "prefs") openPrefsPage(sc.page || "General")
        else if (sc.dialog === "update") updateDialog.open = true
        else if (sc.dialog === "about") aboutDialog.open = true
        else if (sc.dialog === "support") supportDialog.open = true
        else if (sc.dialog === "stop") askStopBatch()
        else if (sc.dialog === "uninstall") { confirm.open = false; askUninstall() }
        else if (sc.dialog === "close") window.close()
        else if (sc.dialog === "whatsNew") whatsNew.open = true
        else if (sc.dialog === "repair") repairShown = true
        if (sc.updateCheck) checkForUpdates()
        // menus are opened by the capture's own clicks on their triggers (host/capture.py "input"), never from here
        if (sc.focus === "canvas") { Ae.noteKeyboard(); workspace.canvas.forceActiveFocus(Qt.TabFocusReason) }
        if (sc.focus === "row") { Ae.noteKeyboard(); var it = workspace.fileTable.table.view.itemAtIndex(sc.row || 0); if (it) it.forceActiveFocus(Qt.TabFocusReason) }
        if (sc.notice) toast(sc.notice, "", -1)
    }
    // where a control is, for the capture's real input (a click on the row's "⋯", a right-click on a row, a hover):
    // host/capture.py asks by name and clicks the middle of the answer, so a state is reached through its trigger
    property string targetAsk: ""
    property string targetAnswer: ""
    onTargetAskChanged: { var r = targetRect(targetAsk.replace(/#\d+$/, "")); targetAnswer = JSON.stringify(r) }
    function targetItem(name) {
        var m = String(name).match(/^([A-Za-z_]+)(?::(\d+))?$/)
        if (!m) return null
        var k = m[1], n = m[2] !== undefined ? Number(m[2]) : 0
        var tv = workspace.fileTable.table.view
        if (k === "row" || k === "rowMore") {
            tv.positionViewAtIndex(n, ListView.Contain)
            var it = tv.itemAtIndex(n)
            return it ? (k === "row" ? it : it.moreButton) : null
        }
        if (k === "batchMenu") return workspace.panel.costBand.menuButton
        if (k === "statusMore") return workspace.statusRow.moreButton
        if (k === "viewMenu") return workspace.statusRow.viewMenuButton
        if (k === "zoomMenu") return workspace.statusRow.zoomButton
        if (k === "addMenu") return workspace.statusRow.addButton
        if (k === "menuTitle") return menuBar.titleItem(n)
        if (k === "modeMenu") return workspace.panel.modeMenuTrigger
        if (k === "look") return workspace.panel.lookTrigger
        if (k === "commit") return workspace.panel.commitBand
        if (k === "canvas") return workspace.canvas
        if (k === "pane") return workspace.canvas.paneItem(n)
        if (k === "helpButton") return header.helpTrigger
        if (k === "activity") return activityWindow.contentItem
        return findNamed(window.contentItem, k, n)
    }
    // the n-th visible item with this objectName (a mode row, the status row's Compare button, a column header)
    function findNamed(root, name, n) {
        var found = []
        function walk(it) {
            if (!it || found.length > n) return
            if (it.objectName === name && it.visible) found.push(it)
            var kids = it.children || []
            for (var i = 0; i < kids.length; ++i) walk(kids[i])
        }
        walk(root)
        return found.length > n ? found[n] : null
    }
    function targetRect(name) {
        // an item of the open menu: its row's box (menuItem:N, N counting separators)
        var mi = String(name).match(/^(menuItem|submenuItem):(\d+)$/)
        if (mi && menus.open) {
            var mm = mi[1] === "menuItem" ? menus.menu : menus.submenu
            var list = mi[1] === "menuItem" ? menus.items : menus.subItems
            var y = 4
            for (var k = 0; k < Number(mi[2]) && k < list.length; ++k) y += list[k].separator ? 9 : (list[k].heading ? Ae.hMenuHeading : Ae.hMenuItem)
            var mp = mm.mapToItem(null, 4, y)
            return [mp.x, mp.y, mm.width - 8, Ae.hMenuItem]
        }
        // a cell of the panel's Look (lookCell:N), in its rows form, as a person clicks it
        var lkm = String(name).match(/^lookCell:(\d+)$/)
        if (lkm) {
            var lk = workspace.panel.lookTrigger
            if (!lk || !lk.visible || lk.selectForm) return null
            bringIntoView(lk)
            var li = Number(lkm[1]), lp = lk.mapToItem(null, lk.cellX(li), lk.rowH + lk.cellY(li))
            return [lp.x, lp.y, lk.cellW(li), lk.cellH]
        }
        // a cell of the panel's Scale (scaleCell:N), as a person clicks it
        var scm = String(name).match(/^scaleCell:(\d+)$/)
        if (scm) {
            var seg = workspace.panel.scaleControl
            if (!seg || !seg.visible) return null
            bringIntoView(seg)
            var ci = Number(scm[1]), cp = seg.mapToItem(null, seg.cellX(ci), seg.rowH)
            return [cp.x, cp.y, seg.cellW(ci), Ae.hControl]
        }
        var it = targetItem(name)
        if (!it || !it.visible) return null
        bringIntoView(it)
        var p = it.mapToItem(null, 0, 0)
        return [p.x, p.y, it.width, it.height]
    }
    // a control inside a scrolled area (the panel's settings at 800 px high) is scrolled into view first, as the
    // wheel would; a list's rows are positioned by the list itself (row:N)
    function bringIntoView(it) {
        for (var f = it.parent; f; f = f.parent) {
            if (f.contentY === undefined || f.contentItem === undefined || f.flickableDirection === undefined) continue
            var y = it.mapToItem(f.contentItem, 0, 0).y
            var room = f.height - f.topMargin - f.bottomMargin
            var y0 = f.contentY
            if (y < f.contentY) f.contentY = Math.max(0, y - Ae.sp8)
            else if (y + it.height > f.contentY + room) f.contentY = Math.min(Math.max(0, f.contentHeight - room), y + it.height - room + Ae.sp8)
            if (f.contentY !== y0) workspace.panel.noteScroll(f)
            return
        }
    }
    // the panel's controls and record rows with their tops, for G6 (no control moves because of a run state). Each is
    // keyed by what it is (its objectName, or for a record row its label), never by its words, which hold times and
    // counts (v2 paired controls by a name that held the time)
    function panelControls() {
        var out = []
        function walk(it) {
            if (!it || !it.visible) return
            var named = String(it.objectName || "")
            if (it !== workspace.panel && (it.activeFocusOnTab || named === "recordRow" || named.indexOf("panel_") === 0)) {
                var p = it.mapToItem(null, 0, 0)
                var key = named === "recordRow" ? "recordRow:" + it.label : (named !== "" ? named : "unnamed:" + String(it.a11yName || it.label || it.text || "").replace(/[\d:,.]+/g, "#"))
                out.push([Math.round(p.y * 10) / 10, Math.round(it.height * 10) / 10, key])
            }
            var kids = it.children || []
            for (var i = 0; i < kids.length; ++i) walk(kids[i])
        }
        walk(workspace.panel)
        return out
    }
    // every visible text that is cut (elided, truncated, or cut at word boundaries by its owner) or drawn past its own
    // box, for the capture's text-fit gate. A file name cut between words
    // with the whole name in its tooltip is kind "name", the one cut the direction allows; anything else fails.
    function textScan() {
        var out = [], W = window.width, H = window.height
        function hidden(it) {
            var p = it.mapToItem(null, 0, 0)
            if (p.x >= W || p.y >= H || p.x + it.width <= 0 || p.y + it.height <= 0) return true
            for (var a = it.parent; a; a = a.parent) {
                if (!a.clip) continue
                var q = it.mapToItem(a, 0, 0)
                if (q.x >= a.width || q.y >= a.height || q.x + it.width <= 0 || q.y + it.height <= 0) return true
            }
            return false
        }
        function walk(it) {
            if (!it || !it.visible || it.opacity < 0.01) return
            if (it.truncated !== undefined && typeof it.text === "string" && it.text !== "" && it.width > 0 && !hidden(it)) {
                var cut = it.truncated === true || it.shortened === true
                var overX = !cut && it.wrapMode === Text.NoWrap && it.elide === Text.ElideNone && it.implicitWidth > it.width + 1
                var overY = !cut && it.wrapMode !== Text.NoWrap && it.contentHeight > it.height + 1
                if (cut || overX || overY) {
                    var isName = it.elide === Text.ElideMiddle || it.shortened === true
                    var p = it.mapToItem(null, 0, 0)
                    var rec = { text: String(it.text).slice(0, 140), kind: isName ? "name" : (cut ? "cut" : (overX ? "overflowX" : "overflowY")),
                               box: [Math.round(p.x), Math.round(p.y), Math.round(it.width), Math.round(it.height)],
                               implicitWidth: Math.round(it.implicitWidth * 10) / 10, contentHeight: Math.round(it.contentHeight) }
                    // a name its owner cut: the room it had and the whole name
                    if (it.cutRoom !== undefined && it.cutRoom >= 0) { rec.room = Math.round(it.cutRoom * 10) / 10; rec.whole = String(it.wholeText || ""); rec.rule = String(it.cutRule || "") }
                    out.push(rec)
                }
            }
            var kids = it.children || []
            for (var i = 0; i < kids.length; ++i) walk(kids[i])
        }
        walk(window.contentItem)
        return out
    }
    // every picture pane the canvas draws, for the pane check
    function paneScan() {
        var out = []
        function walk(it) {
            if (!it || !it.visible) return
            if (it.objectName === "picturePane" && it.paneReport) { out.push(it.paneReport()); return }
            var kids = it.children || []
            for (var i = 0; i < kids.length; ++i) walk(kids[i])
        }
        walk(workspace.canvas)
        return out
    }
    function rectOf(item) {
        if (!item || !item.visible) return null
        var p = item.mapToItem(null, 0, 0)
        return [Math.round(p.x * 100) / 100, Math.round(p.y * 100) / 100, Math.round(item.width * 100) / 100, Math.round(item.height * 100) / 100]
    }
    // the open dialog's focused control and whether its resting cue (the focus ring) is drawn
    function dialogDefaultReport() {
        if (!dialogOpen) return null
        var f = window.activeFocusItem
        if (!f) return null
        var ring = null
        var kids = f.children || []
        for (var i = 0; i < kids.length; ++i) if (String(kids[i].objectName) === "focusRing") ring = kids[i]
        return { name: String(f.text || f.a11yName || f.objectName || ""), rect: rectOf(f), ringShown: !!(ring && ring.visible), kbFocus: !!f.kbFocus }
    }
    // every open float that holds a dialog's content (objectName "dialogFrame": the wide dialogs, the confirmations, the
    // repair and setup cards), each visible control and text inside it with the part of it a person can see and what cut
    // it: "scroll" (a scrolling area's edge), "clip" (any other clipping box), for the dialog-fit gate (below the floor
    // the Upscale dialog, Preferences and Save copies ran off the window, and no gate saw it)
    function floatFit() {
        var out = []
        function isScroll(a) { return a.contentY !== undefined && a.contentItem !== undefined && a.flickableDirection !== undefined }
        function r1(v) { return Math.round(v * 10) / 10 }
        function frames(it, acc) {
            if (!it || !it.visible || it.opacity < 0.01) return
            if (it.objectName === "dialogFrame") { acc.push(it); return }
            var k = it.children || []
            for (var i = 0; i < k.length; ++i) frames(k[i], acc)
        }
        var list = []
        frames(window.contentItem, list)
        list.forEach(function (fr) {
            var fp = fr.mapToItem(null, 0, 0)
            var items = []
            function walk(it) {
                if (!it || !it.visible || it.opacity < 0.01) return
                var isText = it.truncated !== undefined && typeof it.text === "string" && it.text !== ""
                var isCtl = it.activeFocusOnTab === true && it.width > 0 && it.height > 0
                if (it !== fr && (isText || isCtl)) {
                    var p = it.mapToItem(null, 0, 0), x0 = p.x, w0 = it.width, h0 = it.height
                    if (isText && !isCtl) {
                        // a text's drawn words, not its box (a full-width line with a few words)
                        var cw = Math.min(it.width > 0 ? it.width : it.implicitWidth, it.contentWidth)
                        x0 = it.horizontalAlignment === Text.AlignRight ? p.x + it.width - cw : (it.horizontalAlignment === Text.AlignHCenter ? p.x + (it.width - cw) / 2 : p.x)
                        w0 = cw
                        h0 = Math.min(it.height > 0 ? it.height : it.implicitHeight, Math.max(it.contentHeight, 1))
                    }
                    var whole = [x0, p.y, w0, h0], vis = whole.slice(), cut = ""
                    // every clipping box up to the window, the scrolling area that holds a card included (setup)
                    for (var a = it.parent; a; a = a.parent) {
                        if (!a.clip) continue
                        var ap = a.mapToItem(null, 0, 0)
                        var x1 = Math.max(vis[0], ap.x), y1 = Math.max(vis[1], ap.y)
                        var x2 = Math.min(vis[0] + vis[2], ap.x + a.width), y2 = Math.min(vis[1] + vis[3], ap.y + a.height)
                        var nw = Math.max(0, x2 - x1), nh = Math.max(0, y2 - y1)
                        if (nw < vis[2] - 0.5 || nh < vis[3] - 0.5) cut = isScroll(a) ? (cut === "" ? "scroll" : cut) : "clip"
                        vis = [x1, y1, nw, nh]
                        if (nw <= 0.5 || nh <= 0.5) break
                    }
                    if (vis[2] > 0.5 && vis[3] > 0.5)
                        items.push({ name: String(isText ? it.text : (it.a11yName || it.text || it.label || it.objectName || "")).slice(0, 160),
                                     text: isText, rect: vis.map(r1), whole: whole.map(r1), cut: cut })
                }
                var kids = it.children || []
                for (var i = 0; i < kids.length; ++i) walk(kids[i])
            }
            walk(fr)
            out.push({ name: String((fr.parent && fr.parent.title !== undefined ? fr.parent.title : fr.frameName) || ""), frame: [r1(fp.x), r1(fp.y), r1(fr.width), r1(fr.height)], items: items })
        })
        return out
    }
    // the control whose tooltip is drawn, and whether that control is drawn itself (the Look's hint stayed over the
    // status row after its menu had closed)
    function tipReport() {
        // every control whose tooltip is up, not only the last one (two can be up at once: a stale one and a new one)
        var out = []
        function walk(it) {
            if (!it) return
            if (it.tipShown === true && it.tipText !== undefined)
                out.push({ name: String(it.a11yName || it.text || it.objectName || ""), tip: String(it.tipText || "").slice(0, 160), visible: !!it.visible,
                           inMenu: it.keyboardLit !== undefined, menuOpen: menus.open, rect: rectOf(it) })
            var kids = it.children || []
            for (var i = 0; i < kids.length; ++i) walk(kids[i])
        }
        walk(window.contentItem)
        return out
    }
    // what each image's request carries (the one the job, the queue's settings and
    // the estimate send), and every halo word the window draws: the panel's switches, the Mode title's note, the table's
    // and the queue's rows, the Upscale dialog's line, the band's tooltip, the Save as preset sentence, the record
    function haloReport() {
        var reqOf = function (im) { return session.requestOf(im) }
        var sw = ["panel_halo", "panel_haloSettings"].map(function (n) {
            var it = findNamed(window.contentItem, n, 0)
            if (!it || !it.visible) return null
            var p = it.mapToItem(null, 0, 0)
            return { name: n, chosen: !!it.chosen, mixed: !!it.mixed, disabled: !!it.disabled, sentence: String(it.shownSentence || ""),
                     tip: String(it.tipText || ""), y: Math.round(p.y * 10) / 10, h: Math.round(it.height * 10) / 10 }   // px: the report's tenths
        }).filter(function (x) { return x !== null })
        var title = findNamed(window.contentItem, "panel_modeTitle", 0)
        var well = upscaleDialog.open ? findNamed(window.contentItem, "upscale_halo", 0) : null
        var wellLine = upscaleDialog.open ? findNamed(window.contentItem, "upscale_haloLine", 0) : null
        return { advertised: !!session.haloAdvertised,
                 requests: session.images.map(function (im) { var r = reqOf(im); return { id: im.id, halo: !!r.halo_reduction, stored: !!im.settings.haloReduction, scale: im.settings.scale } }),
                 scope: session.scope.map(function (im) { return im.id }),
                 ready: session.readyChecked.map(function (im) { return im.id }),
                 viewed: session.viewedId || "",
                 switches: sw,
                 modeNote: title && title.visible ? String(title.note || "") : "",
                 settingsNote: workspace.panel.haloNote !== undefined ? String(workspace.panel.haloNote || "") : "",
                 dialogLine: well && well.visible ? String(well.value || "") : "",
                 dialogSentence: wellLine && wellLine.visible ? String(wellLine.text || "") : "",
                 presetWords: savePresetDialog.open && savePresetDialog.st ? window.presetWords(savePresetDialog.st, false, session.viewed) : "",
                 rows: workspace.fileTable.visible ? workspace.fileTable.entries.map(function (e) { var r = workspace.fileTable.rowOf(e); return { id: e.id, kind: e.kind, status: r.status, halo: String(r.halo || "") } }) : [],
                 queue: upscaleDialog.open ? upscaleDialog.queue.map(function (im) { return { id: im.id, halo: upscaleDialog.haloWord ? String(upscaleDialog.haloWord(im)) : "" } }) : [] }
    }
    function zoneReport() {
        var cv = workspace.canvas
        var pic = null
        if (cv.visible && session.viewed) {
            var s = cv.shownZoom / cv.dpr, w = cv.vw * s, h = cv.vh * s
            var pw = cv.viewMode === "side" && cv.hasResult ? cv.paneW : cv.width
            pic = [Math.round((pw - Math.min(w, pw)) / 2), Ae.hMenuBar + Ae.hBand + Math.round((cv.height - Math.min(h, cv.height)) / 2), Math.round(Math.min(w, pw)), Math.round(Math.min(h, cv.height))]
        }
        var area = window.width * window.height
        return { window: [window.width, window.height], menuBar: rectOf(menuBar), header: rectOf(header), canvas: rectOf(workspace.canvas),
                 statusRow: rectOf(workspace.statusRow), table: workspace.fileTable.visible ? rectOf(workspace.fileTable) : null,
                 panel: rectOf(workspace.panel), picture: pic, pictureShare: pic ? Math.round(pic[2] * pic[3] / area * 1000) / 10 : 0,
                 statusForm: workspace.statusRow.form, tableForm: workspace.fileTable.table.list ? "list" : (workspace.fileTable.table.compact ? "compact" : "full"),
                 importPage: workspace.importPage, dialogOpen: dialogOpen, menusOpen: menus.open, menu: menus.report(), title: window.title,
                 statusStep: workspace.statusRow.step, statusLastResort: workspace.statusRow.lastResort, statusMiddleWidth: workspace.statusRow.middleWidth,
                 count: countWords(), cost: costState(), status: statusState().words || "", scope: session.scope.length,
                 scopeNote: scopeNote(), commitText: workspace.panel.commitBand.text + (workspace.panel.commitBand.disabled ? " (disabled)" : ""),
                 costShown: workspace.panel.costBand.shownLine1 + (workspace.panel.costBand.shownLine2 !== "" ? " / " + workspace.panel.costBand.shownLine2 : ""),
                 estimate: session.estimate, batchEta: batchEtaS(), panelView: workspace.panel.shownView, panelControls: panelControls(),
                 viewMode: workspace.canvas.viewMode, fit: workspace.canvas.zoom === 0, rows: workspace.fileTable.entries.length,
                 cut: textScan(), panes: paneScan(), panelValues: workspace.panel.valuesReport ? workspace.panel.valuesReport() : null,
                 // what the mode rows and the scale line said, for the panel-facts gate
                 modeRows: ["standard", "fast", "turbo"].map(function (m) {
                     var r = findNamed(window.contentItem, "modeRow_" + m, 0)
                     return r ? { mode: m, time: r.time, line: r.shownLine, disabled: !!r.disabled, busy: !!r.busy, dimmed: !!r.dimmed } : null
                 }).filter(function (x) { return x !== null }),
                 scaleLine: workspace.panel.scaleLine.visible ? workspace.panel.scaleLine.text : null,
                 hasImages: session.hasImages,
                 // what the time gate recomputes against: the clock, the cards' states, every
                 // table row's drawn Time cell and status, the band's tooltip, the dialog's time words, the status counts
                 clockMs: session.nowMs, clock24: session.clock24,
                 workers: session.workers.map(function (w) { return { gpu: w.gpu, state: w.state, job: w.job_id || null, item: w.item_id || null } }),
                 // v5: each row's drawn time, its check and its sentence, for the clock and truth gates
                 tableRows: workspace.fileTable.visible ? workspace.fileTable.entries.map(function (e, i) { var r = workspace.fileTable.rowOf(e); return { id: e.id, kind: e.kind, name: r.name, time: r.time, timeDrawn: workspace.fileTable.table.drawnTime(i), status: r.status, statusWord: r.statusWord || "", statusSentence: r.statusSentence || "", checked: !!r.checked, progress: r.progress || 0, tick: r.passBoundary !== undefined ? r.passBoundary : -1, measure: r.measure || "" } }) : [],
                 // v6: every open dialog's controls and what cut them; the drawn tooltip's
                 // owner; the Upscale dialog's rows with each image's folder and its result name; Save copies' folder
                 // and the results it copies; the status row's bar and its tick
                 dialogFit: floatFit(),
                 navBox: rectOf(findNamed(window.contentItem, "navigatorBox", 0)),
                 tipsShown: tipReport(),
                 queueRows: upscaleDialog.open ? upscaleDialog.queue.map(function (im, i) { return { id: im.id, path: String(im.path || ""), mode: im.settings.mode, scale: im.settings.scale, result: upscaleDialog.names[i] || "", time: upscaleDialog.rowTime(im), dest: String(session.destinationOf(im, outputFolder, draftsOn, upscaleDialog.beside)) } }) : [],
                 saveToValue: upscaleDialog.open ? String(upscaleDialog.beside ? "beside" : upscaleDialog.folder) : "",
                 draftsOn: draftsOn, besideDefault: besideDefault, outputFolder: outputFolder,
                 copies: copiesDialog.open ? { folder: copiesDialog.folder, beside: copiesDialog.beside, results: copiesDialog.results.map(function (r) { return String(r.v.output || "") }) } : null,
                 statusBar: (function () { var st = statusState(); return st.middle === "stage" ? { words: st.words || "", progress: st.progress || 0, tick: st.passBoundary !== undefined ? st.passBoundary : -1 } : null })(),
                 viewedId: session.viewedId || "",
                 // the panel's body and what last changed it, for the clip gate
                 panelBody: workspace.panel.bodyReport(), panelChange: workspace.panel.lastChange,
                 recordRows: workspace.panel.shownView === "record" ? workspace.panel.recordRows().map(function (r) { return { label: r.label, value: r.value !== undefined ? String(r.value) : (r.list ? r.list.join(", ") : "") } }) : [],
                 statusCounts: workspace.fileTable.counts(),
                 costTip: costState().tip || "", commitTip: workspace.panel.commitBand.disabled ? workspace.panel.commitBand.disabledReason : "",
                 dialogTime: upscaleDialog.open ? dialogTimeWords() : "",
                 saveToLine: upscaleDialog.open && upscaleDialog.saveToLine !== undefined ? upscaleDialog.saveToLine : "",
                 dialogDefault: dialogDefaultReport(),
                 tipShown: Ae.shownTipOwner !== null,
                 modeRowRects: ["standard", "fast", "turbo"].map(function (m) {
                     var r = findNamed(window.contentItem, "modeRow_" + m, 0)
                     return r && r.visible ? { mode: m, rect: rectOf(r), nameBottom: Math.round((r.mapToItem(null, 0, 0).y + 30 - (r.lift || 0)) * 10) / 10 } : null
                 }).filter(function (x) { return x !== null }),
                 costBandTop: rectOf(workspace.panel.costBand) ? rectOf(workspace.panel.costBand)[1] : null,
                 // every place Halo Reduction (beta) is said, beside the request each
                 // image would send, for the halo gates
                 halo: haloReport(),
                 panelForm: { shortForm: !!workspace.panel.shortForm, rowsShown: workspace.panel.rowsShown !== undefined ? workspace.panel.rowsShown : 0 },
                 // The import page's engine line, and the small-card sentences the band's tooltip holds
                 engineLine: workspace.importPage ? importEngineLine() : "",
                 formatsLine: workspace.importPage ? (function () { var t = findNamed(window.contentItem, "importTarget", 0); return t ? String(t.formatsLine) : "" })() : "",
                 cardNotes: smallCardNotes(session.running ? session.activeImages : session.readyChecked),
                 menuItems: menus.open ? menus.items.map(function (i) { return i.separator ? "-" : (i.text || "") + (i.key ? " [" + i.key + "]" : "") + (i.disabled ? " (disabled: " + (i.reason || "") + ")" : "") }) : [] }
    }
}
