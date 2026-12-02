import QtQuick
import "../../ui/qml/ae"

// The stress board (P8, P9): the longest real content each component meets, at its
// real width. The census measures every word here: an error or a limit must never be cut, and no word may leave the
// control or the column that owns it; values that may elide put their whole text in the tooltip and the accessible
// name, and the board shows that tooltip where it matters.
Board {
    id: b
    title: "Stress board: the longest real content at the real widths"
    note: "Long names, long values, long limits and long failures, with the engine's own protected areas. Errors, limits and the record's values wrap and are never cut; a name or a path that elides keeps its words in its tooltip and accessible name; a danger word is never cut. The census fails any word that runs past any control that holds it, any float over words that are not its own, and any busy or error state that draws nothing."
    readonly property var imgs: typeof boardImages !== "undefined" ? boardImages : []
    Column {
        spacing: 32
        Row {
            spacing: 120
            Column {
                spacing: 12
                property string cellId: "Stress / panel, 264 px"
                AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "Panel controls at 264 px" }
                Rectangle {
                    width: 296; height: panelCol.height + 92; color: Ae.panel
                    Column {
                        id: panelCol; x: 16; y: 12; spacing: 12
                        AeModeRow { mode: "fast"; error: true; errorText: "3 of 1,248 checked images are over 9 MP and stay in Redux."; lineShort: "3 images over 9 MP stay in Redux."; limitsTip: "Light and Default, 2× only, images up to about 9 MP."; time: "about 4 h 10 min" }
                        AeModeRow { mode: "fast"; disabled: true; disabledLine: Ae.say.repairShort; disabledReason: Ae.modeUnusable("fast"); showTip: true }
                        Item { width: 1; height: 112 }   // room for its four-line tooltip and the tooltip's shadow
                        AeSegmented { cells: [{ text: "2×" }, { text: "4×" }, { text: "6×" }, { text: "8×" }]; current: 3; label: "Scale"; reserveLine: true; error: true; errorText: "8× would pass 150 MP for 2 of the 1,248 checked images. Use 6× for those." }
                        AeDisclosureRow { label: "Protected areas"; list: b.engine.protectAll; showTip: true }
                        Item { width: 1; height: 56 }    // room for the whole list in its tooltip
                        AeWell { label: "Output"; value: "30,720 × 19,200"; unit: "px"; error: true; errorText: "8× would pass 150 MP. Use 6× or less." }
                        AeField { label: "Save to"; text: "\\\\" + "fileserver\\Projects\\Sample05 House\\Client Delivery\\2026-11-17 Final Round\\Enhanced"; path: true; showTip: true }
                        Item { width: 1; height: 76 }    // room for the whole path in its tooltip (it wraps at 280)
                        AeSelect { label: "Preset"; valueText: "Sample05 exteriors, planting kept, A0 print"; showTip: true }
                    }
                }
            }
            Column {
                spacing: 12
                property string cellId: "Stress / Made with"
                AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "Made with, long values: a failed write and a saved result" }
                Rectangle {
                    width: 296; height: rec.height + 24; color: Ae.panel
                    // a write that failed has no file to name
                    AeRecord {
                        id: rec
                        x: 16; y: 12
                        error: true
                        statusText: Ae.say.driveFull
                        rows: [{ label: "Mode", mark: "standard", value: "4×" }, { label: "Look", value: "Default" },
                               { label: "Protected areas", list: b.engine.protectAll },
                               { label: "Output", value: Ae.sizeLine(15360, 9600) }]
                        actions: [{ text: "Try again", kind: "secondary" }, { text: "Choose another folder…", kind: "quiet" }]
                    }
                }
                Rectangle {
                    width: 296; height: rec2.height + 24; color: Ae.panel
                    // the name the service writes: <stem>_cu<F>x<suffix><ext> (service/images.py output_candidates);
                    // Redux has no suffix, Bolt "_bolt", and a taken name takes the next free number
                    AeRecord {
                        id: rec2
                        x: 16; y: 12
                        rows: [{ label: "Mode", mark: "fast", value: "2×" }, { label: "Look", value: "Light" },
                               { label: "Output", value: Ae.sizeLine(7680, 4800) },
                               { label: "Saved as", value: "Sample05_House_Exterior-Dusk_Garden-Terrace_View-01_REV-D_cu2x_bolt_2.png", file: true }]
                        actions: [{ text: "Upscale again in Redux", kind: "secondary" }]
                    }
                }
            }
            Column {
                spacing: 12
                property string cellId: "Stress / floats"
                AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "Floats with long words" }
                Rectangle {
                    width: 560; height: 460; color: Ae.canvas
                    AeToast { x: 16; y: 16; maxWidth: 528; text: "Removed 248 images from Sample05 House. Their results stay in the Enhanced folder."; actionText: "Undo" }
                    AeChip { x: 16; y: 80; maxWidth: 528; text: Ae.joinLabels(["Result", "Redux 4×", "Default", "Protecting " + String(b.engine.protectDefault[0] || "").toLowerCase()].concat(b.engine.protectDefault.slice(1))) }
                    AeMenu {
                        x: 16; y: 136
                        highlighted: 1
                        model: [{ text: "Use these settings for the 1,248 checked images", key: "Ctrl+Shift+U" },
                                { text: "Upscale again in Redux", disabled: true, reason: "Running images keep their settings. Stop them first." },
                                { text: "Remove", key: "Delete", danger: true }]
                    }
                }
            }
        }
        Column {
            spacing: 12
            property string cellId: "Stress / table rows"
            AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "Table rows with long names and long failures (full set at 1400 px, its narrowest; compact at 984 px, its narrowest; the list at 664 px). Each row knows its neighbours, so a cut name keeps the word that tells it apart." }
            AeTableRow { width: 1400; checked: true; thumb: b.imgs.length ? b.imgs[0] : ""; name: "Sample05_House_Exterior-Dusk_Garden-Terrace_Client-Round-3_View-01_REV-D_final-final.jpg"; neighbours: ["", "Sample01_Courtyard-Pool_Dusk_Client-Round-2_View-04_REV-A.png"]; note: "from Client Delivery 2026-11-17"; input: "3,840 × 2,400"; scale: "4×"; output: "15,360 × 9,600"; mode: "standard"; look: "Extreme"; error: true; statusWord: Ae.say.driveFullCell; statusSentence: Ae.say.driveFull; time: ""; showTip: true }
            Item { width: 1; height: 136 }   // room for the row's tooltip: the whole name, the note and the sentence, one per line
            AeTableRow { width: 1400; checked: true; thumb: b.imgs.length > 1 ? b.imgs[1] : ""; name: "Sample01_Courtyard-Pool_Dusk_Client-Round-2_Garden-Terrace-Wide_View-04_REV-A.png"; neighbours: ["Sample01_Courtyard-Pool_Day_Client-Round-2_Garden-Terrace-Wide_View-03_REV-B.png", "Sample01_Courtyard-Pool_Night_Client-Round-2_Garden-Terrace-Wide_View-05_REV-A.png"]; note: "from Client Delivery 2026-11-17"; input: "3,500 × 2,188"; scale: "2×"; output: "7,000 × 4,376"; mode: "standard"; look: "Default"; status: "done"; time: "took 13 min" }
            AeTableRow { width: 1400; checked: true; thumbState: "unreadable"; name: "Sample01_Courtyard-Pool_Night_Client-Round-2_Garden-Terrace-Wide_View-05_REV-A.png"; neighbours: ["Sample01_Courtyard-Pool_Dusk_Client-Round-2_Garden-Terrace-Wide_View-04_REV-A.png", "Sample01_Courtyard-Pool_Day_Aerial-Overview_View-03_REV-B.png"]; scale: "2×"; mode: "standard"; look: "Default"; time: ""; showTip: true }
            Item { width: 1; height: 96 }
            AeTableRow { width: 984; compact: true; checked: true; thumb: b.imgs.length > 2 ? b.imgs[2] : ""; name: "Sample01_Courtyard-Pool_Day_Aerial-Overview_Client-Round-2_View-03_REV-B.png"; neighbours: ["Sample01_Courtyard-Pool_Night_Client-Round-2_Garden-Terrace-Wide_View-05_REV-A.png", "Sample01_Courtyard-Pool_Dusk_View-04_REV-A.png"]; scale: "2×"; output: "7,680 × 4,800"; mode: "fast"; look: "Light"; status: "limit"; statusWord: "Over 9 MP"; measure: "in Redux"; statusSentence: "Over 9 MP, so it runs in Redux instead of Bolt."; time: "about 9 min" }
            AeTableRow { width: 984; compact: true; chosen: true; busy: true; thumb: b.imgs.length > 1 ? b.imgs[1] : ""; name: "Sample01_Courtyard-Pool_Dusk_View-04_REV-A.png"; scale: "2×"; output: "7,680 × 4,800"; mode: "standard"; look: "Default"; statusWord: "GPU 1 + 2"; measure: "detail 64 %"; statusSentence: "GPU 1 and GPU 2, adding detail, pass 2 of 2, 64 %"; progress: 0.64; passBoundary: 0.5; time: "about 1 h 12 min left" }
            AeTableRow { width: 984; compact: true; checked: true; thumbState: "loading"; name: "Sample01_Courtyard-Pool_Detail_View-07_REV-A.png"; scale: "2×"; output: "7,680 × 4,800"; mode: "fast"; look: "Default"; status: "queued"; measure: "3rd"; time: "about 8 min" }
            AeTableRow { width: 664; list: true; checked: true; thumb: b.imgs.length ? b.imgs[0] : ""; name: "Sample05_House_Exterior-Dusk_Garden-Terrace_Client-Round-3_View-01_REV-D_final-final.jpg"; neighbours: ["", "Sample05_House_Exterior-Day_Garden-Terrace_Client-Round-3_View-02_REV-D_final-final.jpg"]; scale: "4×"; mode: "standard"; look: "Extreme"; error: true; statusWord: Ae.say.driveFullCell; statusSentence: Ae.say.driveFull; time: "" }
            AeTableRow { width: 664; list: true; checked: true; thumb: b.imgs.length > 1 ? b.imgs[1] : ""; name: "Sample05_House_Exterior-Day_Garden-Terrace_Client-Round-3_View-02_REV-D_final-final.jpg"; neighbours: ["Sample05_House_Exterior-Dusk_Garden-Terrace_Client-Round-3_View-01_REV-D_final-final.jpg", ""]; scale: "2×"; mode: "standard"; look: "Default"; status: "queued"; measure: "2nd"; time: "about 1 h 12 min" }
        }
        Column {
            spacing: 12
            property string cellId: "Stress / status row"
            AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "Status row, compact (984 px), a long failure with its recovery and a four-digit count" }
            AeStatusRow { width: 984; count: "2 of 1,248 done"; middle: "failure"; words: "GPU 2 ran out of graphics memory during the detail pass of Sample05_House_Exterior-Dusk."; shortWords: Ae.say.outOfMemoryCell; actions: [{ text: Ae.say.lessMemory, shortText: Ae.say.lessMemoryShort }] }
            AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "Status row, folded form at its narrowest (1200 px): the copy deck's failure keeps its whole sentence and takes the recovery's short words" }
            AeStatusRow { width: 1200; count: "12 images"; middle: "failure"; words: "GPU 2 ran out of graphics memory during the detail pass."; shortWords: Ae.say.outOfMemoryCell; actions: [{ text: Ae.say.lessMemory, shortText: Ae.say.lessMemoryShort }] }
            AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "Status row, narrow (664 px), the longest count: a batch of five digits, running" }
            AeStatusRow { width: 664; count: "1,248 of 12,480 done"; middle: "stage"; words: "Adding detail, pass 2 of 2"; shortWords: "Detail, pass 2 of 2"; progress: 0.64; passBoundary: 0.5 }
            AeStatusRow { width: 664; count: "1,248 of 12,480 done"; middle: "failure"; words: Ae.say.engineStopped; shortWords: Ae.say.engineStoppedShort; actions: [{ text: "Restart engine" }] }
            AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "Viewer panes at the narrowest Compare width (four panes at 1280 x 800: 240 px) and at the compact state's 332 px" }
            Row {
                spacing: 24
                AeViewerPane { width: 240; height: 150; source: b.imgs.length ? b.imgs[0] : ""; error: true }
                AeViewerPane { width: 332; height: 208; source: b.imgs.length ? b.imgs[0] : ""; error: true }
                AeViewerPane { width: 332; height: 208; source: b.imgs.length ? b.imgs[0] : ""; busy: true }
            }
        }
    }
}
