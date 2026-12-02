import QtQuick
import "../../ui/qml/ae"

Board {
    id: b
    title: "1:1 detail board: the focus ring, NE1, the chosen edge, the hairline, corners, the float shadow over its scrim, the flush commit band"
    note: "True size; the renderer also writes this board enlarged 4x (nearest neighbour) so each device pixel can be read. The float on the canvas at the right is the shadow probe."
    zoom: 4
    Row {
        spacing: 40
        Column {
            spacing: 24
            Column {
                spacing: 6
                property string cellId: "Detail / focus ring"
                AeText { objectName: "boardLabel"; role: "meta"; text: "Focus ring: 2 px accent, 2 px outside; inset in rows; onAccent inside the white" }
                Rectangle {
                    // the menu item sits clear of the Split tooltip's shadow, so it reads as it does in use
                    width: 360; height: 176; color: Ae.panel
                    AeButton { x: 16; y: 16; text: "Save copies…"; forceFocus: true }
                    AeIconButton { x: 160; y: 16; iconName: "split"; label: "Split"; forceFocus: true }
                    AeCheckBox { x: 220; y: 24; chosen: true; forceFocus: true }
                    AeSwitch { x: 260; y: 24; forceFocus: true }
                    AeMenuItem { x: 16; y: 132; width: 200; text: "Add images…"; key: "Ctrl+O"; highlighted: true; keyboardLit: true; onFloat: true }
                }
            }
            Column {
                spacing: 6
                property string cellId: "Detail / NE1 and the chosen edge"
                AeText { objectName: "boardLabel"; role: "meta"; text: "NE1: the 2 px accent bar, full height, only on the chosen mode row, the selected table row, the chosen Preferences page" }
                Rectangle {
                    width: 360; height: 156; color: Ae.panel
                    AeModeRow { x: 16; y: 8; width: 264; mode: "standard"; chosen: true; jobLine: "Finals. Every Look, 2× to 8×."; time: "about 2 h 45 min" }
                    AeSegmented { x: 16; y: 84; width: 264; cells: [{ text: "2×" }, { text: "4×" }, { text: "6×" }, { text: "8×" }]; current: 1 }
                    AeText { objectName: "boardLabel"; x: 16; y: 124; role: "meta"; text: "Chosen cell: raised, inset 2 px, 1 px chosenEdge, word 500" }
                }
            }
            Column {
                spacing: 6
                property string cellId: "Detail / hairline and the panel's one divider"
                AeText { objectName: "boardLabel"; role: "meta"; text: "One hairline tone (line, 1 device px); the panel's one divider sits between Upscale and Mode" }
                Rectangle {
                    width: 360; height: 168; color: Ae.panel
                    AeSectionTitle { x: 16; y: 8; width: 264; text: "Upscale" }
                    AeWell { x: 16; y: 44; width: 264; label: "Output"; value: "7,680 × 4,800"; unit: "px" }
                    Rectangle { x: 0; y: 96; width: 296; height: 1; color: Ae.line }
                    AeSectionTitle { x: 16; y: 112; width: 264; text: "Mode" }
                    Rectangle { x: 296; y: 0; width: 1; height: 168; color: Ae.line }
                }
            }
            Column {
                spacing: 6
                property string cellId: "Detail / corners"
                AeText { objectName: "boardLabel"; role: "meta"; text: "Corners: 4 on controls, 3 on the checkbox, 2 on a chosen cell, 8 on floats, 0 on zones and the commit band" }
                Rectangle {
                    width: 360; height: 64; color: Ae.panel
                    AeButton { x: 16; y: 16; text: "Upscale again…" }
                    AeCheckBox { x: 152; y: 24 }
                    AeField { x: 184; y: 16; width: 160; label: "Long edge"; text: "7680"; unit: "px"; numeric: true }
                }
            }
        }
        Column {
            spacing: 24
            Column {
                spacing: 6
                property string cellId: "Detail / checkbox, switch and radio"
                AeText { objectName: "boardLabel"; role: "meta"; text: "Checkbox, switch and radio: off, hover, on, mixed, focus, disabled" }
                Rectangle {
                    width: 360; height: 120; color: Ae.float
                    Row {
                        x: 16; y: 16; spacing: 24
                        AeCheckBox {} AeCheckBox { forceHover: true } AeCheckBox { chosen: true } AeCheckBox { mixed: true } AeCheckBox { chosen: true; forceFocus: true } AeCheckBox { disabled: true } AeCheckBox { chosen: true; disabled: true }
                    }
                    Row {
                        x: 16; y: 52; spacing: 16
                        AeSwitch { onBody: false } AeSwitch { forceHover: true } AeSwitch { chosen: true } AeSwitch { mixed: true } AeSwitch { chosen: true; forceFocus: true } AeSwitch { disabled: true } AeSwitch { chosen: true; disabled: true }
                    }
                    Row {
                        x: 0; y: 76; spacing: 0
                        AeRadioRow { width: 112; text: "Auto"; onFloat: true; chosen: true }
                        AeRadioRow { width: 112; text: "Original"; onFloat: true; forceHover: true }
                        AeRadioRow { width: 112; text: "Save"; onFloat: true; disabled: true }
                    }
                }
            }
            Column {
                spacing: 6
                property string cellId: "Detail / float shadow over the scrim"
                AeText { objectName: "boardLabel"; role: "meta"; text: "The real dialog at its real width (440) over the 60 % scrim: the same Stop batch foot as the floats board" }
                Rectangle {
                    width: 520; height: 268; color: Ae.panel
                    Rectangle { x: 16; y: 16; width: 140; height: 32; radius: 4; color: Ae.band }
                    Rectangle { x: 16; y: 60; width: 488; height: 1; color: Ae.line }
                    AeScrim { anchors.fill: parent }
                    AeDialog {
                        x: 40; y: 32
                        title: "Stop the batch?"
                        message: "Finished images stay. 8 queued images stay in the list, not started."
                        actions: [{ text: "Keep working", kind: "secondary" }, { text: "Stop batch", kind: "danger" }]
                        focusIndex: 0
                        forceFocus: true
                    }
                }
            }
            Column {
                spacing: 6
                property string cellId: "Detail / cost band over the commit band"
                AeText { objectName: "boardLabel"; role: "meta"; text: "The panel's foot: the cost band over the flush, square, full-width commit band" }
                Rectangle {
                    width: 296; height: 96; color: Ae.panel
                    AeCostBand { y: 0; line1: "About 2 h 45 min for 12 images"; line2: "Done around 9:40 pm if started now" }
                    AeCommitBand { y: 48; text: "Upscale 12 images" }
                }
            }
        }
        Column {
            spacing: 6
            property string cellId: "Detail / shadow probe"
            AeText { objectName: "boardLabel"; role: "meta"; text: "Shadow probe on the canvas" }
            Rectangle {
                width: 320
                height: 300
                color: Ae.canvas
                AeFloat { x: 80; y: 72; width: 160; height: 96 }
                Item {
                    objectName: "aeShadowProbe"
                    property string groundHex: "#161616"
                    property real radius: Ae.rFloat
                    x: 80; y: 72; width: 160; height: 96
                }
            }
        }
    }
}
