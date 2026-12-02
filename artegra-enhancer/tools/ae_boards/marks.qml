import QtQuick
import "../../ui/qml/ae"

Board {
    id: b
    title: "Mode marks: Redux, Bolt and Turbo (sketches A and B), at three sizes, in the rows, beside the G9 foils, and their one motion"
    note: "G9 proxy board (labelled as a proxy, not user evidence): rendered with the system font folder so the foils can draw (an emoji bolt, a pair, a menu glyph). The marks themselves are device-pixel rectangles and use no font."
    readonly property var modes: [
        { mode: "standard", sketch: "A", label: "Redux (strata)" }, { mode: "fast", sketch: "A", label: "Bolt (strike)" },
        { mode: "turbo", sketch: "A", label: "Turbo, sketch A (not picked)" }, { mode: "turbo", sketch: "B", label: "Turbo, sketch B (picked, D3)" }
    ]
    function bez(x) {
        // cubic-bezier(0.16, 1, 0.3, 1), the motion token's ease
        var lo = 0, hi = 1, t = x
        for (var i = 0; i < 24; ++i) {
            t = (lo + hi) / 2
            var xt = 3 * (1 - t) * (1 - t) * t * 0.16 + 3 * (1 - t) * t * t * 0.3 + t * t * t
            if (xt < x) lo = t; else hi = t
        }
        return 3 * (1 - t) * (1 - t) * t * 1 + 3 * (1 - t) * t * t * 1 + t * t * t
    }
    function frame(mode, ms) {
        if (mode === "standard") {
            function s(start) { var u = Math.max(0, Math.min(1, (ms - start) / 160)); return 2 * (1 - bez(u)) }
            return { drawn: 1, ink: 1, s0: s(0), s1: s(60), s2: s(120) }
        }
        var drawT = mode === "fast" ? 200 : 240, inkT = mode === "fast" ? 100 : 60
        if (ms < drawT) return { drawn: ms / drawT, ink: 0, s0: 0, s1: 0, s2: 0 }
        return { drawn: 1, ink: Math.min(1, (ms - drawT) / inkT), s0: 0, s1: 0, s2: 0 }
    }
    readonly property var times: [0, 40, 80, 120, 160, 200, 240, 280, 320]

    Column {
        spacing: 40
        Column {
            spacing: 8
            AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "In the Mode section, true size (Turbo shows only under the demo fixture, W8; without it the list has two rows and nothing else moves)" }
            Row {
                spacing: 32
                Rectangle {
                    property string cellId: "Marks / rows with Turbo A"
                    width: 296; height: 3 * Ae.hModeRow + 64; color: Ae.panel
                    AeText { objectName: "boardLabel"; x: 16; y: 3 * Ae.hModeRow + 20; width: 264; role: "meta"; color: Ae.text2; wrapMode: Text.Wrap; elide: Text.ElideNone; text: "Turbo, sketch A (not picked: reads as the double-bolt cliché at 16 px)" }
                    Column {
                        x: 16; y: 8
                        AeModeRow { mode: "standard"; chosen: true; jobLine: "Finals. Every Look, 2× to 8×."; time: "about 2 h 45 min" }
                        AeModeRow { mode: "fast"; jobLine: "Drafts. Light and Default, 2× only."; time: "about 52 min" }
                        AeModeRow { mode: "turbo"; turboSketch: "A"; jobLine: "Large batches. Fastest."; jobTip: "Small texture and colour shifts against Redux and Bolt. 2× only. Default Look."; time: "Estimating…" }
                    }
                }
                Rectangle {
                    property string cellId: "Marks / rows with Turbo B"
                    width: 296; height: 3 * Ae.hModeRow + 64; color: Ae.panel
                    AeText { objectName: "boardLabel"; x: 16; y: 3 * Ae.hModeRow + 20; width: 264; role: "meta"; color: Ae.text2; wrapMode: Text.Wrap; elide: Text.ElideNone; text: "Turbo, sketch B (the provisional pick, D3)" }
                    Column {
                        x: 16; y: 8
                        AeModeRow { mode: "standard"; jobLine: "Finals. Every Look, 2× to 8×."; time: "about 2 h 45 min" }
                        AeModeRow { mode: "fast"; chosen: true; jobLine: "Drafts. Light and Default, 2× only."; time: "about 52 min" }
                        AeModeRow { mode: "turbo"; turboSketch: "B"; jobLine: "Large batches. Fastest."; jobTip: "Small texture and colour shifts against Redux and Bolt. 2× only. Default Look."; time: "Estimating…" }
                    }
                }
                Rectangle {
                    property string cellId: "Marks / rows without Turbo"
                    width: 296; height: 3 * Ae.hModeRow + 64; color: Ae.panel
                    AeText { objectName: "boardLabel"; x: 16; y: 3 * Ae.hModeRow + 20; width: 264; role: "meta"; color: Ae.text2; wrapMode: Text.Wrap; elide: Text.ElideNone; text: "Without Turbo (until its recipe lands): two rows" }
                    Column {
                        x: 16; y: 8
                        AeModeRow { mode: "standard"; chosen: true; jobLine: "Finals. Every Look, 2× to 8×."; time: "about 2 h 45 min" }
                        AeModeRow { mode: "fast"; jobLine: "Drafts. Light and Default, 2× only."; time: "about 31 min"; error: true; errorText: "1 of 4 is over 9 MP and stays in Redux."
                                     lineShort: "1 of 4 stays in Redux." }   // the panel's one-line form (V22 put the glyph on the line)
                    }
                }
            }
        }
        Column {
            spacing: 8
            AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "G9 proxy: the 16 px marks beside an emoji bolt, a pair of emoji bolts and a menu glyph, on the panel and on a chosen row" }
            Repeater {
                model: [Ae.panel, Ae.raised]
                Rectangle {
                    id: foilRow
                    required property var modelData
                    property string cellId: "Marks / G9 foils"
                    width: Math.max(760, foilsRow.x + foilsRow.width + 16)       // under every foil
                    height: 48
                    color: modelData
                    Row {
                        id: foilsRow
                        x: 16
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 28
                        Repeater {
                            model: b.modes.length
                            Row {
                                required property int index
                                spacing: 8
                                AeModeMark { mode: b.modes[index].mode; turboSketch: b.modes[index].sketch; color: Ae.text1; anchors.verticalCenter: parent.verticalCenter }
                                AeText { objectName: "boardLabel"; role: "meta"; color: Ae.text2; text: b.modes[index].label; anchors.verticalCenter: parent.verticalCenter; elide: Text.ElideNone }
                            }
                        }
                        Rectangle { width: 1; height: 24; color: Ae.line; anchors.verticalCenter: parent.verticalCenter }
                        Text { objectName: "aePicture"; text: "⚡"; font.family: "Segoe UI Emoji"; font.pixelSize: 16; anchors.verticalCenter: parent.verticalCenter }
                        Text { objectName: "aePicture"; text: "⚡⚡"; font.family: "Segoe UI Emoji"; font.pixelSize: 16; anchors.verticalCenter: parent.verticalCenter }
                        Text { objectName: "aePicture"; text: "☰"; font.family: "Segoe UI Symbol"; font.pixelSize: 16; color: Ae.text1; anchors.verticalCenter: parent.verticalCenter }
                    }
                }
            }
        }
        Column {
            spacing: 8
            AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "Three sizes (16, 24, 32 px boxes; the stroke steps with the box: 1, 2 and 2 device px at 100 %), in rest text3, chosen text1 and disabled text4" }
            Repeater {
                model: b.modes.length
                Row {
                    id: sizes
                    required property int index
                    property string cellId: "Marks / sizes / " + b.modes[index].label
                    spacing: 16
                    AeText { objectName: "boardLabel"; role: "meta"; color: Ae.text2; width: 200; elide: Text.ElideNone; text: b.modes[sizes.index].label; y: 12 }
                    Repeater {
                        model: [[Ae.text3, Ae.panel], [Ae.text1, Ae.raised], [Ae.text4, Ae.panel]]
                        Rectangle {
                            required property var modelData
                            width: 120
                            height: 44
                            color: modelData[1]
                            Row {
                                x: 8
                                anchors.verticalCenter: parent.verticalCenter
                                spacing: 12
                                Repeater {
                                    model: [16, 24, 32]
                                    AeModeMark {
                                        required property int modelData
                                        iconSize: modelData
                                        mode: b.modes[sizes.index].mode
                                        turboSketch: b.modes[sizes.index].sketch
                                        color: parent.parent.modelData[0]
                                        anchors.verticalCenter: parent.verticalCenter
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
        Column {
            spacing: 8
            AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "The one motion each mark makes, once, when its mode is chosen (frames every 40 ms); nothing loops. Last line: Reduce motion (a 120 ms fade only)." }
            Row {
                spacing: 8
                AeText { objectName: "boardLabel"; role: "meta"; width: 200; text: "" }
                Repeater { model: b.times; AeText { required property int modelData; objectName: "boardLabel"; role: "meta"; width: 48; elide: Text.ElideNone; text: modelData + " ms" } }
            }
            Repeater {
                model: b.modes.length
                Row {
                    id: strip
                    required property int index
                    property string cellId: "Marks / motion / " + b.modes[index].label
                    spacing: 8
                    AeText { objectName: "boardLabel"; role: "meta"; color: Ae.text2; width: 200; elide: Text.ElideNone; text: b.modes[strip.index].label; y: 4 }
                    Repeater {
                        model: b.times
                        Rectangle {
                            required property int modelData
                            readonly property var f: b.frame(b.modes[strip.index].mode, modelData)
                            width: 48
                            height: 28
                            color: Ae.raised
                            AeModeMark {
                                id: fm
                                anchors.centerIn: parent
                                mode: b.modes[strip.index].mode
                                turboSketch: b.modes[strip.index].sketch
                                color: Ae.text1
                                restColor: Ae.text2
                                // set after creation: the mark's own mode handler resets its motion state on load
                                Component.onCompleted: { var f = parent.f; fm.drawn = f.drawn; fm.ink = f.ink; fm.s0 = f.s0; fm.s1 = f.s1; fm.s2 = f.s2 }
                            }
                        }
                    }
                }
            }
            Row {
                spacing: 8
                property string cellId: "Marks / motion / Reduce motion"
                AeText { objectName: "boardLabel"; role: "meta"; color: Ae.text2; width: 200; elide: Text.ElideNone; text: "Reduce motion, any mark"; y: 4 }
                Repeater {
                    model: b.times
                    Rectangle {
                        required property int modelData
                        width: 48
                        height: 28
                        color: Ae.raised
                        AeModeMark {
                            anchors.centerIn: parent
                            mode: "fast"
                            color: Ae.text1
                            opacity: 0.6 + 0.4 * Math.min(1, parent.modelData / 120)
                            readonly property bool aeFadeOk: true
                        }
                    }
                }
            }
        }
    }
}
