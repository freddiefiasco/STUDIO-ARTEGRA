import QtQuick
import "../../ui/qml/ae"

Board {
    id: b
    title: "Choices: segmented control, slider, checkbox, radio row, switch row"
    readonly property var nine: Ae.stateNames.concat(["disabledFocus"])
    readonly property var scales: [{ text: "2×", value: 2 }, { text: "4×", value: 4 }, { text: "6×", value: 6 }, { text: "8×", value: 8 }]
    readonly property var scalesBolt: [{ text: "2×", value: 2 }, { text: "4×", value: 4, reason: "4× and above are Redux only." },
        { text: "6×", value: 6, reason: "4× and above are Redux only." }, { text: "8×", value: 8, reason: "4× and above are Redux only." }]
    readonly property var looksAll: [{ text: "Light" }, { text: "Default" }, { text: "Strong" }, { text: "Heavy" }, { text: "Extreme" }]
    readonly property var looksBolt: [{ text: "Light" }, { text: "Default" }, { text: "Strong", reason: "Strong, Heavy and Extreme are Redux only." },
        { text: "Heavy", reason: "Strong, Heavy and Extreme are Redux only." }, { text: "Extreme", reason: "Strong, Heavy and Extreme are Redux only." }]
    // v6: the Look's room, measured by the control itself, so the caption prints what this render lays out
    AeSegmented { id: lookMeasure; visible: false; width: Ae.panelContent; cells: b.looksAll; current: 1 }
    // the room printed from the drawn widths, as the control measures them (D15)
    FontMetrics { id: meta12; font: Ae.font("meta", true) }
    AeText { id: meta12Probe; visible: false; role: "meta"; tabular: true; text: b.looksAll.map(function (c) { return c.text }).join(" "); elide: Text.ElideNone }
    readonly property real meta12Scale: meta12.advanceWidth(meta12Probe.text) > 0 ? meta12Probe.implicitWidth / meta12.advanceWidth(meta12Probe.text) : 1
    readonly property int lookNeed13: Math.ceil(lookMeasure.wordsW + lookMeasure.count * 2 * lookMeasure.minPad)
    readonly property int lookNeed12: Math.ceil(b.looksAll.reduce(function (t, c) { return t + Math.ceil(meta12.advanceWidth(c.text) * b.meta12Scale) }, 0) + b.looksAll.length * 2 * 8)
    readonly property int lookInner: Math.floor(lookMeasure.inner)
    // the radio and switch rows as the boards draw their first variants, so the captions print their size
    AeRadioRow { id: radioProbe; visible: false; width: 264; onFloat: true; text: "Use less memory"; detail: "Slower. Leaves room for other apps on the same card." }
    AeSwitchRow { id: switchProbe; visible: false; width: 264; onFloat: true; text: "Save Bolt results in a Drafts subfolder"; sentence: "On. Drafts go to Enhanced/Drafts beside each image."; sentenceOff: "Off. Drafts go with the finals." }
    Column {
        spacing: 40
        StateGrid {
            title: "Segmented control"
            note: "A canvas track; cells sized by their words, each word (measured at 500) with at least 8 px each side and the rest of the track shared out; 2 px between cell bodies; the chosen cell raised and inset 2 px with a 1 px chosenEdge, its word at 500. Panel width " + Ae.panelContent + ". Arrows move the choice and skip refused cells. Its message line (two lines reserved in the panel) wraps and is never cut; a limit (the run goes ahead) is text2 with the warning glyph, a refusal is danger, as each sentence is everywhere. When the words cannot fit with that padding, the control takes its select form (the Look, measured by this render: its five words need " + b.lookNeed13 + " px at 13/500 and " + b.lookNeed12 + " px at 12/400 with 8 px each side, against the " + b.lookInner + " px inside its " + Ae.panelContent + " px track). Mixed: no cell chosen and Mixed on the label row; an arrow or a click sets one value for every checked image."
            component: Component { AeSegmented {} }
            states: b.nine
            cellW: 296
            cellH: 112
            variants: [
                { label: "Scale (Redux)", props: { cells: b.scales, current: 0, label: "Scale", reserveLine: true },
                  reason: "Scale is set per image. The checked images are running.", errorText: "8× would pass 150 MP for 2 images.",
                  perState: { chosen: { current: 1 }, error: { current: 3 }, busy: { busyText: "Reading the image sizes…" } } },
                { label: "Scale (Bolt): cells that are Redux only", props: { cells: b.scalesBolt, current: 0, label: "Scale", tipCell: 1, showTip: true, reserveLine: true },
                  perState: { hover: { forceHoverCell: 1 }, pressed: { forceHoverCell: 0 }, disabled: { tipCell: -1 }, disabledFocus: { tipCell: -1 }, focus: { showTip: false }, chosen: { showTip: false }, busy: { showTip: false, busyText: "Checking Bolt's files…" }, error: { showTip: false, errorKind: "limit" } },
                  reason: "Bolt is not ready yet.", errorText: "1 of 4 is over 9 MP and stays in Redux." },
                { label: "Look (Redux): its select form", props: { cells: b.looksAll, current: 1, label: "Look", reserveLine: true },
                  reason: Ae.say.runningLocked, errorText: "Extreme is off while Protect is on.",
                  perState: { chosen: { current: 1 }, error: { current: 4, errorKind: "limit" }, busy: { busyText: "Applying the Look to 12 images…" } } },
                { label: "Scale, Mixed (the checked images differ): no cell chosen, Mixed on the label row", props: { cells: b.scales, current: 0, label: "Scale", mixed: true, labelRow: true, reserveLine: true },
                  reason: "Scale is set per image. The checked images are running.",
                  perState: { hover: { forceHoverCell: 1 }, pressed: { forceHoverCell: 1 }, busy: { busyText: "Reading the image sizes…" } },
                  notUsed: { chosen: "Mixed is the absence of a chosen cell; choosing one sets it for every checked image and ends Mixed.",
                             error: "a refusal names a value, and Mixed has none." } },
                { label: "Look, Mixed, its select form", props: { cells: b.looksAll, current: 1, label: "Look", mixed: true, labelRow: true, reserveLine: true },
                  reason: Ae.say.runningLocked, perState: { busy: { busyText: "Applying the Look to 12 images…" } },
                  notUsed: { error: "a refusal names a value, and Mixed has none." } }
            ]
        }
        Row {
            spacing: 48
            property string cellId: "Segmented control / Look, select form, menu open"
            Column {
                spacing: 8
                AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "The Look in its select form, its menu open (Bolt checked)" }
                AeText { objectName: "boardLabel"; role: "meta"; width: 560; wrapMode: Text.Wrap; elide: Text.ElideNone
                         text: "The menu lists every Look; the Looks Bolt can't use stay in the list with their reason beside the menu when the keyboard is on them. Arrow keys step the Look without opening the menu, as in Windows." }
                Rectangle {
                    width: 296; height: 232; color: Ae.panel
                    AeSegmented { x: 16; y: 16; width: 264; cells: b.looksBolt; current: 1; label: "Look"; chosen: true }
                    AeMenu {
                        x: 16; y: 52
                        minWidth: 264
                        highlighted: 2
                        keyboard: true          // the keyboard is on Strong: the lit item draws the inset ring too (P4)
                        model: [{ text: "Light" }, { text: "Default", checkable: true, checked: true },
                                { text: "Strong", disabled: true, reason: "Strong, Heavy and Extreme are Redux only." },
                                { text: "Heavy", disabled: true, reason: "Strong, Heavy and Extreme are Redux only." },
                                { text: "Extreme", disabled: true, reason: "Strong, Heavy and Extreme are Redux only." }]
                    }
                }
            }
            Column {
                spacing: 8
                AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "Cell clearance, measured" }
                AeText { objectName: "boardLabel"; role: "meta"; width: 420; wrapMode: Text.Wrap; elide: Text.ElideNone
                         text: "Each cell's word against its cell's edges, as this render lays them out at this scale: the least side room, in logical px (at least 8 is the rule)." }
                Repeater {
                    model: [{ t: "Scale, 4 cells", c: b.scales }, { t: "Look, Bolt (5 cells, select form)", c: b.looksBolt }, { t: "Two cells", c: [{ text: "Single" }, { text: "Side by side" }] }]
                    Row {
                        required property var modelData
                        spacing: 12
                        AeSegmented { id: probe; objectName: "aeSegmentedProbe"; width: 264; cells: parent.modelData.c; current: 0 }
                        AeText { objectName: "boardLabel"; role: "meta"; y: 8; color: Ae.text2; elide: Text.ElideNone
                                 text: parent.modelData.t + ": " + (probe.selectForm ? "select form" : "least room " + Math.floor(Math.min.apply(null, probe.wordWs.map(function (w, i) { return (probe.cellW(i) - w) / 2 }))) + " px") }
                    }
                }
            }
        }
        StateGrid {
            title: "Slider with value field"
            note: "Label row 24 with a 48 x 24 typed field, 8 px, a 16 px track row: 4 px trackRest track, accent fill, 14 px thumb with a 2 px ring in the ground's tone, 1 px tick at the Look's value. Chosen = edited off the Look's value. A refused typed value shows its range in a line under the slider."
            component: Component { AeSlider {} }
            cellW: 296
            cellH: 112
            variants: [
                { label: "Creativity", props: { label: "Creativity", value: 50, lookValue: 50 },
                  reason: "Fine-tuning is Redux only.", errorText: "Enter 0 to 100.",
                  perState: { chosen: { value: 64 }, error: { typed: "140" } }, notUsed: { busy: "a slider never waits; a value applies at once." } },
                { label: "Restoration, near an end", props: { label: "Restoration", value: 8, lookValue: 35 },
                  reason: "Fine-tuning is Redux only.", errorText: "Enter 0 to 100.",
                  perState: { error: { typed: "-5" } }, notUsed: { busy: "as above." } },
                { label: "Creativity, Mixed: Mixed in the field, no thumb until moved; focus rings the track", props: { label: "Creativity", value: 50, lookValue: 50, mixed: true },
                  reason: "Fine-tuning is Redux only.",
                  notUsed: { busy: "as above.", chosen: "edited means one value off the Look's; Mixed has no one value.",
                             error: "a typed value ends Mixed; its refusal shows as in the rows above." } }
            ]
        }
        StateGrid {
            title: "Checkbox"
            note: "16 px, 3 px corners. Off: 1 px controlEdge (text3 on a body). On: accent with an onAccent tick. Mixed: an onAccent bar, for checked images whose values differ. The tick and the bar are one weight. Error: a danger edge and the reason in a line under it, never only in a tooltip."
            component: Component { AeCheckBox {} }
            cellW: 184
            cellH: 76
            variants: [
                { label: "Off, with label", props: { text: "Check all" }, reason: "Running images can't be checked for new settings.", errorText: "Accept the licence to continue.",
                  perState: { error: { text: "I accept the licence" } }, notUsed: { busy: "checking never waits (WCAG 3.2.2)." } },
                { label: "Mixed (scope)", props: { text: "12 images", mixed: true }, reason: "No image is ready yet.",
                  notUsed: { busy: "as above.", error: "a mixed state is a fact, not a failure." } },
                { label: "In a selected row (on raised)", ground: Ae.raised, props: { onBody: true, accessibleName: "Sample05_View-01_REV-D.jpg" },
                  reason: "This image is running.", notUsed: { busy: "as above.", error: "rows show failures in their status cell." } }
            ]
        }
        StateGrid {
            title: "Radio row"
            note: "The option in 13 px, its consequence in 12 px under it, wrapping at its words (the first row draws it on " + radioProbe.detailLines + " lines, " + radioProbe.height + " px tall in all). On: accent ring and dot. Used in Preferences on the float of the dialog. On the pressed row the consequence steps up to text1 (text2 would be 4.36:1 there)."
            component: Component { AeRadioRow {} }
            ground: Ae.float
            cellW: 296
            cellH: 96
            variants: [
                { label: "Graphics memory, on float", props: { text: "Use less memory", detail: "Slower. Leaves room for other apps on the same card.", onFloat: true },
                  reason: "Graphics memory can't change while a batch runs.",
                  notUsed: { busy: "choosing an option never waits.", error: "an option cannot fail on its own. The page says what failed." } },
                { label: "Auto says what it picked", props: { text: "Auto", detail: "Auto picked Original for two 32 GB cards.", onFloat: true },
                  reason: "Graphics memory can't change while a batch runs.",
                  notUsed: { busy: "as above.", error: "as above." } }
            ]
        }
        StateGrid {
            title: "Switch row"
            note: "At least " + Ae.hSettingRow + " tall: the setting in 13 px, a sentence that says what is true now, the switch (32 x 16) at the right; a setting or sentence that wraps makes the row taller (the first row draws " + switchProbe.height + " px). The whole row toggles. Error: the switch takes a danger edge and the reason shows in a line under the sentence; the row grows by it."
            component: Component { AeSwitchRow {} }
            ground: Ae.float
            cellW: 296
            cellH: 104
            variants: [
                { label: "Drafts subfolder (on by default)", props: { text: "Save Bolt results in a Drafts subfolder", sentence: "On. Drafts go to Enhanced/Drafts beside each image.", sentenceOff: "Off. Drafts go with the finals.", onFloat: true, chosen: false },
                  reason: Ae.say.batchRunning, errorText: "The Drafts folder can't be made there. Choose another output folder.",
                  notUsed: { busy: "the setting applies to the next batch. It never waits." } },
                { label: "Match earlier results", props: { text: "Match earlier results", sentence: "On. New results match ones made before 6.0.", sentenceOff: "Off. Results use the current version.", onFloat: true },
                  reason: Ae.say.batchRunning, notUsed: { busy: "as above.", error: "this switch cannot fail." } }
            ]
        }
    }
}
