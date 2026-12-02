import QtQuick
import "../../ui/qml/ae"

Board {
    id: b
    title: "Colour sheet: tokens by role, and every text and state-cue pair as drawn, with ratios measured from this picture"
    note: "Each ratio is the most extreme ink pixel found in the sample's box against a ground pixel beside it, read from this PNG (antialiased text can only read lower than its token). Never drawn: text3 on raised (3.87) and controlEdge or trackRest on raised (2.73, 2.58); the renderer searches every board for them."
    readonly property var tokens: [
        ["canvas", "#161616", "the picture's surround; wells, tracks, chips"], ["panel", "#202020", "menu bar, header, panel, status row, table"],
        ["band", "#2A2A2A", "hover bodies, the cost band, secondary buttons"], ["bandHover", "#363636", "secondary hover, 1.19:1 over band"],
        ["bandPressed", "#404040", "docked press, 1.17:1 past bandHover"], ["dangerPressed", "#242424", "docked danger press, darker"],
        ["raised", "#383838", "chosen cell, selected row, chosen mode, on"], ["raisedHover", "#404040", "secondary on a float, hover (added)"],
        ["raisedPressed", "#484848", "secondary on a float, pressed (added)"], ["float", "#262626", "menus, tooltips, dialogs, toasts"],
        ["floatHover", "#303030", "menu item highlight (added)"], ["floatEdge", "#3C3C3C", "the edge of floats and chips"],
        ["line", "#343434", "the one hairline"], ["trackRest", "#767676", "unfilled track on canvas, panel, band, float"],
        ["trackRaised", "#868686", "unfilled track on a selected raised row (W1)"], ["text1", "#EDEDED", "the thing itself, values, titles"],
        ["text2", "#B3B3B3", "labels, headings, unchosen options"], ["text3", "#949494", "helpers, units, job lines, resting glyphs"],
        ["text4", "#6A6A6A", "disabled only"], ["text4Raised", "#808080", "disabled words on raised bodies (added, v3)"], ["accent", "#F2F2F2", "the commit band, primaries, focus, on states, fills"],
        ["accentHover", "#FFFFFF", "accent hover (added)"], ["accentPressed", "#D9D9D9", "accent pressed (added)"],
        ["onAccent", "#161616", "words and ticks on accent"], ["controlEdge", "#7A7A7A", "checkbox and switch edges when off; drop outline"],
        ["chosenEdge", "#6E6E6E", "1 px inside a chosen cell or view button"], ["danger", "#F08C72", "Failed, refusals, danger words"],
        ["protectTint", "#E0694E", "the protect overlay at 25 % and its swatch"], ["scrim", "#000000 at 60 %", "under a modal dialog"]
    ]
    // every ground a word can sit on, the six added hover and press steps included (P2-P4), and every text tone;
    // each plate draws what Ae.ink actually draws for that pair, and the renderer measures it
    readonly property var grounds: [["canvas", Ae.canvas], ["panel", Ae.panel], ["band", Ae.band], ["bandHover", Ae.bandHover], ["bandPressed", Ae.bandPressed], ["dangerPressed", Ae.dangerPressed],
                                    ["float", Ae.float], ["floatHover", Ae.floatHover], ["raised", Ae.raised],
                                    ["raisedHover", Ae.raisedHover], ["raisedPressed", Ae.raisedPressed]]
    readonly property var inks: [["text1", Ae.text1], ["text2", Ae.text2], ["text3", Ae.text3], ["danger", Ae.danger], ["text4", Ae.text4]]
    // danger words are never put on these bodies: a danger button's hover keeps its body and draws an edge, its press goes
    // one step darker (Ae.dangerBody), because danger reads 4.30 on raisedHover and 3.79 on raisedPressed
    function dangerNever(g) { return g === "raisedHover" || g === "raisedPressed" || g === "bandPressed" }

    Column {
        spacing: 40
        Column {
            spacing: 8
            AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "Tokens by role (added hover and press steps marked)" }
            Grid {
                columns: 3
                columnSpacing: 32
                rowSpacing: 8
                Repeater {
                    model: b.tokens.length
                    Row {
                        required property int index
                        readonly property var t: b.tokens[index]
                        spacing: 12
                        Rectangle {
                            width: 48
                            height: 32
                            color: parent.t[0] === "scrim" ? "#99000000" : parent.t[1]
                            border.width: 1
                            border.color: Ae.line
                        }
                        Column {
                            width: 300
                            AeText { objectName: "boardLabel"; role: "meta"; color: Ae.text1; text: parent.parent.t[0] + "  " + parent.parent.t[1] }
                            AeText { objectName: "boardLabel"; role: "meta"; text: parent.parent.t[2]; width: 300 }
                        }
                    }
                }
            }
        }
        Column {
            spacing: 8
            AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "Text on every ground, the hover and press steps included, as 12 px text (the smallest size): each plate draws the tone Ae.ink(tone, ground) draws, measured" }
            AeText { objectName: "boardLabel"; role: "meta"; width: 1600; wrapMode: Text.Wrap; elide: Text.ElideNone
                     text: "Where a tone would fall under 4.5:1 on a ground, the ink rule steps it up (text3 to text2 to text1) and the plate says so; the stepped tone is what is measured. Disabled words (text4) are listed but exempt (WCAG 1.4.3); on raised bodies they lift to text4Raised. Danger is never drawn on raisedHover, raisedPressed or bandPressed; a danger press goes darker instead." }
            Row {
                spacing: 16
                Repeater {
                    model: b.grounds.length
                    Column {
                        id: gcol
                        required property int index
                        readonly property var g: b.grounds[index]
                        spacing: 4
                        AeText { objectName: "boardLabel"; role: "meta"; text: "On " + gcol.g[0] }
                        Repeater {
                            model: b.inks.length
                            Rectangle {
                                id: plate
                                required property int index
                                readonly property var k: b.inks[index]
                                readonly property bool never: k[0] === "danger" && b.dangerNever(gcol.g[0])
                                readonly property color drawn: k[0] === "text4" ? Ae.ink("text4", gcol.g[1]) : Ae.ink(k[0], gcol.g[1])
                                readonly property bool stepped: !never && !Qt.colorEqual(drawn, k[1])
                                readonly property string drawnName: Qt.colorEqual(drawn, Ae.text1) ? "text1" : (Qt.colorEqual(drawn, Ae.text2) ? "text2"
                                                                   : (Qt.colorEqual(drawn, Ae.text4Raised) ? "text4Raised" : k[0]))
                                readonly property string key: k[0] + " on " + gcol.g[0]
                                property string cellId: "Colour / " + key
                                width: 196
                                height: 44
                                color: gcol.g[1]
                                AeText {
                                    id: sampleText
                                    x: 8
                                    y: 6
                                    role: "meta"
                                    color: plate.never ? Ae.ink("text2", gcol.g[1]) : plate.drawn
                                    text: plate.never ? "never drawn" : "Adding detail, pass 2"
                                    AeSample {
                                        visible: !plate.never
                                        name: plate.key
                                        need: plate.k[0] === "text4" ? 0 : 4.5
                                        target: sampleText
                                        groundItem: plate
                                        gx: 2
                                        gy: 2
                                        inkHex: b.hexOf(plate.drawn)
                                        groundHex: b.hexOf(gcol.g[1])
                                    }
                                }
                                AeText {
                                    objectName: "boardLabel"
                                    x: 8
                                    y: 24
                                    role: "meta"
                                    tabular: true
                                    elide: Text.ElideNone
                                    color: Ae.ink("text2", gcol.g[1])
                                    readonly property var m: typeof boardMeasured !== "undefined" && boardMeasured ? boardMeasured : ({})
                                    text: plate.never ? "danger uses dangerBody" : ((plate.stepped ? "steps up to " + plate.drawnName : plate.k[0]) + (m[plate.key] ? ", " + m[plate.key] + ":1" : ""))
                                }
                            }
                        }
                    }
                }
            }
            Row {
                spacing: 16
                Repeater {
                    model: [["accent", Ae.accent], ["accentHover", Ae.accentHover], ["accentPressed", Ae.accentPressed]]
                    Rectangle {
                        id: acc
                        required property var modelData
                        property string cellId: "Colour / onAccent on " + modelData[0]
                        width: 196
                        height: 60
                        color: modelData[1]
                        readonly property bool aeBounds: true
                        AeText {
                            id: accText
                            x: 8; y: 6; role: "bodyStrong"; text: "Upscale 4 images"; color: Ae.ink("onAccent", acc.modelData[1])
                            AeSample { name: "onAccent on " + acc.modelData[0]; target: accText; groundItem: acc; gx: 2; gy: 2; inkHex: "#161616"; groundHex: b.hexOf(acc.modelData[1]) }
                        }
                        AeText {
                            objectName: "boardLabel"; x: 8; y: 26; width: 180; wrapMode: Text.Wrap; role: "meta"; color: "#4A4A4A"; elide: Text.ElideNone
                            readonly property var m: typeof boardMeasured !== "undefined" && boardMeasured ? boardMeasured : ({})
                            text: "onAccent on " + acc.modelData[0] + (m["onAccent on " + acc.modelData[0]] ? ", " + m["onAccent on " + acc.modelData[0]] + ":1" : "")
                        }
                    }
                }
            }
        }
        Column {
            spacing: 12
            AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "State cues, parts and words as drawn in the components (UI parts and cues need 3:1, text 4.5:1)" }
            Grid {
                columns: 2
                columnSpacing: 40
                rowSpacing: 12

                Cue { name: "Chosen mode row: NE1 bar"; pair: "accent on raised"; need: 3; stageW: 296; stageH: 84
                    AeModeRow { id: mr1; x: 16; y: 4; mode: "standard"; chosen: true; jobLine: "Finals. Every Look, 2× to 8×."; time: "about 2 h 45 min"
                        AeSample { name: "Chosen mode row: NE1 bar"; kind: "part"; need: 3; target: mr1; rx: 0; ry: 8; rw: 2; rh: 48; gx: 220; gy: 60 } } }
                Cue { name: "Chosen mode row: name"; pair: "text1 on raised"; stageW: 296; stageH: 84
                    AeModeRow { id: mr2; x: 16; y: 4; mode: "fast"; chosen: true; jobLine: "Drafts. Light and Default, 2× only."; time: "about 52 min"
                        AeSample { name: "Chosen mode row: name"; target: mr2; rx: 40; ry: 12; rw: 40; rh: 18; gx: 220; gy: 60 } } }
                Cue { name: "Chosen mode row: job line"; pair: "text2 on raised"; stageW: 296; stageH: 84
                    AeModeRow { id: mr3; x: 16; y: 4; mode: "fast"; chosen: true; jobLine: "Drafts. Light and Default, 2× only."; time: "about 52 min"
                        AeSample { name: "Chosen mode row: job line"; target: mr3; rx: 40; ry: 34; rw: 160; rh: 16; gx: 220; gy: 60 } } }
                Cue { name: "Mode row at rest: job line"; pair: "text3 on panel"; stageW: 296; stageH: 84
                    AeModeRow { id: mr4; x: 16; y: 4; mode: "standard"; jobLine: "Finals. Every Look, 2× to 8×."; time: "about 2 h 45 min"
                        AeSample { name: "Mode row at rest: job line"; target: mr4; rx: 40; ry: 34; rw: 160; rh: 16; gx: 220; gy: 60 } } }
                Cue { name: "Mode row at rest: time"; pair: "text2 on panel"; stageW: 296; stageH: 84
                    AeModeRow { id: mr5; x: 16; y: 4; mode: "standard"; jobLine: "Finals. Every Look, 2× to 8×."; time: "about 2 h 45 min"
                        AeSample { name: "Mode row at rest: time"; target: mr5; rx: 130; ry: 12; rw: 96; rh: 18; gx: 220; gy: 60 } } }
                Cue { name: "Mode row hovered: job line"; pair: "text3 on band (the ladder steps up only under 4.5:1, D25)"; stageW: 296; stageH: 84
                    AeModeRow { id: mr6; x: 16; y: 4; mode: "standard"; forceHover: true; jobLine: "Finals. Every Look, 2× to 8×."; time: "about 2 h 45 min"
                        AeSample { name: "Mode row hovered: job line"; target: mr6; rx: 40; ry: 34; rw: 160; rh: 16; gx: 220; gy: 60 } } }
                Cue { name: "Segmented: chosen cell edge"; pair: "chosenEdge against the canvas track"; need: 3
                    AeSegmented { id: sg1; x: 16; y: 8; width: 200; cells: [{ text: "2×" }, { text: "4×" }, { text: "6×" }, { text: "8×" }]; current: 0
                        AeSample { name: "Segmented: chosen cell edge"; kind: "part"; need: 3; target: sg1; rx: 2; ry: 10; rw: 1; rh: 12; gx: 1; gy: 16 } } }
                Cue { name: "Segmented: chosen word"; pair: "text1 at 500 on raised"
                    AeSegmented { id: sg2; x: 16; y: 8; width: 200; cells: [{ text: "2×" }, { text: "4×" }, { text: "6×" }, { text: "8×" }]; current: 0
                        AeSample { name: "Segmented: chosen word"; target: sg2; rx: 14; ry: 9; rw: 24; rh: 14; gx: 6; gy: 16 } } }
                Cue { name: "Segmented: unchosen word"; pair: "text2 on the canvas track"
                    AeSegmented { id: sg3; x: 16; y: 8; width: 200; cells: [{ text: "2×" }, { text: "4×" }, { text: "6×" }, { text: "8×" }]; current: 0
                        AeSample { name: "Segmented: unchosen word"; target: sg3; rx: 64; ry: 9; rw: 24; rh: 14; gx: 56; gy: 4 } } }
                Cue { name: "Segmented: disabled cell word"; pair: "text4 on the canvas track (disabled, exempt)"; need: 0
                    AeSegmented { id: sg4; x: 16; y: 8; width: 200; cells: [{ text: "2×" }, { text: "4×", reason: "Redux only." }, { text: "6×" }, { text: "8×" }]; current: 0
                        AeSample { name: "Segmented: disabled cell word"; need: 0; target: sg4; rx: 64; ry: 9; rw: 24; rh: 14; gx: 56; gy: 4 } } }
                Cue { name: "Focus ring on a button"; pair: "accent on panel"; need: 3
                    AeButton { id: fb; x: 24; y: 8; text: "Save copies…"; forceFocus: true
                        AeSample { name: "Focus ring on a button"; kind: "part"; need: 3; target: fb; rx: -4; ry: 10; rw: 2; rh: 12; gx: -8; gy: 16 } } }
                Cue { name: "Secondary button words"; pair: "text1 on band"
                    AeButton { id: sb1; x: 24; y: 8; text: "Upscale again…"
                        AeSample { name: "Secondary button words"; target: sb1; rx: 12; ry: 8; rw: 80; rh: 16; gx: 3; gy: 16 } } }
                Cue { name: "Primary words"; pair: "onAccent on accent"; ground: Ae.float
                    AeButton { id: pb1; x: 24; y: 8; kind: "primary"; onFloat: true; text: "Start"
                        AeSample { name: "Primary words"; target: pb1; rx: 12; ry: 8; rw: 30; rh: 16; gx: 3; gy: 16 } } }
                Cue { name: "Danger words on a float"; pair: "danger on raised (secondary on a float)"; ground: Ae.float
                    AeButton { id: db1; x: 24; y: 8; kind: "danger"; onFloat: true; text: "Stop batch"
                        AeSample { name: "Danger words on a float"; target: db1; rx: 12; ry: 8; rw: 60; rh: 16; gx: 3; gy: 16 } } }
                Cue { name: "Danger words on a float, hovered"; pair: "danger on raised, with a 1 px edge (the hover cue)"; ground: Ae.float
                    AeButton { id: db2; x: 24; y: 8; kind: "danger"; onFloat: true; text: "Stop batch"; forceHover: true
                        AeSample { name: "Danger words on a float, hovered"; target: db2; rx: 12; ry: 8; rw: 60; rh: 16; gx: 4; gy: 16 } } }
                Cue { name: "Danger words on a float, pressed"; pair: "danger on floatHover"; ground: Ae.float
                    AeButton { id: db3; x: 24; y: 8; kind: "danger"; onFloat: true; text: "Stop batch"; forcePressed: true; forceHover: true
                        AeSample { name: "Danger words on a float, pressed"; target: db3; rx: 12; ry: 8; rw: 60; rh: 16; gx: 4; gy: 16 } } }
                Cue { name: "Radio row consequence, pressed on a float"; pair: "text1 on raisedPressed (text2 would be 4.36)"; ground: Ae.float; stageW: 296; stageH: 64
                    AeRadioRow { id: rr3; x: 16; y: 4; width: 264; onFloat: true; forceHover: true; forcePressed: true; text: "Use less memory"; detail: "Slower. Leaves room for other apps."
                        AeSample { name: "Radio row consequence, pressed on a float"; target: rr3; rx: 32; ry: 29; rw: 160; rh: 16; gx: 3; gy: 30 } } }
                Cue { name: "Commit band words"; pair: "onAccent on accent"; stageW: 296
                    AeCommitBand { id: cb1; y: 0; text: "Upscale 4 images at 2×"
                        AeSample { name: "Commit band words"; target: cb1; rx: 80; ry: 14; rw: 140; rh: 20; gx: 8; gy: 8 } } }
                Cue { name: "Commit band focus ring"; pair: "onAccent ring inside accent"; need: 3; stageW: 296
                    AeCommitBand { id: cb2; text: "Upscale 4 images at 2×"; forceFocus: true
                        AeSample { name: "Commit band focus ring"; kind: "part"; need: 3; target: cb2; rx: 2; ry: 20; rw: 2; rh: 8; gx: 12; gy: 24 } } }
                Cue { name: "Checkbox on"; pair: "accent on panel"; need: 3
                    AeCheckBox { id: ck1; x: 24; y: 16; chosen: true
                        AeSample { name: "Checkbox on"; kind: "part"; need: 3; target: ck1; rx: 1; ry: 1; rw: 3; rh: 14; gx: -6; gy: 8 } } }
                Cue { name: "Checkbox tick"; pair: "onAccent on accent"; need: 3
                    AeCheckBox { id: ck2; x: 24; y: 16; chosen: true
                        AeSample { name: "Checkbox tick"; kind: "part"; need: 3; target: ck2; rx: 3; ry: 3; rw: 10; rh: 10; gx: 2; gy: 13 } } }
                Cue { name: "Checkbox off edge"; pair: "controlEdge on panel"; need: 3
                    AeCheckBox { id: ck3; x: 24; y: 16
                        AeSample { name: "Checkbox off edge"; kind: "part"; need: 3; target: ck3; rx: 0; ry: 5; rw: 1; rh: 6; gx: -6; gy: 8 } } }
                Cue { name: "Checkbox off edge in a selected row"; pair: "text3 on raised (control edges step up on a body)"; need: 3; ground: Ae.raised
                    AeCheckBox { id: ck4; x: 24; y: 16; onBody: true
                        AeSample { name: "Checkbox off edge in a selected row"; kind: "part"; need: 3; target: ck4; rx: 0; ry: 5; rw: 1; rh: 6; gx: -6; gy: 8 } } }
                Cue { name: "Switch on"; pair: "accent on float"; need: 3; ground: Ae.float
                    AeSwitch { id: sw1; x: 24; y: 16; chosen: true
                        AeSample { name: "Switch on"; kind: "part"; need: 3; target: sw1; rx: 4; ry: 6; rw: 4; rh: 4; gx: -6; gy: 8 } } }
                Cue { name: "Switch off edge"; pair: "controlEdge on float"; need: 3; ground: Ae.float
                    AeSwitch { id: sw2; x: 24; y: 16
                        AeSample { name: "Switch off edge"; kind: "part"; need: 3; target: sw2; rx: 10; ry: 0; rw: 12; rh: 1; gx: 16; gy: -4 } } }
                Cue { name: "Radio on"; pair: "accent on float"; need: 3; ground: Ae.float; stageW: 296; stageH: 64
                    AeRadioRow { id: rr1; x: 16; y: 4; width: 264; chosen: true; onFloat: true; text: "Use less memory"; detail: "Slower. Leaves room for other apps."
                        AeSample { name: "Radio on"; kind: "part"; need: 3; target: rr1; rx: 12; ry: 14; rw: 8; rh: 8; gx: 3; gy: 30 } } }
                Cue { name: "Radio row consequence on a float"; pair: "text2 on float"; ground: Ae.float; stageW: 296; stageH: 64
                    AeRadioRow { id: rr2; x: 16; y: 4; width: 264; onFloat: true; text: "Use less memory"; detail: "Slower. Leaves room for other apps."
                        AeSample { name: "Radio row consequence on a float"; target: rr2; rx: 32; ry: 29; rw: 160; rh: 16; gx: 3; gy: 30 } } }
                Cue { name: "Slider fill against its track"; pair: "accent on trackRest"; need: 3; stageH: 64
                    AeSlider { id: sl1; x: 16; y: 8; width: 200; label: "Creativity"; value: 30; lookValue: 30
                        AeSample { name: "Slider fill against its track"; kind: "part"; need: 3; target: sl1; rx: 20; ry: 38; rw: 20; rh: 4; gx: 150; gy: 39 } } }
                Cue { name: "Slider track"; pair: "trackRest on panel"; need: 3; stageH: 64
                    AeSlider { id: sl2; x: 16; y: 8; width: 200; label: "Creativity"; value: 30; lookValue: 30
                        AeSample { name: "Slider track"; kind: "part"; need: 3; target: sl2; rx: 140; ry: 38; rw: 30; rh: 4; gx: 150; gy: 28 } } }
                Cue { name: "Slider thumb"; pair: "accent on panel"; need: 3; stageH: 64
                    AeSlider { id: sl3; x: 16; y: 8; width: 200; label: "Creativity"; value: 30; lookValue: 30
                        AeSample { name: "Slider thumb"; kind: "part"; need: 3; target: sl3; rx: 56; ry: 35; rw: 6; rh: 10; gx: 59; gy: 30 } } }
                Cue { name: "Progress track on the panel"; pair: "trackRest on panel"; need: 3
                    AeProgressBar { id: pg1; x: 24; y: 23; width: 180; value: 0.4
                        AeSample { name: "Progress track on the panel"; kind: "part"; need: 3; target: pg1; rx: 120; ry: 0; rw: 40; rh: 2; gx: 140; gy: -6 } } }
                Cue { name: "Progress track on a selected row"; pair: "trackRaised on raised"; need: 3; ground: Ae.raised
                    AeProgressBar { id: pg2; x: 24; y: 23; width: 180; value: 0.4; onRaised: true
                        AeSample { name: "Progress track on a selected row"; kind: "part"; need: 3; target: pg2; rx: 120; ry: 0; rw: 40; rh: 2; gx: 140; gy: -6 } } }
                Cue { name: "Progress fill on a selected row"; pair: "accent on trackRaised"; need: 3; ground: Ae.raised
                    AeProgressBar { id: pg3; x: 24; y: 23; width: 180; value: 0.4; onRaised: true
                        AeSample { name: "Progress fill on a selected row"; kind: "part"; need: 3; target: pg3; rx: 20; ry: 0; rw: 30; rh: 2; gx: 140; gy: 1 } } }
                Cue { name: "Scroll thumb on its track"; pair: "controlEdge on band"; need: 3; stageH: 64
                    AeScrollBar { id: sc1; x: 24; y: 4; height: 56; position: 0.1; size: 0.4
                        AeSample { name: "Scroll thumb on its track"; kind: "part"; need: 3; target: sc1; rx: 6; ry: 10; rw: 4; rh: 10; gx: 7; gy: 50 } } }
                Cue { name: "Selected table row: NE1 bar"; pair: "accent on raised (a compact row at 984 px, the compact set's narrowest)"; need: 3; stageW: 984
                    AeTableRow { id: tr1; y: 4; width: 984; compact: true; chosen: true; checked: true; name: "Sample05_View-01_REV-D.jpg"; scale: "2×"; output: "7,680 × 4,800"; mode: "standard"; look: "Default"; status: "ready"; time: "about 14 min"
                        AeSample { name: "Selected table row: NE1 bar"; kind: "part"; need: 3; target: tr1; rx: 0; ry: 6; rw: 2; rh: 28; gx: 30; gy: 4 } } }
                Cue { name: "Failed status words"; pair: "danger on panel"
                    AeStatusCell { id: st1; x: 16; y: 15; width: 200; status: "failed"; word: Ae.say.outOfMemoryCell
                        AeSample { name: "Failed status words"; target: st1; rx: 24; ry: 0; rw: 120; rh: 18; gx: -6; gy: 9 } } }
                Cue { name: "Field error edge"; pair: "danger on canvas"; need: 3; stageH: 76
                    AeField { id: fe1; x: 16; y: 8; width: 200; label: "Long edge"; text: "40,000"; error: true; errorText: "Enter 512 to 32,768 px."
                        AeSample { name: "Field error edge"; kind: "part"; need: 3; target: fe1; rx: 100; ry: 0; rw: 20; rh: 1; gx: 110; gy: 6 } } }
                Cue { name: "Well label"; pair: "text2 on canvas"
                    AeWell { id: wl1; x: 16; y: 8; width: 200; label: "Output"; value: "7,680 × 4,800"; unit: "px"
                        AeSample { name: "Well label"; target: wl1; rx: 8; ry: 8; rw: 44; rh: 16; gx: 3; gy: 3 } } }
                Cue { name: "Disabled well value"; pair: "text4 on canvas (disabled, exempt)"; need: 0
                    AeWell { id: wl2; x: 16; y: 8; width: 200; label: "Output"; value: "None"; disabled: true
                        AeSample { name: "Disabled well value"; need: 0; target: wl2; rx: 150; ry: 8; rw: 44; rh: 16; gx: 3; gy: 3 } } }
                Cue { name: "Menu item words"; pair: "text1 on float"; ground: Ae.float
                    AeMenuItem { id: mi1; x: 4; y: 8; width: 224; text: "Add images…"; key: "Ctrl+O"
                        AeSample { name: "Menu item words"; target: mi1; rx: 32; ry: 8; rw: 80; rh: 16; gx: 3; gy: 3 } } }
                Cue { name: "Menu item key"; pair: "text3 on float"; ground: Ae.float
                    AeMenuItem { id: mi2; x: 4; y: 8; width: 224; text: "Add images…"; key: "Ctrl+O"
                        AeSample { name: "Menu item key"; target: mi2; rx: 170; ry: 8; rw: 44; rh: 16; gx: 3; gy: 3 } } }
                Cue { name: "Highlighted menu item key"; pair: "text2 on floatHover"; ground: Ae.float
                    AeMenuItem { id: mi3; x: 4; y: 8; width: 224; text: "Add images…"; key: "Ctrl+O"; highlighted: true
                        AeSample { name: "Highlighted menu item key"; target: mi3; rx: 170; ry: 8; rw: 44; rh: 16; gx: 3; gy: 3 } } }
                Cue { name: "Cost band second line"; pair: "text2 on band"; stageW: 296
                    AeCostBand { id: cs1; line1: "About 2 h 45 min for 12 images"; line2: "Done around 9:40 pm if started now"
                        AeSample { name: "Cost band second line"; target: cs1; rx: 16; ry: 24; rw: 180; rh: 16; gx: 4; gy: 4 } } }
                Cue { name: "Header Beta word"; pair: "text2 on panel"; stageW: 592
                    AeHeader { id: hd1; width: 560
                        AeSample { name: "Header Beta word"; target: hd1; rx: 166; ry: 16; rw: 28; rh: 16; gx: 4; gy: 4 } } }
                Cue { name: "Chip words on a render"; pair: "text1 on the chip's canvas body"
                    Image { anchors.fill: parent; objectName: "aePicture"; fillMode: Image.PreserveAspectCrop; source: typeof boardImages !== "undefined" && boardImages.length ? boardImages[0] : "" }
                    AeChip { id: ch1; x: 8; y: 16; text: "Redux 2×, Default"
                        AeSample { name: "Chip words on a render"; target: ch1; rx: 8; ry: 4; rw: 90; rh: 16; gx: 3; gy: 12 } } }
                Cue { name: "Drop target outline"; pair: "controlEdge on canvas, at the compact canvas's real size (480 x 300)"; need: 3; ground: Ae.canvas; stageW: 512; stageH: 316
                    AeDropTarget { id: dt1; x: 16; y: 8; width: 480; height: 300
                        AeSample { name: "Drop target outline"; kind: "part"; need: 3; target: dt1; rx: 0; ry: 4; rw: 1; rh: 8; gx: -6; gy: 8 } } }
            }
        }
    }
}
