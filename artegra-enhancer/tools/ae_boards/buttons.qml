import QtQuick
import "../../ui/qml/ae"

Board {
    title: "Buttons: button, icon button, split button"
    readonly property var nine: Ae.stateNames.concat(["disabledFocus"])
    Column {
        spacing: 40
        StateGrid {
            title: "Button"
            note: "32 tall, 4 px corners, 12 px side padding, a glyph 16 before the words with an 8 px gap. Primary is the white body of a dialog that starts or saves; the commit band is its own component. Danger keeps its words at 4.5:1 or more on every body: on a float, hover keeps the raised body and draws a 1 px edge; its press is the one press that goes darker, with its edge, on a float and docked. Every press is a step past its hover (1.1:1 or more, measured here). No button shows a failure on itself; the failure is said where its result shows."
            component: Component { AeButton {} }
            stepsAll: [["hover", "pressed", 4, 16]]   // every press is 1.1:1 or more from its hover
            states: nine
            cellW: 200
            cellH: 92
            variants: [
                { label: "Primary, dialog (on float)", ground: Ae.float, props: { kind: "primary", text: "Start", onFloat: true },
                  reason: "Choose a folder first.", notUsed: { chosen: "a primary never toggles.", error: "a refused start is said in the dialog, beside the field at fault; the white body never turns red." },
                  perState: { busy: { busyText: "Starting…" } } },
                { label: "Secondary, panel", props: { kind: "secondary", text: "Upscale again…", iconName: "" },
                  reason: "Running images can't be upscaled again until they finish.",
                  notUsed: { error: "the failure is said where its result shows (the status row or the dialog)." },
                  perState: { busy: { busyText: "Upscaling again…" }, chosen: { text: "Before", toggle: true } } },
                { label: "Secondary with glyph, panel", props: { kind: "secondary", text: "Save copies…", iconName: "folder" },
                  reason: "Check finished results to save copies of them.", notUsed: { error: "as above." },
                  perState: { busy: { busyText: "Saving 3 copies…" } } },
                { label: "Quiet, in a row or a record's foot", props: { kind: "quiet", text: "Use these settings" },
                  reason: "Check ready images to give them these settings.", notUsed: { error: "as above." },
                  perState: { busy: { busyText: "Applying…" }, chosen: { text: "Show failed", toggle: true } } },
                { label: "Danger, float (confirmations)", ground: Ae.float, props: { kind: "danger", text: "Stop batch", onFloat: true },
                  reason: "Nothing is running.", notUsed: { chosen: "a danger act never toggles.", error: "as above." },
                  perState: { busy: { busyText: "Stopping…" } } },
                { label: "Secondary, on the cost band (Resume)", ground: Ae.band, props: { kind: "secondary", onBand: true, text: "Resume", iconName: "play" },
                  reason: "Nothing is paused.", notUsed: { chosen: "Resume never toggles.", error: "as above." },
                  steps: [["rest", "hover", 4, 16], ["hover", "pressed", 4, 16]], perState: { busy: { busyText: "Resuming…" } } },
                { label: "Danger, panel", props: { kind: "danger", text: "Remove" },
                  reason: "Running images can't be removed. Stop them first.", notUsed: { chosen: "as above.", error: "as above." },
                  perState: { busy: { busyText: "Removing…" } } }
            ]
        }
        StateGrid {
            title: "Icon button"
            note: "32 square, the glyph text3 at rest and text1 when hovered, pressed, focused or chosen; hover is one tone step above the ground it rests on. The tooltip names it and its key. Chosen is a view button that is on. Help is not an icon button: the header's Help is a worded button (header board)."
            component: Component { AeIconButton {} }
            stepsAll: [["hover", "pressed", 4, 16]]
            states: nine
            cellW: 168
            cellH: 92
            variants: [
                { label: "Quiet, status row (Split)", props: { iconName: "split", label: "Split", shortcut: "Ctrl+Alt+2" },
                  reason: "Split needs a result or a live preview.", notUsed: { busy: "view buttons act at once.", error: "view buttons cannot fail." } },
                { label: "Quiet, row (Show file)", props: { iconName: "openFolder", label: "Show file" },
                  reason: "The result is still being saved.", notUsed: { chosen: "it opens a folder; it has no on state.", error: "a moved file is said in the row's status cell." } },
                { label: "Quiet, on the cost band (Pause)", ground: Ae.band, props: { iconName: "pause", label: "Pause", ground: Ae.band },
                  reason: "Nothing is running.", notUsed: { chosen: "Pause and Resume swap the glyph and the name.", error: "as the Split row." },
                  perState: { busy: { iconName: "pause" } } }
            ]
        }
        StateGrid {
            title: "Split button"
            note: "The action and a 24 px chevron cell share one body; hover and press light only the part under the pointer. Compact form (status row under 1200 px) shows the glyph only and names itself in its tooltip."
            component: Component { AeSplitButton {} }
            stepsAll: [["hover", "pressed", 4, 16]]
            states: nine
            cellW: 200
            cellH: 92
            variants: [
                { label: "Full (Add images)", props: { text: "Add images", iconName: "add" },
                  reason: "Images can't be added while the Protect workspace is open.",
                  notUsed: { chosen: "it opens a dialog or a menu; it has no on state.", error: "files that could not be read are said in the status row." } },
                { label: "Menu cell hovered and pressed", props: { text: "Add images", iconName: "add" },
                  steps: [["hover", "pressed", -4, 16]],
                  perState: { hover: { forceHover: false, forceMenuHover: true }, pressed: { forceHover: false, forcePressed: false, forceMenuHover: true, forceMenuPressed: true } },
                  notUsed: { focus: "as above.", disabled: "as above.", chosen: "as above.", busy: "as above.", error: "as above.", disabledFocus: "as above." } },
                { label: "Compact (32 px action)", props: { text: "Add images", iconName: "add", compact: true },
                  reason: "Images can't be added while the Protect workspace is open.",
                  notUsed: { chosen: "it has no on state.", error: "as the full form." } }
            ]
        }
    }
}
