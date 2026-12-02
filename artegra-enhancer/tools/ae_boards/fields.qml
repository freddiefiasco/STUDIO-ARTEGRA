import QtQuick
import "../../ui/qml/ae"

Board {
    id: b
    title: "Fields: text field, select, well, disclosure row, section title, keycap"
    Column {
        spacing: 40
        StateGrid {
            title: "Text field"
            note: "32 px canvas well, 4 px corners. Label inside at the left where the value is read; the placeholder is an example, never a label. Hover: 1 px chosenEdge. Focus: the ring, also while typing. Not being edited, a path elides by whole folders (its share and its last folders) and a number groups its thousands. An error shows its reason in a line under the well (its room reserved)."
            component: Component { AeField {} }
            cellW: 296
            cellH: 104
            variants: [
                { label: "Save to (path)", props: { label: "Save to", text: "\\\\" + "fileserver\\Projects\\Sample05 House\\Delivery\\Enhanced", path: true, reserveLine: true },
                  reason: "Save to is the folder of each image while Same folder is on.", errorText: "That folder can't be written to. Choose another.",
                  perState: { busy: { text: "\\\\" + "fileserver\\Projects\\Sample05\\Delivery" } }, notUsed: { chosen: "a field's value is its state." } },
                { label: "Long edge (number, unit)", props: { label: "Long edge", text: "7680", unit: "px", numeric: true, reserveLine: true },
                  reason: "Size is set by the scale for Bolt.", errorText: "Enter 512 to 32,768 px.",
                  perState: { error: { text: "40000" } }, notUsed: { chosen: "as above.", busy: "a number never waits." } },
                { label: "Preset name (placeholder)", props: { text: "", placeholder: "For example, Interior 2× print", reserveLine: true },
                  reason: "Choose a setting to save first.", errorText: "A preset with that name exists. Use another name.",
                  perState: { error: { text: "Interior" } }, notUsed: { chosen: "as above.", busy: "naming never waits." } }
            ]
        }
        Column {
            spacing: 8
            property string cellId: "Text field / editing"
            AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "Text field, being edited" }
            AeText { objectName: "boardLabel"; role: "meta"; width: 620; wrapMode: Text.Wrap; elide: Text.ElideNone
                     text: "While typing the editor shows in place of the value, with its caret and the focus ring; a selection is the accent with onAccent words. Left: the caret at the end. Right: part of the name selected." }
            Row {
                spacing: 16
                Rectangle { width: 296; height: 56; color: Ae.panel
                    AeField { x: 16; y: 12; width: 264; text: "Interior 2× print"; forceEditing: true; forceSelect: [17, 17] } }
                Rectangle { width: 296; height: 56; color: Ae.panel
                    AeField { x: 16; y: 12; width: 264; text: "Interior 2× print"; forceEditing: true; forceSelect: [0, 8] } }
            }
        }
        StateGrid {
            title: "Select"
            note: "The same well with the value and a chevron at the right. Chosen = its menu is open (raised body, 1 px chosenEdge). An error shows its reason in a line under the well."
            component: Component { AeSelect {} }
            cellW: 296
            cellH: 104
            variants: [
                { label: "Format", props: { label: "Format", valueText: "PNG 16-bit" },
                  reason: "Format follows the preset Print master.", errorText: "WebP can't hold 16-bit results. Choose PNG or TIFF.",
                  perState: { error: { valueText: "WebP" } } },
                { label: "Zoom percentage (no label)", props: { valueText: "100 %", tabularValue: true, width: 96 },
                  reason: "Zoom needs an image.", notUsed: { error: "zoom cannot fail.", busy: "zoom never waits." } },
                { label: "Format, Mixed (the checked images differ)", props: { label: "Format", valueText: "PNG 16-bit", mixed: true },
                  reason: "Format follows the preset Print master.",
                  notUsed: { error: "a refusal names a value, and Mixed has none; choosing one ends Mixed.", busy: "as Format above: reading ends before Mixed shows." } }
            ]
        }
        StateGrid {
            title: "Well (read-only value)"
            note: "A value read in place: label inside at the left, the figure right-aligned in tabular figures, the unit in text3. No focus, hover or press, so an error's reason shows in a line under the well, not in a tooltip."
            component: Component { AeWell {} }
            cellW: 296
            cellH: 104
            variants: [
                { label: "Output", props: { label: "Output", value: "7,680 × 4,800", unit: "px" },
                  reason: "No image is shown.", errorText: "8× would pass 150 MP. Use 6× or less.",
                  perState: { disabled: { value: "None", unit: "" }, error: { value: "30,720 × 19,200" } },
                  notUsed: { hover: "a well does not respond to the pointer.", pressed: "as hover.", focus: "a well takes no focus; its label and value are read with the section.", chosen: "a well has no on state." } },
                // a fixed fact is a label and value with no well, so it never reads as a control
                { label: "Fact (no well)", props: { label: "Feathering", value: "4", unit: "px", fact: true },
                  reason: "Protect is off.", errorText: "",
                  perState: { disabled: { value: "None", unit: "" } },
                  notUsed: { hover: "a fact does not respond to the pointer.", pressed: "as hover.", focus: "a fact takes no focus; it is read with the section.", chosen: "a fact has no on state.",
                             busy: "a fact is known; it never waits.", error: "a fact breaks no limit." } }
            ]
        }
        StateGrid {
            title: "Disclosure (value) row"
            note: "Label left in 13/400 text2, value right in text1, chevron. Never the title style. Chosen = open (the chevron points down). The label keeps its words; a long value elides at the right, whole in the tooltip and the accessible name. Error: the value turns danger and the reason shows in a line under the row."
            component: Component { AeDisclosureRow {} }
            cellW: 296
            cellH: 88
            variants: [
                { label: "Protect, Edit areas…", props: { label: "Protected areas", value: "4 areas" },
                  reason: "The segmentation model is not installed. " + Ae.say.repairWhere, errorText: "The areas could not be read for this image.",
                  perState: { busy: { busyText: "Finding areas…" }, error: { errorKind: "failed", errorValue: "Not read" } } },
                { label: "A long value", props: { label: "Protected areas", list: b.engine.protectAll },
                  reason: "Protected areas are Redux only.", notUsed: { busy: "as the first row.", error: "as the first row.", chosen: "as the first row." } },
                { label: "Variation and description", props: { label: "Variation and description", value: "" },
                  reason: "Variation is Redux only.", notUsed: { busy: "the fold opens at once.", error: "the fold cannot fail." } }
            ]
        }
        StateGrid {
            title: "Section title row"
            note: "15/600 text1, an optional quiet note or one icon button at the right. Not interactive; disabled says why in the note."
            component: Component { AeSectionTitle {} }
            cellW: 296
            cellH: 64
            states: ["rest", "disabled", "busy"]
            variants: [
                { label: "Fine-tuning", props: { text: "Fine-tuning", note: "" }, perState: { disabled: { note: "Redux only" }, busy: { note: "Match earlier results on" } } },
                { label: "Upscale", props: { text: "Upscale" }, perState: { disabled: { note: "Set per image while running" }, busy: { note: "Estimating…" } } }
            ]
        }
        StateGrid {
            title: "Keycap"
            note: "A small canvas well with the key in 12 px text2. One cap per key."
            component: Component { AeKeycap {} }
            cellW: 184
            cellH: 48
            states: ["rest", "disabled"]
            variants: [ { label: "Ctrl", props: { key: "Ctrl" } }, { label: "Enter", props: { key: "Enter" } }, { label: "F11", props: { key: "F11" } } ]
        }
    }
}
