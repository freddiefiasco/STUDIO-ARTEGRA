import QtQuick
import "../../ui/qml/ae"

Board {
    title: "Floats: menu bar, menu and menu items, tooltip, toast, dialog over its scrim"
    Column {
        spacing: 40
        Column {
            spacing: 12
            AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "Menu bar" }
            AeText { objectName: "boardLabel"; role: "meta"; text: "32 tall, the panel tone. Rest, a hovered title, the open menu's title, keyboard focus on a title (Alt or F10), a pressed title." }
            Row {
                spacing: 24
                Repeater {
                    model: [{ label: "Rest" }, { label: "Hover, Edit", hover: 1 }, { label: "Open, View", open: 2 }, { label: "Keyboard focus, File", focus: 0 }, { label: "Pressed, Help", pressed: 3 }]
                    Column {
                        required property var modelData
                        property string cellId: "Menu bar / " + modelData.label
                        spacing: 8
                        AeText { objectName: "boardLabel"; role: "meta"; text: parent.modelData.label }
                        AeMenuBar {
                            width: 300
                            hoverIndex: parent.modelData.hover !== undefined ? parent.modelData.hover : -1
                            openIndex: parent.modelData.open !== undefined ? parent.modelData.open : -1
                            focusIndex: parent.modelData.focus !== undefined ? parent.modelData.focus : -1
                            pressedIndex: parent.modelData.pressed !== undefined ? parent.modelData.pressed : -1
                        }
                    }
                }
            }
        }
        StateGrid {
            title: "Menu item"
            note: "32 tall in a 4 px inset, the key at the right in 12 px text3. The pointer's highlight is a floatHover body; under the keyboard the item also draws the 2 px inset ring, so where the keyboard is never rests on a tone step alone (floatHover on float is 1.15:1). Chosen = on (a tick). A disabled item still lights when the keyboard is on it, as Windows' own menus do, and its reason sits beside the menu."
            component: Component { AeMenuItem {} }
            states: Ae.stateNames.concat(["disabledFocus"])
            ground: Ae.float
            cellW: 600
            cellH: 92
            variants: [
                { label: "Command with key", props: { text: "Add images…", key: "Ctrl+O", width: 248 }, reason: "Images can't be added while the Protect workspace is open.",
                  perState: { focus: { forceFocus: false, highlighted: true, keyboardLit: true }, disabledFocus: { forceFocus: false, highlighted: true, keyboardLit: true }, chosen: { text: "Show table", key: "Ctrl+L", checkable: true } },
                  notUsed: { busy: "a command acts at once; its progress shows where its result shows.", error: "as busy." } },
                { label: "Danger (Remove)", props: { text: "Remove", key: "Delete", danger: true, width: 248 }, reason: "Running images can't be removed. Stop them first.",
                  perState: { focus: { forceFocus: false, highlighted: true, keyboardLit: true }, disabledFocus: { forceFocus: false, highlighted: true, keyboardLit: true } }, notUsed: { chosen: "Remove has no on state.", busy: "as above.", error: "as above." } },
                { label: "Submenu", props: { text: "Recent folders", submenu: true, width: 248 }, reason: "No folders yet.",
                  perState: { focus: { forceFocus: false, highlighted: true, keyboardLit: true }, disabledFocus: { forceFocus: false, highlighted: true, keyboardLit: true } }, notUsed: { chosen: "a submenu has no on state.", busy: "as above.", error: "as above." } }
            ]
        }
        Row {
            spacing: 48
            Column {
                spacing: 12
                property string cellId: "Menu / File"
                AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "Menu (File), the keyboard on Save copies…, which is unavailable" }
                // the reason sits beside the menu: the column keeps its room, so it never covers the next menu
                Item {
                width: fileMenu.width + Ae.sp8 + Ae.tooltipMaxWidth + Ae.sp16
                height: fileMenu.height
                AeMenu {
                    id: fileMenu
                    keyboard: true
                    highlighted: 3
                    model: [{ text: "Add images…", key: "Ctrl+O" }, { text: "Add a folder…", key: "Ctrl+Shift+O" }, { text: "Recent folders", submenu: true },
                            { text: "Save copies…", key: "Ctrl+Shift+S", disabled: true, reason: "Check finished results to save copies of them." },
                            { separator: true }, { text: "Preferences…", key: "Ctrl+," }, { separator: true }, { text: "Exit" }]
                }
                }
            }
            Column {
                spacing: 12
                property string cellId: "Menu / row menu"
                AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "Row menu (right-click or the row's more button), pointer on Remove" }
                AeMenu {
                    highlighted: 8
                    keyboard: false
                    model: [{ text: "Show file" }, { text: "Compare versions" }, { text: "Use these settings for checked images" }, { text: "Upscale again…" },
                            { text: "Upscale again in Redux" }, { separator: true }, { text: "Save copies…" }, { text: "Copy file name" }, { text: "Remove", key: "Delete", danger: true }]
                }
            }
            Column {
                spacing: 12
                property string cellId: "Menu / Help"
                AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "Menu (Help), the pointer on Check for updates…" }
                AeMenu {
                    highlighted: 7
                    keyboard: false
                    model: [{ text: "Quick guide" }, { text: "Keyboard shortcuts", key: "Ctrl+/" }, { text: "Activity" }, { separator: true },
                            { text: "Save support details…" }, { text: "Open logs" }, { separator: true }, { text: "Check for updates…" },
                            { text: "Licences" }, { text: "About Artegra Enhancer" }]
                }
            }
            Column {
                spacing: 12
                property string cellId: "Menu / Presets"
                AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "Menu (Edit > Presets) with its headings: the studio presets, then the person's own (W7)" }
                AeMenu {
                    highlighted: 2
                    keyboard: false
                    model: [{ heading: "Studio presets" }, { text: "Interior" }, { text: "Exterior with planting" }, { text: "Print master" },
                            { heading: "Your presets" }, { text: "Exterior, soft" }, { separator: true }, { text: "Save as preset…" }, { text: "Manage presets…" }]
                }
            }
            Column {
                spacing: 12
                property string cellId: "Tooltip"
                AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "Tooltip: a name and its key; a disabled reason" }
                Item {
                    width: 260
                    height: 190
                    AeIconButton { x: 0; y: 0; iconName: "sideBySide"; label: "Side by side"; shortcut: "Ctrl+Alt+3"; forceHover: true; showTip: true }
                    AeButton { x: 0; y: 104; text: "Save copies…"; disabled: true; disabledReason: "Check finished results to save copies of them."; showTip: true }
                }
            }
        }
        StateGrid {
            title: "Toast"
            note: "Bottom-centre of the canvas, one at a time, 40 tall: the words, Undo when the act can be undone, close. Leaves after 10 s or when its state changes; hover or focus holds it."
            component: Component { AeToast {} }
            states: ["rest", "hover", "pressed", "focus"]
            cellW: 360
            cellH: 80
            ground: Ae.canvas
            variants: [
                { label: "Undo toast", props: { text: "Removed 3 images.", actionText: "Undo" } },
                { label: "Plain", props: { text: "Restored 12 images from the last session." }, notUsed: { hover: "no action to light.", pressed: "as hover.", focus: "as hover." } }
            ]
        }
        StateGrid {
            title: "Dialog over its scrim"
            note: "Modal, 440 wide for a question, 18/600 title, foot right-aligned. One foot rule, three cases, on every board: a dialog that starts or saves ends in the white primary; a confirmation that loses work has no white body, its acts are the safe secondary and the danger act, and focus opens on the safe one; a choice whose safe answer keeps the work going (the close prompt) ends in that answer as the white primary, with focus, beside the danger act and the secondary that stays put. A failure in a dialog is the failed kind (the X): something did not happen. The state columns act on the last action. Shown over a canvas with the 60 % scrim."
            component: Component {
                Item {
                    id: stage
                    property bool forceHover; property bool forcePressed; property bool forceFocus; property bool disabled
                    property string disabledReason; property bool chosen; property bool busy; property bool error; property string errorText; property bool showTip
                    property string title; property string message; property var actions: []; property int focusIndex: -1; property string errorKind: "refused"
                    // Save copies carries its destination, so its error sits under the control it is about
                    property bool withDestination: false
                    width: 600
                    height: withDestination ? 360 : 300
                    Rectangle { anchors.fill: parent; color: Ae.panel }
                    AeScrim { anchors.fill: parent }
                    AeDialog {
                        x: 40
                        y: 40
                        title: stage.title
                        message: stage.message
                        actions: stage.actions
                        focusIndex: stage.focusIndex
                        forceHover: stage.forceHover
                        forcePressed: stage.forcePressed
                        forceFocus: stage.forceFocus
                        disabled: stage.disabled
                        disabledReason: stage.disabledReason
                        showTip: stage.showTip
                        busy: stage.busy
                        error: stage.error && !stage.withDestination
                        errorText: stage.errorText
                        errorKind: stage.errorKind
                        content: Row {
                            visible: stage.withDestination
                            height: stage.withDestination ? implicitHeight : 0
                            spacing: Ae.sp8
                            // disabled, Save to is still empty: the reason says so
                            AeField { width: 392 - chooseBtn.width - Ae.sp8; onFloat: true; label: "Save to"; path: true; placeholder: "No folder chosen yet"
                                      text: stage.disabled ? "" : "\\\\" + "fileserver\\Projects\\Sample05 House\\Delivery"
                                      reserveLine: true; error: stage.error; errorText: stage.errorText }
                            AeButton { id: chooseBtn; onFloat: true; kind: "secondary"; text: "Choose…" }
                        }
                    }
                }
            }
            states: ["rest", "hover", "pressed", "focus", "disabled", "busy", "error"]
            cellW: 632
            cellH: 332
            variants: [
                { label: "Stop batch (confirms a loss)", props: { title: "Stop the batch?", message: "Finished images stay. 8 queued images stay in the list, not started.",
                    actions: [{ text: "Keep working", kind: "secondary" }, { text: "Stop batch", kind: "danger", busyText: "Stopping…" }], focusIndex: 0 },
                  errorText: "The batch could not be stopped. The engine did not answer. Try again.", perState: { error: { errorKind: "failed" } },
                  notUsed: { disabled: "this dialog opens only while a batch runs, so Stop batch is always available." } },
                { label: "Uninstall (Maintenance)", props: { title: "Uninstall Artegra Enhancer?", message: "The app and its models are removed. Your images and results stay where they are.",
                    actions: [{ text: "Cancel", kind: "secondary" }, { text: "Uninstall", kind: "danger", busyText: "Closing the app…" }], focusIndex: 0 },
                  reason: "Uninstall waits until the batch finishes.", errorText: "The uninstaller could not be started. Use Installed apps in Windows Settings instead.",
                  perState: { error: { errorKind: "failed" } } },
                { label: "Save copies (starts something; the error under its destination)", props: { withDestination: true, title: "Save copies of 3 results", message: "Copies go to the folder below. The results stay where they are.",
                    actions: [{ text: "Cancel", kind: "secondary" }, { text: "Save copies", kind: "primary", busyText: "Saving 3 copies…" }] },
                  reason: "Choose a folder first.", errorText: "That folder can't be written to. Choose another." },
                { label: "Close while work runs (keeps the work going: Finish in the background is the white primary, with focus)",
                  props: { title: Ae.stillUpscaling(8), message: "4 of 12 done. The rest finish around 1:25 am tomorrow.",
                    actions: [{ text: "Keep open", kind: "secondary" }, { text: "Stop and close", kind: "danger" }, { text: "Finish in the background", kind: "primary" }] },
                  notUsed: { disabled: "finishing in the background is always possible.", busy: "the prompt closes at once.", error: "closing cannot fail; the batch carries on." } }
            ]
        }
    }
}
