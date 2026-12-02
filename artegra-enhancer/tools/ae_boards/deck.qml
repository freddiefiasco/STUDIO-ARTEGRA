import QtQuick
import "../../ui/qml/ae"

// The copy deck at the narrowest widths (v5): every failure, engine, limit
// own labels, drawn by the component that says it, at the narrowest width that component meets. The status row is
// drawn at the narrowest width of each of its forms (folded 1200, compact 880, narrow 664), each with counts up to five
// digits. The census fails any word that is cut, clipped, runs past a control that holds it, overlaps another, or
// draws a figure apart from its unit; a status row that reaches its last resort or wraps; a bare "Try again"; one
// sentence drawn with two glyphs or tones; and a paper size that does not match its pixels. It renders at 100, 125
// and 150 %.
Board {
    id: b
    title: "Copy deck at the narrowest widths: every failure, engine, limit and fallback sentence in the component that says it"
    note: "Status row at the narrowest width of each form: folded (1200 px), compact (880 px) and narrow (664 px, the 960 x 540 window's canvas), with counts of up to five digits. Message lines, mode rows, the record and the cost band at the panel's 264 and 296. The chip in the narrowest Compare pane (240 px). Toasts at the narrow canvas less 32 (632 px). Dialog messages at 440. The table's status cells in the compact set at 952, and the two-line list at 664. Strings in this system's wording (Ae.say), and the engine's labels from engine/controls.py."
    readonly property var imgs: typeof boardImages !== "undefined" ? boardImages : []
    // every status-row middle a person can meet, with its kind (Ae.kinds) and its short, cause-first form
    readonly property var middles: [
        { middle: "failure", words: "GPU 2 ran out of graphics memory during the detail pass.", shortWords: Ae.say.outOfMemoryCell,
          actions: [{ text: Ae.say.lessMemory, shortText: Ae.say.lessMemoryShort }] },
        { middle: "failure", words: "GPU 2 ran out of graphics memory during the detail pass.", shortWords: Ae.say.outOfMemoryCell,
          actions: [{ text: "Try again on one card", shortText: "Use one card" }] },
        { middle: "failure", words: "GPU 2 ran out of graphics memory during the detail pass.", shortWords: Ae.say.outOfMemoryCell,
          actions: [{ text: "Try again at 2× (smaller result)", shortText: "Try at 2×" }] },
        { middle: "failure", words: Ae.say.driveFull, shortWords: Ae.say.driveFullCell, actions: [{ text: "Choose another folder…", shortText: "Another folder…" }] },
        { middle: "failure", words: Ae.say.engineStopped, shortWords: Ae.say.engineStoppedShort, actions: [{ text: "Restart engine" }] },
        { middle: "warning", kind: "working", words: "GPU 1 could not start. Retrying (2 of 3).", shortWords: "GPU 1 retrying", actions: [] },
        { middle: "warning", words: "GPU 1 is off for this batch. GPU 2 carries on.", shortWords: "GPU 1 off", actions: [] },
        { middle: "engine", words: "Starting the engine, about 42 s left", shortWords: "Starting, about 42 s" },
        { middle: "engine", words: "Reconnecting to the engine, about 4 s left", shortWords: "Reconnecting, about 4 s" },
        { middle: "engine", words: "The engine stopped. Restarting it (attempt 2 of 3)…", shortWords: "Restarting (2 of 3)…" },
        { middle: "summary", kind: "partial", words: "11 done, 1 failed. Finished 11:12 pm, took 3 h 31 min.", shortWords: "11 done, 1 failed",
          actions: [{ text: "Show failed" }, { text: "Save copies…" }] },
        { middle: "stage", words: "Adding detail, pass 2 of 2", shortWords: "Detail, pass 2 of 2" }
    ]
    // counts of one to five digits, the noun kept
    readonly property var counts: ["12 images", "2 of 12 done", "1,248 images", "2 of 1,248 done", "12,480 images", "2 of 12,480 done", "1,248 of 12,480 done"]
    readonly property var lines: [
        ["1 of 4 is over 9 MP and stays in Redux.", "limit"], ["4× and above are Redux only.", "limit"],
        ["Strong, Heavy and Extreme are Redux only.", "limit"], [Ae.say.memoryLow + ". " + Ae.mayFailLine("4×") + ".", "limit"],
        ["Extreme is off while Protect is on.", "limit"], ["8× would pass 150 MP for 2 images.", "refused"],
        ["8× would pass 150 MP for 2 of the 1,248 checked images. Use 6× for those.", "refused"],
        ["The segmentation model is not installed. " + Ae.say.repairWhere, "refused"],
        ["WebP can't hold 16-bit results. Choose PNG or TIFF.", "refused"], ["That folder can't be written to. Choose another.", "refused"]]
    readonly property var toasts: ["Removed 3 images.", "Scale set to 2× for Bolt.", "Restored 12 images from the last session.",
        "Removed 248 images from Sample05 House. Their results stay in the Enhanced folder."]
    readonly property var batchStates: [{ s: "estimating", busy: false }, { s: "tightMemory", busy: false }, { s: "pausing", busy: true },
        { s: "paused", busy: true, n: 12480 }, { s: "stopping", busy: true }]
    readonly property var costLines: [["About 2 h 45 min for 12 images", "Done around 9:40 pm if started now"], ["About 5 h 30 min left", "Done around 1:25 am tomorrow"],
        [Ae.say.noneReady, Ae.say.checkReady], [Ae.say.engineWaiting, Ae.engineAwayLine(8)], ["GPU 1 is off for this batch", "About 5 h left on GPU 2"],
        ["The engine stopped", "Restart it to carry on with 8 images", "stopped"], ["No image is ready to upscale", "Check the failed image to try it again"]]
    component Rows: Column {
        id: rowsCol
        property int w: 1200
        property string label: ""
        spacing: 8
        AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: rowsCol.label }
        Repeater {
            model: b.middles.length
            AeStatusRow {
                required property int index
                readonly property var m: b.middles[index]
                width: rowsCol.w
                count: b.counts[index % b.counts.length]
                middle: m.middle
                kind: m.kind || ""
                words: m.words
                shortWords: m.shortWords || ""
                actions: m.actions || []
                progress: 0.64
                passBoundary: 0.5
                viewMode: "split"
                hasResult: m.middle !== "engine"
            }
        }
    }

    Column {
        spacing: 32
        Row {
            spacing: 48
            Rows { property string cellId: "Deck / status row, folded at 1200"; w: 1200; label: "Status row, folded form at its narrowest, 1200 px (the views in one View menu, no zoom slider)" }
            Rows { property string cellId: "Deck / status row, compact at 880"; w: 880; label: "Compact form at its narrowest, 880 px (Add images as its glyph)" }
        }
        Rows { property string cellId: "Deck / status row, narrow at 664"; w: 664; label: "Narrow form at the 960 x 540 window's canvas, 664 px (Before and Protected areas in the View menu, the zoom as its glyph)" }
        Row {
            spacing: 48
            Column {
                spacing: 8
                property string cellId: "Deck / message lines at 264"
                AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "Message lines under a 264 px control" }
                AeText { objectName: "boardLabel"; role: "meta"; width: 296; wrapMode: Text.Wrap; elide: Text.ElideNone
                         text: "Limits (the run goes ahead) in text2 with the warning glyph; refusals (the request can't be made as asked) in danger." }
                Rectangle {
                    width: 296; height: lineCol.height + 24; color: Ae.panel
                    Column {
                        id: lineCol
                        x: 16; y: 12; spacing: 12
                        Repeater { model: b.lines.length
                            AeMessageLine { required property int index; width: 264; text: b.lines[index][0]; kind: b.lines[index][1] } }
                    }
                }
            }
            Column {
                spacing: 8
                property string cellId: "Deck / mode rows at 264"
                AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "Mode rows: job lines, a limit, a check, a reason" }
                AeText { objectName: "boardLabel"; role: "meta"; width: 296; wrapMode: Text.Wrap; elide: Text.ElideNone
                         text: "Every row is one line on the 64 px pitch: a line longer than the row's 220 px takes its one-line form and the whole sentence moves to the tooltip, so none moves. Turbo is the demo fixture (W8): its time is the estimator's placeholder." }
                Rectangle {
                    width: 296; height: modeCol.height + 16; color: Ae.panel
                    Column {
                        id: modeCol
                        x: 16; y: 8
                        AeModeRow { mode: "standard"; jobLine: "Finals. Every Look, 2× to 8×."; time: "about 2 h 45 min" }
                        AeModeRow { mode: "fast"; jobLine: "Drafts. Light and Default, 2× only."; time: "about 52 min" }
                        AeModeRow { mode: "turbo"; jobLine: "Large batches. Fastest."; jobTip: "Small texture and colour shifts against Redux and Bolt. 2× only. Default Look."; time: "Estimating…" }
                        AeModeRow { mode: "fast"; error: true; errorText: "3 of 1,248 checked images are over 9 MP and stay in Redux."; lineShort: "3 images over 9 MP stay in Redux."; time: "about 4 h 10 min" }
                        AeModeRow { mode: "standard"; error: true; errorKind: "refused"; errorText: "8× would pass 150 MP for 2 images."; time: "about 3 h 5 min" }
                        AeModeRow { mode: "fast"; busy: true }
                        AeModeRow { mode: "fast"; disabled: true; disabledLine: Ae.say.repairShort; disabledReason: Ae.modeUnusable("fast"); ownTip: false }
                    }
                }
            }
            Column {
                spacing: 8
                property string cellId: "Deck / record and cost band"
                AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "Made with, the engine's five areas; the cost band's lines" }
                Rectangle {
                    width: 296; height: rec.height + 24; color: Ae.panel
                    AeRecord {
                        id: rec
                        x: 16; y: 12
                        rows: [{ label: "Mode", mark: "standard", value: "4×" }, { label: "Look", value: "Default" },
                               { label: "Protected areas", list: b.engine.protectAll }, { label: "Output", value: Ae.sizeLine(15360, 9600) },
                               { label: "Took", value: "1 h 12 min 40 s" }]
                    }
                }
                Column {
                    spacing: 8
                    Repeater { model: b.costLines.length
                        AeCostBand { required property int index; line1: b.costLines[index][0]; line2: b.costLines[index][1]; error: index >= 3 && index <= 5
                                     stopped: b.costLines[index][2] === "stopped" } }
                    // a batch's states, the longest count among them
                    Repeater { model: b.batchStates.length
                        AeCostBand { required property int index; busy: b.batchStates[index].busy; batchState: b.batchStates[index].s; waiting: b.batchStates[index].n || 0 } }
                }
            }
            Column {
                spacing: 8
                property string cellId: "Deck / chip and toasts"
                AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "The fallback chip in a 240 px pane; toasts at 632 px" }
                AeViewerPane { width: 240; height: 150; source: b.imgs.length ? b.imgs[0] : ""; error: true }
                Repeater { model: b.toasts.length
                    AeToast { required property int index; maxWidth: 632; text: b.toasts[index]; actionText: index < 2 || index === 3 ? "Undo" : "" } }
            }
        }
        Row {
            spacing: 48
            Column {
                spacing: 8
                property string cellId: "Deck / dialogs at 440"
                AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "Dialog messages at 440 px" }
                Row {
                    spacing: 24
                    AeDialog { title: "Stop the batch?"; message: "Finished images stay. 8 queued images stay in the list, not started."
                               actions: [{ text: "Keep working", kind: "secondary" }, { text: "Stop batch", kind: "danger" }]; focusIndex: 0 }
                    AeDialog { title: Ae.stillUpscaling(8); message: "4 of 12 done. The rest finish around 1:25 am tomorrow."
                               actions: [{ text: "Keep open", kind: "secondary" }, { text: "Stop and close", kind: "danger" }, { text: "Finish in the background", kind: "primary" }] }
                }
            }
            Column {
                spacing: 8
                property string cellId: "Deck / table status cells, compact at 984"
                AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "Table status cells, compact set at 984 px, its narrowest (cause first, Failed as the glyph; the whole sentence in the tooltip)" }
                AeTableRow { width: 984; compact: true; name: "Sample05_House_Exterior-Dusk_View-01_REV-D.jpg"; thumb: b.imgs.length ? b.imgs[0] : ""; scale: "4×"; output: "15,360 × 9,600"; mode: "standard"; look: "Extreme"; error: true; statusWord: Ae.say.driveFullCell; statusSentence: Ae.say.driveFull }
                AeTableRow { width: 984; compact: true; name: "Sample01_Courtyard-Pool_Day_View-03_REV-B.png"; thumb: b.imgs.length > 1 ? b.imgs[1] : ""; scale: "2×"; output: "7,680 × 4,800"; mode: "fast"; look: "Light"; error: true; statusWord: Ae.say.outOfMemoryCell; statusSentence: "Failed. GPU 2 ran out of graphics memory during the detail pass." }
                AeTableRow { width: 984; compact: true; name: "Sample01_Courtyard-Pool_Dusk_View-04_REV-A.png"; thumb: b.imgs.length > 2 ? b.imgs[2] : ""; scale: "2×"; output: "7,680 × 4,800"; mode: "standard"; look: "Default"; status: "resume"; statusWord: "Will resume"; measure: "detail 31 %"; statusSentence: "Will resume at the detail pass, 31 %." }
                AeTableRow { width: 984; compact: true; name: "Sample01_Courtyard-Pool_Night_View-05_REV-A.png"; thumbState: "unreadable"; scale: "2×"; output: ""; mode: "standard"; look: "Default" }
                AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "The same, in the two-line list at 664 px" }
                AeTableRow { width: 664; list: true; name: "Sample05_House_Exterior-Dusk_View-01_REV-D.jpg"; thumb: b.imgs.length ? b.imgs[0] : ""; scale: "4×"; output: "15,360 × 9,600"; mode: "standard"; look: "Extreme"; error: true; statusWord: Ae.say.driveFullCell; statusSentence: Ae.say.driveFull }
                AeTableRow { width: 664; list: true; name: "Sample01_Courtyard-Pool_Day_View-03_REV-B.png"; thumb: b.imgs.length > 1 ? b.imgs[1] : ""; scale: "2×"; mode: "fast"; look: "Light"; error: true; statusWord: Ae.say.outOfMemoryCell; statusSentence: "Failed. GPU 2 ran out of graphics memory during the detail pass." }
                AeTableRow { width: 664; list: true; name: "Sample01_Courtyard-Pool_Dusk_View-04_REV-A.png"; thumb: b.imgs.length > 2 ? b.imgs[2] : ""; scale: "2×"; mode: "standard"; look: "Default"; status: "resume"; statusWord: "Will resume"; measure: "detail 31 %"; statusSentence: "Will resume at the detail pass, 31 %." }
                AeTableRow { width: 664; list: true; name: "Sample01_Courtyard-Pool_Night_View-05_REV-A.png"; thumbState: "unreadable"; scale: "2×"; mode: "standard"; look: "Default" }
            }
        }
    }
}
