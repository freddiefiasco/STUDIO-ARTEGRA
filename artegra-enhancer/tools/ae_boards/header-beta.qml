import QtQuick
import "../../ui/qml/ae"

Board {
    title: "Header and the Beta marker (brief W3), both ways, in context: brandmark, name, marker, version, Output, Update"
    note: "Help is offered once in the window: the menu bar's Help menu holds Help, Check for updates and About, so while the menu bar shows (always in the standalone, W4) the header has no Help button; only a header shown without its menu bar (full screen) carries the worded Help. Beside the marker the version is the number alone (6.0.0), so Beta is said once; the full build (6.0.0-beta.1) is in About and in the support details. Update appears only after a check found a newer release: a filled secondary, never white, never a full-height block."
    Column {
        spacing: 24
        Column {
            spacing: 8
            property string cellId: "Header / menu bar over the header"
            AeText { objectName: "boardLabel"; role: "meta"; color: Ae.text2; text: "The client area's first two rows at 1280: the menu bar (32) over the header (48); the native title bar sits above (W4). Help lives in the menu bar." }
            AeMenuBar { width: 1280 }
            AeHeader { width: 1280; version: "6.0.0"; output: "7,680 × 4,800 px"; helpButton: false }
        }
        Repeater {
            model: [
                { label: "W3 plain word (chosen): \"Beta\" in 12/400 text2", chip: false, update: false, w: 1280 },
                { label: "W3 opaque chip: the same word on a canvas chip, 1 px floatEdge, 4 px corners", chip: true, update: false, w: 1280 },
                { label: "Plain word, Update available after Help > Check for updates (S10)", chip: false, update: true, w: 1280 },
                { label: "Plain word at 1920 x 1080, Output hovered (input to output)", chip: false, update: false, w: 1920, hover: true },
                { label: "Full screen (F11), the menu bar hidden: the header carries the worded Help, its one door to Help", chip: false, update: false, w: 1280, help: true }
            ]
            Column {
                required property var modelData
                property string cellId: "Header / " + modelData.label
                spacing: 8
                AeText { objectName: "boardLabel"; role: "meta"; color: Ae.text2; text: parent.modelData.label }
                AeHeader {
                    width: parent.modelData.w
                    betaChip: parent.modelData.chip
                    updateAvailable: parent.modelData.update
                    outputHovered: !!parent.modelData.hover
                    helpButton: !!parent.modelData.help
                    version: "6.0.0"
                    output: "7,680 × 4,800 px"
                    input: "3,840 × 2,400"
                }
            }
        }
    }
}
