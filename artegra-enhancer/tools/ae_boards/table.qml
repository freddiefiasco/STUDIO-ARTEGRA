import QtQuick
import "../../ui/qml/ae"

Board {
    title: "File table: the table, header cells, rows (full and compact sets), version rows, status cells, scroll bar"
    // captions print the widths the rows use (Ae.tableFull, Ae.tableCompact), so they cannot drift (P10)
    function widths(cols) {
        return cols.map(function (c) {
            var n = c[0] === "check" ? "check" : (c[0] === "end" ? "end" : c[2])
            return n + " " + (c[1] > 0 ? c[1] : "(the rest)")
        }).join(", ")
    }
    readonly property var imgs: typeof boardImages !== "undefined" ? boardImages : []
    function im(i) { return imgs.length ? imgs[i % imgs.length] : "" }
    // the names of the rows above and below, so a cut name keeps the word that tells it from them
    readonly property var near: ["Sample05_House_Exterior-Day_View-00_REV-D.jpg", "Sample05_House_Interior-Living_View-02_REV-A.jpg"]
    readonly property var rowFull: ({ width: 1400, checked: true, thumb: im(1), name: "Sample05_House_Exterior-Dusk_View-01_REV-D.jpg", neighbours: near, note: "",
        input: "3,840 × 2,400", scale: "2×", output: "7,680 × 4,800", mode: "standard", look: "Default", status: "ready", measure: "", time: "about 14 min" })
    readonly property var rowCompact: ({ width: Ae.tableListBelow, compact: true, checked: true, thumb: im(2), name: "Sample01_Courtyard-Pool_Day_View-03_REV-B.png", neighbours: near,
        scale: "2×", output: "7,680 × 4,800", mode: "fast", look: "Light", status: "limit", statusWord: "Over 9 MP", measure: "in Redux",
        statusSentence: "Over 9 MP, so it runs in Redux instead of Bolt.", time: "about 9 min" })
    readonly property var rowList: ({ width: 664, list: true, checked: true, thumb: im(0), name: "Sample01_Courtyard-Pool_Dusk_Client-Round-2_View-04_REV-A.png",
        neighbours: ["Sample01_Courtyard-Pool_Day_Client-Round-2_View-03_REV-B.png", "Sample01_Courtyard-Pool_Night_Client-Round-2_View-05_REV-A.png"],
        scale: "4×", output: "15,360 × 9,600", mode: "standard", look: "Strong", status: "ready", measure: "", time: "about 31 min" })
    readonly property var rowVersion: ({ width: Ae.tableListBelow, version: true, compact: true, name: "Sample01_Courtyard-Pool_Day_View-03_REV-B_cu2x_bolt.png", note: Ae.say.draftNote,
        scale: "2×", output: "7,680 × 4,800", mode: "fast", look: "Light", status: "done", measure: "", time: "took 6 min" })
    Column {
        spacing: 40
        StateGrid {
            title: "Header cell"
            note: "40 tall, 12/400 text2. A click sorts; the sort shows as a chevron, never as colour. Chosen = the sorted column. Status is a filter menu with counts."
            component: Component { AeTableHeaderCell {} }
            cellW: 184
            cellH: 88
            variants: [
                { label: "Output (sorts)", props: { label: "Output", alignRight: true, width: 128 }, reason: "Sorting waits until the images are added.",
                  notUsed: { busy: "sorting is instant.", error: "sorting cannot fail." } },
                { label: "Status (filter menu)", props: { label: "Status", filter: true, filterValue: "All 12", width: 160 }, reason: "Nothing to filter yet.",
                  perState: { chosen: { filterValue: "Failed 1" } }, notUsed: { busy: "filtering is instant.", error: "filtering cannot fail." } }
            ]
        }
        StateGrid {
            title: "Row, full set (table 1400 px or wider), one state per line"
            note: "Columns: " + widths(Ae.tableFull) + ". The Image column holds a 32 px thumbnail, the name with middle elision and a quiet note. Busy = working (2 px bar at its foot); chosen = the row the canvas shows (raised body, NE1 bar). Rows are never disabled: a running row can still be checked for Save copies, Compare and Remove. A long status elides in its column; the whole status is the row's tooltip and in its accessible name."
            component: Component { AeTableRow {} }
            states: ["rest"]
            cellW: 1432
            cellH: 64
            variants: [
                { label: "Rest", props: rowFull },
                { label: "Hover", props: Object.assign({}, rowFull, { forceHover: true }) },
                { label: "Pressed", props: Object.assign({}, rowFull, { forceHover: true, forcePressed: true }) },
                { label: "Keyboard focus", props: Object.assign({}, rowFull, { forceFocus: true }) },
                { label: "Chosen (the row the canvas shows)", props: Object.assign({}, rowFull, { chosen: true }) },
                { label: "Chosen, with keyboard focus", props: Object.assign({}, rowFull, { chosen: true, forceFocus: true }) },
                { label: "Chosen, hovered (no second body: a chosen row is already lit, and its danger words must keep 4.5:1)", props: Object.assign({}, rowFull, { chosen: true, forceHover: true }) },
                { label: "Busy (working)", props: Object.assign({}, rowFull, { busy: true, measure: "GPU 1, adding detail 64 %", progress: 0.64, passBoundary: 0.5, time: "about 5 min left" }) },
                { label: "Busy and chosen", props: Object.assign({}, rowFull, { busy: true, chosen: true, measure: "GPU 1, adding detail 64 %", progress: 0.64, passBoundary: 0.5, time: "about 5 min left" }) },
                { label: "Busy, with keyboard focus", props: Object.assign({}, rowFull, { busy: true, forceFocus: true, measure: "GPU 1, adding detail 64 %", progress: 0.64, passBoundary: 0.5, time: "about 5 min left" }) },
                { label: "Busy and chosen, with keyboard focus", props: Object.assign({}, rowFull, { busy: true, chosen: true, forceFocus: true, measure: "GPU 1, adding detail 64 %", progress: 0.64, passBoundary: 0.5, time: "about 5 min left" }) },
                { label: "Error (failed: the glyph, then the cause)", props: Object.assign({}, rowFull, { error: true, statusWord: Ae.say.outOfMemoryCell, measure: "", statusSentence: "Failed. GPU 2 ran out of graphics memory during the detail pass.", time: "" }) },
                { label: "Error, a long reason (the cell's short form, cause first; the whole sentence in the tooltip)", props: Object.assign({}, rowFull, { error: true, statusWord: Ae.say.driveFullCell, statusSentence: Ae.say.driveFull, time: "", showTip: true }) },
                { label: "Done, with open folder (the note gives way to the name)", props: Object.assign({}, rowFull, { status: "done", measure: "", note: "saved beside it, ending _cu2x", time: "took 13 min" }) },
                { label: "Thumbnail loading (the empty well)", props: Object.assign({}, rowFull, { thumbState: "loading", time: "about 14 min" }) },
                { label: "A file that can't be read (its own status, no input size, out of the ready count)", props: Object.assign({}, rowFull, { thumbState: "unreadable", input: "", output: "", time: "", showTip: true }) }
            ]
        }
        StateGrid {
            title: "Row, compact set (" + Ae.tableListBelow + " to " + Ae.tableFullFrom + " px), and version rows"
            note: "Compact columns: " + widths(Ae.tableCompact) + ". A version row stacks under its source, its name 24 px further in, with no checkbox and no mark before the name; its mode's mark shows once, in the Mode column."
            component: Component { AeTableRow {} }
            states: ["rest"]
            cellW: Ae.tableListBelow + 32
            cellH: 64
            variants: [
                { label: "Compact, a limit bites", props: rowCompact },
                { label: "Compact, chosen and working", props: Object.assign({}, rowCompact, { chosen: true, busy: true, status: "working", statusWord: "GPU 2", measure: "detail 31 %", statusSentence: "GPU 2, adding detail, pass 2 of 2, 31 %", progress: 0.31, passBoundary: 0.5, time: "about 7 min left" }) },
                { label: "Compact, working, with keyboard focus", props: Object.assign({}, rowCompact, { busy: true, forceFocus: true, status: "working", statusWord: "GPU 2", measure: "detail 31 %", statusSentence: "GPU 2, adding detail, pass 2 of 2, 31 %", progress: 0.31, passBoundary: 0.5, time: "about 7 min left" }) },
                { label: "Compact, chosen and working, with keyboard focus", props: Object.assign({}, rowCompact, { chosen: true, busy: true, forceFocus: true, status: "working", statusWord: "GPU 2", measure: "detail 31 %", statusSentence: "GPU 2, adding detail, pass 2 of 2, 31 %", progress: 0.31, passBoundary: 0.5, time: "about 7 min left" }) },
                { label: "Compact, failed", props: Object.assign({}, rowCompact, { error: true, statusWord: Ae.say.outOfMemoryCell, measure: "", statusSentence: "Failed. GPU 2 ran out of graphics memory during the detail pass.", time: "" }) },
                { label: "Compact, the longest Look (the Look stands alone beside the mark)", props: Object.assign({}, rowCompact, { mode: "standard", look: "Extreme", status: "ready", statusWord: "", measure: "", statusSentence: "", time: "about 31 min" }) },
                { label: "Version row, finished draft", props: rowVersion },
                { label: "Version row, hover", props: Object.assign({}, rowVersion, { forceHover: true }) },
                { label: "Version row, will resume", props: Object.assign({}, rowVersion, { status: "resume", statusWord: "Will resume at detail 31 %", showOpenFolder: false, time: "" }) }
            ]
        }
        StateGrid {
            title: "Row, two-line list (under " + Ae.tableListBelow + " px), one state per line"
            note: "Below the supported floor (the 960 x 540 canvas is 664 px) the table is a list: 56 tall, the name and its time over the plan (the mode's mark, the mode, the scale and the Look) and the status cell. The check, thumbnail and end column as in the other sets. Every row state, at 664 px."
            component: Component { AeTableRow {} }
            states: ["rest"]
            cellW: 696
            cellH: 80
            variants: [
                { label: "Rest", props: rowList },
                { label: "Hover", props: Object.assign({}, rowList, { forceHover: true }) },
                { label: "Pressed", props: Object.assign({}, rowList, { forceHover: true, forcePressed: true }) },
                { label: "Keyboard focus", props: Object.assign({}, rowList, { forceFocus: true }) },
                { label: "Chosen", props: Object.assign({}, rowList, { chosen: true }) },
                { label: "Chosen, with keyboard focus", props: Object.assign({}, rowList, { chosen: true, forceFocus: true }) },
                { label: "Busy (working)", props: Object.assign({}, rowList, { busy: true, statusWord: "GPU 1", measure: "detail 64 %", statusSentence: "GPU 1, adding detail, pass 2 of 2, 64 %", progress: 0.64, passBoundary: 0.5, time: "about 5 min left" }) },
                { label: "Busy, with keyboard focus", props: Object.assign({}, rowList, { busy: true, forceFocus: true, statusWord: "GPU 1", measure: "detail 64 %", statusSentence: "GPU 1, adding detail, pass 2 of 2, 64 %", progress: 0.64, passBoundary: 0.5, time: "about 5 min left" }) },
                { label: "Busy and chosen, with keyboard focus", props: Object.assign({}, rowList, { busy: true, chosen: true, forceFocus: true, statusWord: "GPU 1", measure: "detail 64 %", statusSentence: "GPU 1, adding detail, pass 2 of 2, 64 %", progress: 0.64, passBoundary: 0.5, time: "about 5 min left" }) },
                { label: "Error (failed)", props: Object.assign({}, rowList, { error: true, statusWord: Ae.say.driveFullCell, statusSentence: Ae.say.driveFull, time: "" }) },
                { label: "Done, with open folder", props: Object.assign({}, rowList, { status: "done", time: "took 31 min" }) },
                { label: "Thumbnail loading", props: Object.assign({}, rowList, { thumbState: "loading" }) },
                { label: "A file that can't be read", props: Object.assign({}, rowList, { thumbState: "unreadable", time: "" }) },
                { label: "Version row", props: Object.assign({}, rowList, { version: true, name: "Sample01_Courtyard-Pool_Dusk_Client-Round-2_View-04_REV-A_cu4x.png", status: "done", time: "took 31 min" }) }
            ]
        }
        StateGrid {
            id: cellGrid
            title: "Status cell, every status, at the compact column's room"
            // each cell is given the room the compact set gives it (its 200 px
            // column less the 12 px gap), the narrowest a row gives; the caption prints it and the measured word space
            readonly property int cellRoom: Ae.columnWidth(Ae.tableCompact, "status") - Ae.sp12
            note: "A glyph, a word and one measure, never colour alone; glyph and tone by kind (Ae.kinds). Each cell has "
                  + cellRoom + " px, the room the compact set's " + Ae.columnWidth(Ae.tableCompact, "status") + " px column gives it. "
                  + "The word and its measure are one phrase a word space apart (" + cellProbe.wordSpace.toFixed(1) + " px at 13 px), "
                  + "the word in text1 and the measure in text2: a comma after the word, 'at' for a stop or a resume, nothing for Saving; "
                  + "the comma is drawn only with its measure. A measure that ends in a figure loses its leading words first when its room is short. "
                  + "Ready has the empty ring; the clock is Queued's. Done is a check, never green. A failure is the X and its cause in danger; "
                  + "a refused plan (Too large for 4×) is the warning glyph in danger, as under the scale control; a file the app can't use or read is the warning glyph in text2. "
                  + "The whole sentence is the row's tooltip and accessible name. The last line is the cell with no width set: it takes its own size from its parts."
            component: Component { AeStatusCell {} }
            states: ["rest"]
            cellW: 240
            cellH: 40
            ground: Ae.panel
            variants: [
                { label: "Ready", props: { status: "ready", width: cellGrid.cellRoom } },
                { label: "Queued", props: { status: "queued", measure: "3rd", width: cellGrid.cellRoom } },
                { label: "Waiting (a held queue): memory", props: { status: "waiting", word: Ae.say.waitingMemory, width: cellGrid.cellRoom } },
                { label: "Waiting: the engine", props: { status: "waiting", width: cellGrid.cellRoom } },
                { label: "Waiting: the output folder (cut between words; whole in the tooltip)", props: { status: "waiting", word: Ae.say.waitingFolder, width: cellGrid.cellRoom } },
                { label: "Starting (preparing)", props: { status: "starting", width: cellGrid.cellRoom } },
                { label: "Working", props: { status: "working", word: "GPU 1", measure: "adding detail 64 %", width: cellGrid.cellRoom } },
                { label: "Saving (finishing)", props: { status: "saving", measure: "48 MB", width: cellGrid.cellRoom } },
                { label: "Done", props: { status: "done", measure: "saved beside it", width: cellGrid.cellRoom } },
                { label: "Failed (the glyph says Failed; the cause in words)", props: { status: "failed", word: Ae.say.outOfMemoryCell, width: cellGrid.cellRoom } },
                { label: "Stopped while running", props: { status: "stopped", measure: "detail 64 %", width: cellGrid.cellRoom } },
                { label: "Not started (stopped before it began)", props: { status: "notStarted", width: cellGrid.cellRoom } },
                { label: "Will resume", props: { status: "resume", measure: "detail 31 %", width: cellGrid.cellRoom } },
                { label: "A limit bites", props: { status: "limit", word: "Over 9 MP", measure: "in Redux", width: cellGrid.cellRoom } },
                { label: "A file that can't be read", props: { status: "unreadable", width: cellGrid.cellRoom } },
                { label: "Can't use (refused when added)", props: { status: "cantUse", width: cellGrid.cellRoom } },
                { label: "Too large for 4× (a refused plan)", props: { status: "tooLarge", word: Ae.tooLargeCell("4×"), width: cellGrid.cellRoom } },
                { label: "Working, no width set (its own size)", props: { status: "working", word: "GPU 1", measure: "adding detail 64 %" } }
            ]
        }
        AeStatusCell { id: cellProbe; visible: false }
        StateGrid {
            title: "Status in a row: the other states, in the compact set (" + Ae.tableListBelow + " px) and the list (664 px)"
            note: "Starting and Saving are busy rows (the bar at the foot); a held queue says what it waits for; Can't use and Too large for 4× say why in the row's tooltip (shown on the compact rows) and its accessible name; Use 2× is an item of the row's menu, which the Screens role builds. Stopped keeps where it stopped."
            component: Component { AeTableRow {} }
            states: ["rest"]
            cellW: Ae.tableListBelow + 32
            cellH: 64
            variants: [
                { label: "Compact, starting", props: Object.assign({}, rowCompact, { busy: true, status: "starting", statusWord: "", measure: "", statusSentence: "Starting on GPU 1.", progress: 0, time: "about 9 min" }) },
                { label: "Compact, saving", props: Object.assign({}, rowCompact, { busy: true, status: "saving", statusWord: "", measure: "48 MB", statusSentence: "Saving 48 MB.", progress: 1, time: "" }) },
                { label: "Compact, waiting for memory", props: Object.assign({}, rowCompact, { status: "waiting", statusWord: Ae.say.waitingMemory, measure: "", statusSentence: "Waiting for memory. It starts when GPU 2 has room.", time: "about 9 min" }) },
                { label: "Compact, stopped while running", props: Object.assign({}, rowCompact, { status: "stopped", statusWord: "", measure: "detail 64 %", statusSentence: "Stopped at detail 64 %.", time: "" }) },
                { label: "Compact, can't use (no plan: nothing is made from it)", props: Object.assign({}, rowCompact, { showTip: true, checked: false, status: "cantUse", statusWord: "", measure: "", statusSentence: "This image is very large (180 MP). Images up to 150 MP are supported.", output: "", scale: "", time: "" }) },
                { label: "Compact, too large for 4×", props: Object.assign({}, rowCompact, { showTip: true, mode: "standard", look: "Default", scale: "4×", output: "24,000 × 16,000", status: "tooLarge", statusWord: Ae.tooLargeCell("4×"), measure: "", statusSentence: "4× would make 24,000 × 16,000 px, over the 150 MP limit. Use 2× is in the row's menu.", time: "" }) },
                { label: "List, starting", props: Object.assign({}, rowList, { busy: true, status: "starting", statusSentence: "Starting on GPU 1.", progress: 0, time: "about 31 min" }) },
                { label: "List, saving", props: Object.assign({}, rowList, { busy: true, status: "saving", measure: "48 MB", statusSentence: "Saving 48 MB.", progress: 1, time: "" }) },
                { label: "List, waiting for memory", props: Object.assign({}, rowList, { status: "waiting", statusWord: Ae.say.waitingMemory, statusSentence: "Waiting for memory. It starts when GPU 2 has room.", time: "about 31 min" }) },
                { label: "List, stopped while running", props: Object.assign({}, rowList, { status: "stopped", measure: "detail 64 %", statusSentence: "Stopped at detail 64 %.", time: "" }) },
                { label: "List, can't use", props: Object.assign({}, rowList, { checked: false, scale: "", output: "", status: "cantUse", statusSentence: "This image is very large (180 MP). Images up to 150 MP are supported.", time: "" }) },
                { label: "List, too large for 4×", props: Object.assign({}, rowList, { status: "tooLarge", statusWord: Ae.tooLargeCell("4×"), output: "24,000 × 16,000", statusSentence: "4× would make 24,000 × 16,000 px, over the 150 MP limit. Use 2× is in the row's menu.", time: "" }) }
            ]
        }
        Column {
            spacing: 12
            property string cellId: "Table / the table"
            AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "The table (AeTable): header, rows, scroll track; the compact set at 1120 px" }
            AeText { objectName: "boardLabel"; role: "meta"; width: 1120; wrapMode: Text.Wrap; elide: Text.ElideNone
                     text: "The header's widths are the rows' widths, the scroll track's 12 px included, so every right-aligned heading ends where its values end (measured). Check all is mixed while some are checked. The rows are a list view (only visible rows exist); the track shows because there are more rows than fit. Each row knows its neighbours' names, so a cut name keeps the word that tells it apart." }
            AeTable {
                width: 1120
                height: 40 + 6 * 40
                sortKey: "output"
                statusFilter: "All 8"
                rows: [
                    { name: "Sample05_House_Exterior-Dusk_View-01_REV-D.jpg", thumb: im(0), scale: "2×", output: "7,680 × 4,800", mode: "standard", look: "Default", status: "working", busy: true, chosen: true, checked: true, statusWord: "GPU 1", measure: "detail 64 %", progress: 0.64, passBoundary: 0.5, time: "about 5 min left" },
                    { name: "Sample05_House_Exterior-Dusk_View-01_REV-D_cu2x.png", version: true, scale: "2×", output: "7,680 × 4,800", mode: "standard", look: "Default", status: "done", time: "took 13 min" },
                    { name: "Sample05_House_Interior-Living_View-02_REV-A.jpg", thumb: im(1), scale: "2×", output: "7,680 × 4,800", mode: "standard", look: "Default", status: "queued", measure: "2nd", checked: true, time: "about 14 min" },
                    { name: "Sample01_Courtyard-Pool_Day_View-03_REV-B.png", thumb: im(2), scale: "2×", output: "7,680 × 4,800", mode: "fast", look: "Light", status: "failed", error: true, statusWord: Ae.say.outOfMemoryCell, statusSentence: "Failed. GPU 2 ran out of graphics memory during the detail pass.", time: "" },
                    { name: "Sample01_Courtyard-Pool_Dusk_View-04_REV-A.png", thumb: im(0), scale: "4×", output: "15,360 × 9,600", mode: "standard", look: "Strong", status: "ready", time: "about 31 min", hover: true },
                    { name: "Sample01_Courtyard-Pool_Night_View-05_REV-A.png", thumbState: "unreadable", scale: "2×", mode: "fast", look: "Default", time: "" },
                    { name: "Sample01_Courtyard-Pool_Aerial_View-06_REV-A.png", thumb: im(2), scale: "2×", output: "7,680 × 4,800", mode: "fast", look: "Default", status: "ready", time: "about 8 min" },
                    { name: "Sample01_Courtyard-Pool_Detail_View-07_REV-A.png", thumbState: "loading", scale: "2×", output: "7,680 × 4,800", mode: "fast", look: "Default", status: "ready", time: "about 8 min" }
                ]
            }
        }
        Column {
            spacing: 12
            property string cellId: "Table / the table as a list"
            AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "The same table at 664 px: the two-line list" }
            AeTable {
                width: 664
                height: 40 + 4 * 56
                statusFilter: "All 8"
                rows: [
                    { name: "Sample05_House_Exterior-Dusk_View-01_REV-D.jpg", thumb: im(0), scale: "2×", output: "7,680 × 4,800", mode: "standard", look: "Default", status: "working", busy: true, chosen: true, checked: true, statusWord: "GPU 1", measure: "detail 64 %", progress: 0.64, passBoundary: 0.5, time: "about 5 min left" },
                    { name: "Sample05_House_Interior-Living_View-02_REV-A.jpg", thumb: im(1), scale: "2×", output: "7,680 × 4,800", mode: "standard", look: "Default", status: "queued", measure: "2nd", checked: true, time: "about 14 min" },
                    { name: "Sample01_Courtyard-Pool_Day_View-03_REV-B.png", thumb: im(2), scale: "2×", output: "7,680 × 4,800", mode: "fast", look: "Light", status: "failed", error: true, statusWord: Ae.say.outOfMemoryCell, statusSentence: "Failed. GPU 2 ran out of graphics memory during the detail pass.", time: "" },
                    { name: "Sample01_Courtyard-Pool_Night_View-05_REV-A.png", thumbState: "unreadable", scale: "2×", mode: "fast", look: "Default", time: "" },
                    { name: "Sample01_Courtyard-Pool_Aerial_View-06_REV-A.png", thumb: im(2), scale: "2×", output: "7,680 × 4,800", mode: "fast", look: "Default", status: "ready", time: "about 8 min" }
                ]
            }
        }
        // version 6: every form of the table at its own narrowest, the scroll track showing, with
        // Day, Dusk and Night beside each other, a running row that is chosen and has the keyboard, and a failure
        Repeater {
            model: [
                { label: "The full set at its narrowest", w: Ae.tableFullFrom },
                { label: "The compact set at its narrowest", w: Ae.tableListBelow },
                { label: "The two-line list at its widest", w: Ae.tableListBelow - 1 },
                { label: "The two-line list at its narrowest (the 960 x 540 canvas)", w: 664 }
            ]
            Column {
                required property var modelData
                spacing: 12
                property string cellId: "Table / " + modelData.label
                AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: modelData.label + ", " + modelData.w + " px" }
                AeTable {
                    id: formTable
                    width: modelData.w
                    height: 40 + 6 * rowH
                    statusFilter: "All 7"
                    // the running, chosen row has the keyboard; it is the last row in view, so its tooltip (the whole
                    // name) falls below the table, where the board leaves it room
                    focusRow: 5
                    rows: [
                        { name: "Sample05_House_Exterior-Day_View-00_REV-D.jpg", thumb: im(1), input: "3,840 × 2,400", scale: "2×", output: "7,680 × 4,800", mode: "standard", look: "Default", status: "ready", time: "about 14 min" },
                        { name: "Sample05_House_Exterior-Dusk_View-01_REV-D.jpg", thumb: im(0), input: "3,840 × 2,400", scale: "2×", output: "7,680 × 4,800", mode: "standard", look: "Default", status: "queued", measure: "2nd", checked: true, time: "about 14 min" },
                        { name: "Sample01_Courtyard-Pool_Day_Client-Round-2_View-03_REV-B.png", thumb: im(2), input: "3,840 × 2,400", scale: "2×", output: "7,680 × 4,800", mode: "fast", look: "Light", status: "done", time: "took 6 min" },
                        { name: "Sample01_Courtyard-Pool_Dusk_Client-Round-2_View-04_REV-A.png", thumb: im(0), input: "3,840 × 2,400", scale: "2×", output: "7,680 × 4,800", mode: "standard", look: "Default", status: "queued", measure: "3rd", checked: true, time: "about 14 min" },
                        { name: "Sample01_Courtyard-Pool_Night_Client-Round-2_View-05_REV-A.png", thumb: im(1), input: "3,840 × 2,400", scale: "2×", output: "7,680 × 4,800", mode: "fast", look: "Default", status: "failed", error: true, statusWord: Ae.say.driveFullCell, statusSentence: Ae.say.driveFull, time: "" },
                        { name: "Sample01_Courtyard-Pool_Twilight_Client-Round-2_View-08_REV-A.png", thumb: im(2), input: "3,840 × 2,400", scale: "4×", output: "15,360 × 9,600", mode: "standard", look: "Strong", status: "working", busy: true, chosen: true, checked: true, statusWord: "GPU 1", measure: "detail 64 %", statusSentence: "GPU 1, adding detail, pass 2 of 2, 64 %", progress: 0.64, passBoundary: 0.5, time: "about 5 min left" },
                        { name: "Sample01_Courtyard-Pool_Aerial_Client-Round-2_View-06_REV-A.png", thumb: im(1), input: "3,840 × 2,400", scale: "2×", output: "7,680 × 4,800", mode: "fast", look: "Default", status: "ready", time: "about 8 min" }
                    ]
                }
                Item { width: 1; height: 88 }
            }
        }
        StateGrid {
            title: "Scroll bar"
            note: "4 px band track, controlEdge thumb, visible whenever the content overflows; 12 px hit area. Hover lifts the thumb to text2, a drag to text1."
            component: Component { AeScrollBar {} }
            states: ["rest", "hover", "pressed"]
            cellW: 120
            cellH: 132
            variants: [ { label: "Table, 12 of 40 rows", props: { position: 0.2, size: 0.3, height: 104 } } ]
        }
    }
}
