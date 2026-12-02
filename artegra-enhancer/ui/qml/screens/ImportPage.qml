import QtQuick
import "../ae"

// The import page: the canvas holds one drop target the size of a 16:10 picture at
// Fit, and where the panel will be, Recent folders (the last five project folders; one click adds their images) and
// Guides. The engine's start is one line at the target's foot; adding never waits for it. No illustration, no headline.
Item {
    id: page
    property var session: null
    property var app: null
    property var recent: []
    property string engineLine: ""
    property int dragCount: 0
    property bool adding: false

    Rectangle { anchors.fill: parent; color: Ae.canvas }
    Item {
        id: canvasArea
        width: parent.width - Ae.wPanel
        height: parent.height
        AeDropTarget {
            id: target
            objectName: "importTarget"
            readonly property real fitW: Math.min(canvasArea.width - 2 * Ae.sp16, (canvasArea.height - 2 * Ae.sp16) * 1.6)
            width: Math.round(fitW)
            height: Math.round(fitW / 1.6)
            anchors.centerIn: parent
            engineLine: page.engineLine
            dragCount: page.dragCount
            // changes the limit); until then the line names the formats only
            resultCapMp: page.session && page.session.health && page.session.health.limits ? Number(page.session.health.limits.max_output_mp) || 0 : 0
            forceHover: page.dragCount > 0
            busy: page.adding
            onAddImages: page.app.addImages(target)
            onAddFolder: page.app.addFolder(target)
        }
    }
    Rectangle {
        x: parent.width - Ae.wPanel
        width: Ae.wPanel
        height: parent.height
        color: Ae.panel
        Rectangle { width: 1; height: parent.height; color: Ae.line }
        Column {
            x: Ae.panelInset
            y: Ae.sp16
            width: Ae.panelContent
            spacing: Ae.sp8
            AeSectionTitle { text: "Recent folders" }
            AeText {
                visible: page.recent.length === 0
                width: parent.width
                role: "meta"
                wrapMode: Text.Wrap
                elide: Text.ElideNone
                text: "Folders you add images from appear here."
                color: Ae.ink("text3", Ae.panel)
            }
            Repeater {
                model: page.recent.slice(0, 5)
                // the words on the panel's 16 px content line, the hover body bleeding 8 px past it (v2 set these rows'
                // words 8 px in)
                AeDisclosureRow {
                    required property var modelData
                    x: -Ae.sp8
                    width: Ae.panelContent + Ae.sp16
                    label: String(modelData).replace(/[\\/]+$/, "").replace(/^.*[\\/]/, "")
                    value: ""
                    tip: "Add the images in " + modelData
                    onActivated: page.session.addPaths([modelData])
                }
            }
            Item { width: 1; height: Ae.sp16 }
            AeSectionTitle { text: "Guides" }
            Repeater {
                model: page.app ? page.app.guides() : []
                AeDisclosureRow {
                    required property var modelData
                    // a capture or a walk opens a guide by its row, as a person does (Main.targetItem "importGuide:N")
                    objectName: "importGuide"
                    x: -Ae.sp8
                    width: Ae.panelContent + Ae.sp16
                    label: modelData.title
                    value: ""
                    tip: modelData.line
                    onActivated: page.app.openGuide(modelData)
                }
            }
        }
    }
}
