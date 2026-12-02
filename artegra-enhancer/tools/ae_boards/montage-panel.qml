import QtQuick
import "../../ui/qml/ae"

// The panel assembled from the system's components at its real width (296) and the 1280 x 800 frame's height (y 80 to
// 800), beside a reference screenshot (reference-03) (passed in by the renderer, never stored in the source).
Board {
    id: b
    title: "Reference geometry at system level (G19): the v6 panel at real width beside the reference panel"
    note: "Left: the reference (a screenshot, scaled to the same 296 px panel width; excluded from the hue scan: it carries its own blue). Right: the v6 panel built from the system's components: navigator 150, Upscale, the one divider, Mode, the pinned cost and commit bands. Shared: zones and order. Not shared: the blue, the model names, tracked capitals, the full-height Update block."
    readonly property string ref: typeof boardReference !== "undefined" ? boardReference : ""
    readonly property string img: typeof boardImages !== "undefined" && boardImages.length ? boardImages[0] : ""
    Row {
        spacing: 48
        Column {
            spacing: 8
            AeText { objectName: "boardLabel"; role: "meta"; text: "Reference panel (reference-03), at 296 px wide" }
            Image { objectName: "aePicture"; source: b.ref; visible: b.ref !== ""; width: Ae.wPanel; fillMode: Image.PreserveAspectFit; smooth: true; mipmap: true }
        }
        Column {
            spacing: 8
            property string cellId: "Montage / v6 panel"
            AeText { objectName: "boardLabel"; role: "meta"; text: "v6 panel, 296 x 720 (1280 x 800 frame), real components" }
            Rectangle {
                width: Ae.wPanel
                height: 720
                color: Ae.panel
                Rectangle { x: -1; width: 1; height: parent.height; color: Ae.line }
                AeNavigator { y: 0; source: b.img; view: Qt.rect(0.38, 0.30, 0.36, 0.36) }
                Column {
                    x: Ae.panelInset
                    y: Ae.navH + Ae.sp12
                    spacing: Ae.sp12
                    AeSectionTitle { text: "Upscale" }
                    AeSegmented { cells: [{ text: "2×" }, { text: "4×" }, { text: "6×" }, { text: "8×" }]; current: 0; label: "Scale"; reserveLine: false }
                    AeWell { label: "Output"; value: "7,680 × 4,800"; unit: "px" }
                    AeText { role: "meta"; tabular: true; text: Ae.nb(Ae.paperLine(7680, 4800)); color: Ae.ink("text3", Ae.panel) }
                }
                Rectangle { y: 340; width: parent.width; height: 1; color: Ae.line }
                Column {
                    x: Ae.panelInset
                    y: 352
                    spacing: 4
                    AeSectionTitle { text: "Mode" }
                    AeModeRow { mode: "standard"; chosen: true; jobLine: "Finals. Every Look, 2× to 8×."; time: "about 2 h 45 min" }
                    AeModeRow { mode: "fast"; jobLine: "Drafts. Light and Default, 2× only."; time: "about 52 min" }
                }
                AeCostBand { y: 720 - 96; line1: "About 2 h 45 min for 12 images"; line2: "Done around 9:40 pm if started now" }
                AeCommitBand { y: 720 - 48; text: "Upscale 12 images at 2×" }
            }
        }
    }
}
