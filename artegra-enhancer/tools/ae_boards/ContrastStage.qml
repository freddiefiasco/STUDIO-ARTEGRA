import QtQuick
import "../../ui/qml/ae"

// components on an injected system palette, every state cue at 2 px. Every item is labelled with its state.
// Every word and glyph is measured by the census (text 4.5:1, glyphs 3:1) and every part that is not a word (the
// progress fill, track and tick, NE1, a checked box, the focus ring, the hover outline) is measured by the part check at
// 3:1 against the pixels around it, so a pair the remap gets wrong fails the render. Chosen against hovered is sampled
// directly (a chosen cell's fill against a hovered cell's face) and must reach 3:1 too. The palette is the person's own,
// so the board is left out of the hue scan only. As Windows draws its own controls in a contrast theme: a resting button
// is the button face with button text and a 2 px button-text edge; hover keeps the face and draws a 2 px highlight
// outline; pressed, on, chosen and selected are the highlight fill with highlight text. (Checked against Windows' own
// controls on a real contrast theme is G16, a person's run.)
Column {
    id: stage
    property var systemPalette: ({})
    readonly property var imgs: typeof boardImages !== "undefined" ? boardImages : []
    spacing: 20
    Component.onCompleted: Ae.systemColours = systemPalette

    component Labelled: Column {
        property string label: ""
        default property alias content: holder.data
        property string cellId: "Contrast / " + label
        spacing: 6
        AeText { objectName: "boardLabel"; role: "meta"; text: parent.label; color: Ae.ink("text1", Ae.canvas) }
        Item { id: holder; width: childrenRect.width; height: childrenRect.height }
    }

    Row {
        spacing: 24
        Labelled { label: "Primary, rest"; AeButton { kind: "primary"; text: "Start" } }
        Labelled { label: "Secondary, rest"; AeButton { text: "Upscale again…" } }
        Labelled { label: "Secondary, keyboard focus"; AeButton { text: "Save copies…"; forceFocus: true } }
        Labelled { label: "Secondary, hover"; AeButton { text: "Save copies…"; forceHover: true } }
        Labelled { label: "Secondary, pressed"; AeButton { text: "Save copies…"; forceHover: true; forcePressed: true } }
        Labelled { label: "Toggle, on"; AeButton { text: "Before"; toggle: true; chosen: true } }
        Labelled { label: "Danger, rest"; AeButton { text: "Remove"; kind: "danger" } }
        Labelled { label: "Danger, hover"; AeButton { text: "Stop batch"; kind: "danger"; forceHover: true } }
        Labelled { label: "Disabled"; AeButton { text: "Stop batch"; disabled: true; disabledReason: "Nothing is running."; ownTip: false } }
        Labelled { label: "View button, on"; AeIconButton { iconName: "split"; label: "Split"; chosen: true } }
        Labelled { label: "View button, hover"; AeIconButton { iconName: "sideBySide"; label: "Side by side"; forceHover: true; ownTip: false } }
        Labelled { label: "Checkbox, on"; AeCheckBox { text: "Check all"; chosen: true } }
        Labelled { label: "Checkbox, mixed"; AeCheckBox { text: "12 images"; mixed: true } }
        Labelled { label: "Switch, on"; AeSwitch { chosen: true } }
    }
    Row {
        spacing: 24
        Labelled {
            label: "Segmented: 2× chosen, 6× hovered (chosen is the fill, hover the outline)"
            AeSegmented {
                id: segC
                width: 264; cells: [{ text: "2×" }, { text: "4×", reason: "Redux only." }, { text: "6×" }, { text: "8×" }]; current: 0; forceHoverCell: 2
                // chosen against hovered: the chosen cell's fill against the hovered cell's face
                AeSample { name: "chosen cell against a hovered cell"; kind: "part"; need: 3; target: segC; rx: 4; ry: 6; rw: 4; rh: 4; gx: segC.cellX(2) + 5; gy: 8 }
            }
        }
        Labelled { label: "Slider"; AeSlider { width: 264; label: "Creativity"; value: 64; lookValue: 50 } }
        Labelled { label: "Field, error"; AeField { width: 264; label: "Long edge"; text: "40000"; unit: "px"; numeric: true; error: true; errorText: "Enter 512 to 32,768 px." } }
        Labelled { label: "Select, open"; AeSelect { width: 200; label: "Format"; valueText: "PNG 16-bit"; chosen: true } }
    }
    Row {
        spacing: 24
        Labelled {
            label: "Mode rows: chosen; hovered, not chosen; keyboard focus; unavailable; chosen with focus"
            Rectangle {
                width: 296; height: modeColC.height + 16; color: Ae.panel
                Column {
                    id: modeColC
                    x: 16; y: 8
                    AeModeRow { id: mrC; mode: "standard"; chosen: true; jobLine: "Finals. Every Look, 2× to 8×."; time: "about 2 h 45 min"
                        AeSample { name: "chosen mode row against a hovered one"; kind: "part"; need: 3; target: mrC; rx: 120; ry: 54; rw: 8; rh: 5; groundItem: mrH; gx: 200; gy: 57 } }
                    AeModeRow { id: mrH; mode: "fast"; jobLine: "Drafts. Light and Default, 2× only."; time: "about 52 min"; forceHover: true }
                    AeModeRow { mode: "fast"; jobLine: "Drafts. Light and Default, 2× only."; time: "about 52 min"; forceFocus: true }
                    AeModeRow { mode: "fast"; disabled: true; disabledLine: Ae.say.repairShort; disabledReason: Ae.modeUnusable("fast") }
                    AeModeRow { mode: "standard"; chosen: true; forceFocus: true; jobLine: "Finals. Every Look, 2× to 8×."; time: "about 2 h 45 min" }
                }
            }
        }
        Column {
            spacing: 20
            Labelled {
                label: "Table rows: selected and running (checked); failed; a version row; hovered"
                Column {
                    AeTableRow { id: trC; width: 984; compact: true; chosen: true; checked: true; thumb: stage.imgs.length ? stage.imgs[0] : ""; name: "Sample05_House_Exterior-Dusk_View-01_REV-D.jpg"; scale: "2×"; output: "7,680 × 4,800"; mode: "standard"; look: "Default"; busy: true; progress: 0.64; passBoundary: 0.5; statusWord: "GPU 1"; measure: "detail 64 %"; time: "about 5 min left" }
                    AeTableRow { width: 984; compact: true; checked: true; thumb: stage.imgs.length > 1 ? stage.imgs[1] : ""; name: "Sample01_Courtyard-Pool_Day_View-03_REV-B.png"; scale: "2×"; output: "7,680 × 4,800"; mode: "fast"; look: "Light"; error: true; statusWord: Ae.say.outOfMemoryCell; statusSentence: "Failed. GPU 2 ran out of graphics memory during the detail pass." }
                    AeTableRow { width: 984; compact: true; name: "Sample01_Courtyard-Pool_Day_View-03_REV-B_cu2x_bolt.png"; version: true; scale: "2×"; output: "7,680 × 4,800"; mode: "fast"; look: "Light"; status: "done"; time: "took 6 min" }
                    AeTableRow { id: trH; width: 984; compact: true; thumb: stage.imgs.length > 2 ? stage.imgs[2] : ""; name: "Sample01_Courtyard-Pool_Dusk_View-04_REV-A.png"; scale: "2×"; output: "7,680 × 4,800"; mode: "fast"; look: "Light"; status: "ready"; time: "about 8 min"; forceHover: true; ownTip: false
                        AeSample { name: "selected row against a hovered row"; kind: "part"; need: 3; target: trC; rx: 600; ry: 3; rw: 8; rh: 4; groundItem: trH; gx: 600; gy: 5 } }
                }
            }
            Row {
                spacing: 24
                Labelled { label: "Menu: pointer highlight"; AeMenu { keyboard: false; model: [{ text: "Add images…", key: "Ctrl+O" }, { text: "Save copies…", key: "Ctrl+Shift+S", disabled: true }, { separator: true }, { text: "Remove", key: "Delete", danger: true }]; highlighted: 0 } }
                Labelled {
                    label: "Menu: the keyboard on an unavailable item"
                    Item {
                        width: kbMenu.width + Ae.sp8 + Ae.tooltipMaxWidth
                        height: kbMenu.height
                        AeMenu { id: kbMenu; keyboard: true; model: [{ text: "Add images…", key: "Ctrl+O" }, { text: "Save copies…", key: "Ctrl+Shift+S", disabled: true, reason: Ae.say.checkReady }]; highlighted: 1 }
                    }
                }
                Column {
                    spacing: 12
                    Labelled { label: "Well"; AeWell { width: 240; label: "Output"; value: "7,680 × 4,800"; unit: "px" } }
                    Labelled { label: "Cost band, engine away"; AeCostBand { width: Ae.wPanel; error: true; line1: Ae.say.engineWaiting; line2: Ae.engineAwayLine(8) } }
                }
            }
        }
    }
    Row {
        spacing: 24
        Labelled {
            label: "Commit band: rest, keyboard focus, disabled"
            Column {
                spacing: 8
                AeCommitBand { width: 264; text: "Upscale 12 images" }
                AeCommitBand { width: 264; text: "Upscale 12 images"; forceFocus: true }
                AeCommitBand { width: 264; text: "Upscale"; disabled: true; ownTip: false }
            }
        }
        Labelled {
            label: "Status row, compact: a failure with its recovery"
            AeStatusRow { width: 984; count: "12 images"; middle: "failure"; words: "GPU 2 ran out of graphics memory during the detail pass."; shortWords: Ae.say.outOfMemoryCell; actions: [{ text: Ae.say.lessMemory, shortText: Ae.say.lessMemoryShort }] }
        }
        Labelled {
            label: "Viewer pane: active, with keyboard focus; the chip with Try again"
            AeViewerPane { width: 332; height: 208; source: stage.imgs.length ? stage.imgs[0] : ""; chosen: true; forceFocus: true; error: true; ownTip: false }
        }
        Labelled {
            label: "Toast"
            AeToast { text: "Removed 3 images."; actionText: "Undo" }
        }
    }
}
