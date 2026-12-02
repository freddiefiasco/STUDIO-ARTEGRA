import QtQuick
import "../../ui/qml/ae"

Board {
    id: b
    title: "Panel: mode rows, Made with record, navigator, cost band, commit band, progress bar"
    readonly property string img: typeof boardImages !== "undefined" && boardImages.length ? boardImages[0] : ""
    Column {
        spacing: 40
        StateGrid {
            title: "Mode row"
            note: "64 px pitch on every row, one line under the name: a line longer than the row's 220 px takes its one-line form and the whole sentence moves to the tooltip, so a limit, Turbo's job line or a disabled row's fix never moves the rows under it; panel content width 264. Chosen: raised body and the 2 px accent bar at its left edge (NE1). Times come from the estimator; \"Estimating…\" until it has one. Error is a limit that bites for the checked images, in the limit kind (text2 and the warning glyph) it takes everywhere; a refusal (Redux's 150 MP cap) is danger, as under the scale control. The line under the name is never cut. Busy always says what it waits for. The last three columns show how the NE1 bar meets the inset focus ring (it stops at the ring's outer edge), that a chosen row keeps its one raised body when hovered (it is already lit, and a second body would be a hover cue it does not need), and busy with keyboard focus. The rows are one radio group for the keyboard: one Tab stop, Up and Down between rows."
            component: Component { AeModeRow {} }
            states: Ae.stateNames.concat(["chosenFocus", "chosenHover", "busyFocus"])
            cellW: 296
            cellH: 112
            variants: [
                { label: "Redux", props: { mode: "standard", jobLine: "Finals. Every Look, 2× to 8×.", time: "about 2 h 45 min", disabledLine: Ae.say.repairShort },
                  reason: Ae.modeUnusable("standard"),
                  errorText: "8× would pass 150 MP for 2 images.", limitsTip: "Every Look, 2× to 8×. Results up to 150 MP.",
                  perState: { busy: { busyText: "Checking Redux's files…" }, error: { errorKind: "refused" } } },
                { label: "Bolt", props: { mode: "fast", jobLine: "Drafts. Light and Default, 2× only.", time: "about 52 min", disabledLine: Ae.say.repairShort },
                  reason: Ae.modeUnusable("fast"),
                  errorText: "1 of 4 is over 9 MP and stays in Redux.",
                  // the limit's glyph leads its line, so the whole sentence takes the row's one-line
                  // form, as the panel sets it, and the sentence moves to the tooltip
                  perState: { busy: { busyText: "Checking Bolt's files…" }, error: { time: "about 31 min", lineShort: "1 of 4 stays in Redux.", limitsTip: "Light and Default, 2× only, images up to about 9 MP." } } },
                { label: "Bolt, dimmed (opens to read)", props: { mode: "fast", jobLine: "Drafts. Light and Default, 2× only.", time: "", dimmed: true, dimmedText: "All 4 checked images are over 9 MP." },
                  notUsed: { disabled: "see the Bolt row.", chosen: "a dimmed mode can be opened, not chosen for these images.", busy: "see the Bolt row.", error: "see the Bolt row.", chosenFocus: "as chosen.", chosenHover: "as chosen.", busyFocus: "see the Bolt row." } },
                { label: "Turbo (a demo fixture, W8: its limit and time are stand-ins until the turbo lane lands)", props: { mode: "turbo", jobLine: "Large batches. Fastest.", jobTip: "Small texture and colour shifts against Redux and Bolt. 2× only. Default Look.", limitsTip: "2× only. Default Look.", time: "Estimating…", disabledLine: Ae.say.repairShort },
                  reason: Ae.modeUnusable("turbo"),
                  errorText: "2 of 12 stay in Redux for their Look.", perState: { busy: { busyText: "Checking Turbo's files…" } } }
            ]
        }
        StateGrid {
            title: "Made with (record)"
            note: "Read-only rows from the service's effective record, actions at its foot. Every value wraps at its words and is never cut (Protect lists the engine's own areas). Running images show what they run with; a failed one says how it failed. Drafts add Upscale again in Redux."
            component: Component { AeRecord {} }
            cellW: 296
            cellH: 312
            states: ["rest", "busy", "error"]
            variants: [
                { label: "Redux final, and a Bolt draft",
                  props: { rows: [{ label: "Mode", mark: "standard", value: "2×" }, { label: "Look", value: "Default" }, { label: "Creativity", value: "50" },
                                  { label: "Resemblance", value: "60" }, { label: "Restoration", value: "35" }, { label: "Protected areas", list: b.engine.protectDefault },
                                  { label: "Output", value: Ae.sizeLine(7680, 4800) }, { label: "Saved as", value: "Sample05_House_Exterior-Dusk_View-01_REV-D_cu2x.png", file: true }, { label: "Took", value: "11 min 40 s" }],
                           actions: [{ text: "Upscale again…", kind: "secondary" }, { text: "Use these settings", kind: "quiet" }] },
                  perState: { busy: { statusText: "Adding detail, pass 2 of 2", actions: [{ text: "Stop this image", kind: "secondary" }],
                                       rows: [{ label: "Mode", mark: "fast", value: "2×" }, { label: "Look", value: "Light" }, { label: "Output", value: Ae.sizeLine(7680, 4800) }, { label: "On", value: "GPU 1 + 2" }] },
                              error: { statusText: "GPU 2 ran out of graphics memory during the detail pass.", actions: [{ text: Ae.say.lessMemory, kind: "secondary" }, { text: "Upscale again in Redux", kind: "quiet" }],
                                       rows: [{ label: "Mode", mark: "fast", value: "2×" }, { label: "Look", value: "Default" }, { label: "Output", value: Ae.sizeLine(7680, 4800) }] } } }
            ]
        }
        StateGrid {
            title: "Navigator"
            note: "150 tall, the whole image on the canvas tone, the view box as a 1 px light line beside a 1 px dark one. Arrow keys move the box. Absent on the import page."
            component: Component { AeNavigator {} }
            cellW: 328
            cellH: 176
            padX: 16
            states: ["rest", "pressed", "focus", "busy", "error"]
            variants: [ { label: "16:10 render", props: { source: img, view: Qt.rect(0.42, 0.30, 0.34, 0.34) } } ]
        }
        StateGrid {
            title: "Cost band"
            note: "48 tall, the panel's full width, band body, square. Line 1 13/400 text1, line 2 12/400 text2. Pause and the batch menu only while a batch runs."
            component: Component { AeCostBand {} }
            cellW: 328
            cellH: 72
            states: ["rest", "busy", "error", "disabled"]
            variants: [
                { label: "12 images, two cards", props: { line1: "About 2 h 45 min for 12 images", line2: "Done around 9:40 pm if started now" },
                  perState: { busy: { line1: "About 5 h 30 min left", line2: "Done around 1:25 am tomorrow" },
                              error: { line1: Ae.say.engineWaiting, line2: Ae.engineAwayLine(8) },
                              disabled: { line1: Ae.say.noneReady, line2: Ae.say.checkReady } } },
                { label: "A limit counts", props: { line1: "3 in Bolt, 1 in Redux (over 9 MP)", line2: "About 1 h 10 min, done around 7:55 pm" },
                  perState: { busy: { line1: "About 40 min left", line2: "Done around 8:35 pm" },
                              error: { line1: "GPU 1 is off for this batch", line2: "GPU 2 carries on, about 2 h 5 min left" },
                              disabled: { line1: Ae.say.runningLocked, line2: Ae.say.checkReady } } }
            ]
        }
        StateGrid {
            title: "Cost band: a batch's states"
            // every batch state the band says, staged as it runs (a running batch is busy, so
            // Pause and the batch menu show), with Pause's reason where it can't be used, at 100 and 125 %
            note: "None of these states shows a finish time: it is false while the batch is paused or not yet known (the census fails a clock time drawn in one). "
                  + "Pause can't be used while the batch pauses or stops, and says why. Paused says what waits, and Resume is a button that says its word. "
                  + "Before a run, short graphics memory says what may fail beside its one-press fix. The band's lines take no closing full stop."
            component: Component { AeCostBand {} }
            states: ["rest"]
            cellW: 480             // room for Pause's reason, which opens under Pause, inside the cell
            cellH: 72
            variants: [
                { label: "Estimating (before a run)", props: { batchState: "estimating" } },
                { label: "Low graphics memory (before a run)", props: { batchState: "tightMemory", tightScale: "4×" } },
                { label: "Pausing: Pause unavailable, with its reason", props: { busy: true, batchState: "pausing", forcePauseTip: true }, cellH: 124 },
                { label: "Paused, 8 waiting", props: { busy: true, batchState: "paused", waiting: 8 } },
                { label: "Paused, the longest count", props: { busy: true, batchState: "paused", waiting: 12480 } },
                { label: "Stopping: Pause unavailable, with its reason", props: { busy: true, batchState: "stopping", forcePauseTip: true }, cellH: 124 }
            ]
        }
        StateGrid {
            title: "Commit band"
            note: "48 tall, the panel's full width, square, flush with the foot: the one large white in the window. One action, through the Upscale dialog. Disabled, it gives up its white and says only \"Upscale\"; its reason is its tooltip, and the cost band above says it in words."
            component: Component { AeCommitBand {} }
            cellW: 328
            cellH: 104
            variants: [
                { label: "Upscale N images", props: { text: "Upscale 4 images at 2×" }, reason: Ae.say.noneReady,
                  notUsed: { chosen: "the commit has one meaning and no on state.", busy: "the Upscale dialog opens at once. A running batch shows in the cost band.", error: "refusals are said in the cost band, before the run." },
                  perState: { disabled: { text: "Upscale" } } },
                { label: "While running, Protect workspace", props: { text: "Upscale 3 more images" }, reason: Ae.say.noneReady,
                  perState: { chosen: { text: "Done" }, disabled: { text: "Upscale more" } },
                  notUsed: { busy: "as above.", error: "as above." } }
            ]
        }
        StateGrid {
            title: "Progress bar"
            note: "2 device px, accent fill, trackRest on panel and band, trackRaised on a selected (raised) row, a 1 px tick at the pass boundary. Linear 250 ms, never backwards."
            component: Component { AeProgressBar {} }
            cellW: 200
            cellH: 44
            states: ["rest", "busy", "error"]
            variants: [
                { label: "On the panel, two passes", props: { value: 0.64, passBoundary: 0.5, width: 168 }, perState: { busy: { value: 0.31 }, error: { value: 0.31 } } },
                { label: "On a selected row", ground: Ae.raised, props: { value: 0.64, passBoundary: 0.5, onRaised: true, width: 168 }, perState: { busy: { value: 0.31 }, error: { value: 0.31 } } }
            ]
        }
    }
}
