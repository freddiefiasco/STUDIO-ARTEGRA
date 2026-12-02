import QtQuick
import "../../ui/qml/ae"

Board {
    id: b
    title: "Status row (four forms), viewer panes, zoom control, chip, seam"
    readonly property var imgs: typeof boardImages !== "undefined" ? boardImages : []
    // every middle the row holds, in one fixture: the batch of 12 that finished at 11:12 pm and took 3 h 31 min
    readonly property var middles: [
        { label: "Running", props: { count: "2 of 12 done", middle: "stage", words: "Adding detail, pass 2 of 2", shortWords: "Detail, pass 2 of 2", progress: 0.64, passBoundary: 0.5, viewMode: "split" } },
        { label: "Batch finished, 1 failed", props: { count: "12 images", middle: "summary", kind: "partial", words: "11 done, 1 failed. Finished 11:12 pm, took 3 h 31 min.", shortWords: "11 done, 1 failed",
                                                     actions: [{ text: "Show failed" }, { text: "Save copies…" }], viewMode: "side" } },
        { label: "Batch finished, all done", props: { count: "12 images", middle: "summary", kind: "done", words: "12 done. Finished 11:12 pm, took 3 h 31 min.", shortWords: "12 done",
                                                     actions: [{ text: "Save copies…" }], viewMode: "side" } },
        { label: "Failure", props: { count: "12 images", middle: "failure", words: "GPU 2 ran out of graphics memory during the detail pass.", shortWords: Ae.say.outOfMemoryCell,
                                    actions: [{ text: Ae.say.lessMemory, shortText: Ae.say.lessMemoryShort }] } },
        { label: "A card dropped", props: { count: "2 of 12 done", middle: "warning", words: "GPU 1 is off for this batch. GPU 2 carries on.", shortWords: "GPU 1 off" } },
        { label: "Engine", props: { count: "8 images", middle: "engine", words: "The engine stopped. Restarting it (attempt 2 of 3)…", shortWords: "Restarting (2 of 3)…", hasResult: false } }
    ]
    readonly property var forms: [["Full, 1624 px (1920 x 1080)", 1624], ["Folded, 1240 px (1920 x 1080 at 125 %)", 1240], ["Compact, 984 px (1280 x 800)", 984],
                                  ["Narrow, 664 px (960 x 540)", 664]]
    Column {
        spacing: 40
        Column {
            spacing: 12
            AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "Status row" }
            AeText { objectName: "boardLabel"; role: "meta"; width: 1200; wrapMode: Text.Wrap; elide: Text.ElideNone
                     text: "Four forms by the row's own width, never by state: full from 1400 px; folded from 1200 (Single, Split and Side by side in one View menu, no zoom slider); compact from 880 (Add images as its glyph); narrow under 880 (Before and Protected areas join the View menu, the zoom is its glyph). One middle slot, always one line: the stage, the batch summary, an engine message, a dropped card or a failure with its recovery; past the whole sentence it takes the actions' short words, then the short form, then folds actions into More. The count's room is budgeted for five digits. The glyph is the condition's kind: the check only when everything finished." }
            Repeater {
                model: b.forms.length
                Column {
                    id: formCol
                    required property int index
                    spacing: 8
                    readonly property var f: b.forms[index]
                    AeText { objectName: "boardLabel"; role: "body"; color: Ae.text2; text: formCol.f[0] }
                    Repeater {
                        model: b.middles.length
                        Row {
                            required property int index
                            readonly property var m: b.middles[index]
                            property string cellId: "Status row / " + formCol.f[0] + " / " + m.label
                            AeText { objectName: "boardLabel"; role: "meta"; color: Ae.text2; width: 176; y: 16; text: parent.m.label }
                            AeStatusRow {
                                id: sr
                                width: formCol.f[1]
                                Component.onCompleted: { var p = parent.m.props; for (var k in p) sr[k] = p[k] }
                            }
                        }
                    }
                }
            }
        }
        StateGrid {
            title: "Viewer pane (Single, Side by side, Compare)"
            note: "One pane of the picture, synced with the others in zoom and position. Its name on an opaque chip that never leaves the pane (it wraps, and moves Try again under its words in a narrow pane; see the stress and deck boards at 240 and 332 px). Chosen = the active pane in Compare: a 1 device px chosenEdge outline (#6E6E6E) on its outermost pixels and its chip in the chosen form (raised, the chosen edge); white is keyboard focus's alone. Keyboard focus: the white ring with a canvas line on each side; alone it sits on the pane's outermost pixels, on the active pane just inside the grey outline. The board measures the chip's body and the pane's outermost pixel, chosen against focused. Disabled says why on the canvas, with no second copy in a tooltip."
            component: Component { AeViewerPane {} }
            states: ["rest", "focus", "disabled", "chosen", "chosenFocus", "busy", "error"]
            cellW: 360
            cellH: 236
            ground: Ae.canvas
            variants: [
                { label: "A result pane (332 px, the compact state's Side by side)", props: { source: imgs.length ? imgs[0] : "", name: "Redux 2×, Default", width: 332, height: 208 },
                  reason: "No result yet. Upscale this image first.", steps: [["chosen", "focus", 11, -20], ["chosen", "focus", "mid", 0, 2]],
                  notUsed: { hover: "a pane has no hover look; the pointer pans the picture.", pressed: "as hover." } }
            ]
        }
        Column {
            spacing: 12
            property string cellId: "Viewer pane / the Preview chip and its region"
            AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "The Preview chip shows the region being worked on" }
            AeText { objectName: "boardLabel"; role: "meta"; width: 1100; wrapMode: Text.Wrap; elide: Text.ElideNone
                     text: "While the 100 % view is still running, the Preview chip is interactive: hovering it or giving it the keyboard outlines the region the engine is working on, on the picture, 1 device px of accent between two canvas lines, so it holds on light and dark pixels. Only then; nothing else is drawn on the picture." }
            Row {
                spacing: 24
                Repeater {
                    model: [["At rest", false, false], ["The chip hovered: the region outlined", true, false], ["The chip with keyboard focus: the region outlined", false, true]]
                    Column {
                        required property var modelData
                        spacing: 8
                        AeText { objectName: "boardLabel"; role: "meta"; color: Ae.text2; text: parent.modelData[0] }
                        AeViewerPane { width: 332; height: 208; source: b.imgs.length ? b.imgs[1 % b.imgs.length] : ""; busy: true; busyName: "Preview, pass 2 of 2, not final"
                                       forceChipHover: parent.modelData[1]; forceChipFocus: parent.modelData[2] }
                    }
                }
            }
        }
        StateGrid {
            title: "Zoom control"
            note: "Zoom out, a 96 px zoom slider, zoom in, the percentage menu (Fit, 50, 100, 200, 400 %). The folded and compact rows hide the slider; the narrow row shows the control as one menu button with its glyph, named with the zoom."
            component: Component { AeZoomControl {} }
            states: ["rest", "disabled"]
            cellW: 320
            cellH: 80
            variants: [
                { label: "Full", props: { zoom: 1.0 }, reason: "Zoom needs an image." },
                { label: "Compact, at Fit", props: { compact: true, fit: true, zoom: 0.4 }, reason: "Zoom needs an image." },
                { label: "Menu (narrow row)", props: { form: "menu", zoom: 1.0 }, reason: "Zoom needs an image." }
            ]
        }
        StateGrid {
            title: "Menu button (the narrow and folded rows' View menu)"
            note: "The current view's glyph and a chevron in one 48 px control; its accessible name says the view (View, then the view's name), and its menu holds Single, Split and Side by side (and, in the narrow row, Before and Protected areas), each with its key."
            component: Component { AeIconButton {} }
            states: ["rest", "hover", "pressed", "focus", "disabled"]
            stepsAll: [["hover", "pressed", 4, 16]]
            cellW: 168
            cellH: 92
            variants: [
                { label: "View, Split", props: { opensMenu: true, iconName: "split", label: "View", valueText: "Split", shortcut: "Ctrl+Alt+1 to 3" }, reason: "Add an image first." }
            ]
        }
        StateGrid {
            title: "Chip (on the picture): pane names"
            note: "Opaque canvas body, 1 px floatEdge, 4 px corners, 24 tall, 12 px text1; 8 px in from the pane's bottom-left, so it reads on any render. A pane name is not interactive. Chosen: the active pane's chip, raised with the chosen edge."
            component: Component { AeChip {} }
            states: ["rest", "chosen"]
            cellW: 360
            cellH: 56
            variants: [
                { label: "Before", groundImage: imgs.length ? imgs[0] : "", props: { text: "Before", maxWidth: 328 } },
                { label: "A result", groundImage: imgs.length ? imgs[0] : "", props: { text: "Redux 2×, Default", maxWidth: 328 } },
                { label: "A draft", groundImage: imgs.length ? imgs[0] : "", props: { text: "Bolt 2×, Light, draft", maxWidth: 328 } }
            ]
        }
        StateGrid {
            title: "Chip (on the picture): the Preview chip"
            note: "Hover or focus outlines the region being worked on (above). Error: the full-detail view fell back to the preview (one wording, Ae.say.previewFallback); Try again sits on its own body, a step lighter on hover and again when pressed, so it reads as a control. The chip's maxWidth is its pane's width less 16; here a 360 px pane."
            component: Component { AeChip {} }
            states: ["rest", "hover", "pressed", "focus", "error"]
            cellW: 400
            cellH: 56
            variants: [
                { label: "Preview chip", groundImage: imgs.length ? imgs[0] : "", props: { text: "Preview, pass 2 of 2, not final", interactive: true, maxWidth: 344 },
                  perState: { error: { text: Ae.say.previewFallback, actionText: "Try again", maxWidth: 344 } } },
                { label: "The fallback's Try again", groundImage: imgs.length ? imgs[0] : "", props: { text: Ae.say.previewFallback, actionText: "Try again", error: true, maxWidth: 344 },
                  steps: [["hover", "pressed", -4, "mid"]], notUsed: { error: "the chip is in its error state in every cell of this row." } }
            ]
        }
        StateGrid {
            title: "Split seam"
            note: "2 device px accent line the picture's full height, a 16 px square grip with two bars; grab anywhere along it, or focus it and use the arrow keys."
            component: Component { AeSeam {} }
            states: ["rest", "hover", "pressed", "focus"]
            cellW: 120
            cellH: 140
            variants: [ { label: "Seam", groundImage: imgs.length ? imgs[0] : "", groundInsetY: 12, props: { height: 116 } } ]
        }
    }
}
