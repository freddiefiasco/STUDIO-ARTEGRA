import QtQuick
import "../../ui/qml/ae"

Board {
    id: b
    title: "Type sheet: Instrument Sans 400, 500 and 600, bundled, each role labelled by the face Qt actually drew"
    note: "Every line states the family, style and weight its font resolved to (Text.fontInfo), as rendered. Helvetica Neue is never called by name in the interface; it lives only inside the wordmark artwork."
    readonly property var roles: [
        { role: "meta", sample: "Drafts. Light and Default, 2× only.", use: "job lines, helpers, units, chips, tooltips, column headings" },
        { role: "body", sample: "Creativity, Resemblance, Restoration", use: "labels, values, menu items, table values, button words" },
        { role: "bodyStrong", sample: "Upscale 4 images at 2×", use: "mode and row names, the product name, the commit band" },
        { role: "title", sample: "Mode", use: "section titles, Preferences page titles" },
        { role: "heading", sample: "Stop the batch?", use: "dialog titles and the setup title only" }
    ]
    readonly property var figures: ["7,680 × 4,800 px"].concat(Ae.paperLine(7680, 4800).split(", ")).concat(["about 2 h 45 min", "Done around 9:40 pm", "1:25 am tomorrow", "6.2 of 14.1 GB"])
    Column {
        spacing: 40
        Column {
            spacing: 8
            AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "The five roles" }
            Repeater {
                model: b.roles.length
                Row {
                    id: rl
                    required property int index
                    readonly property var r: b.roles[index]
                    property string cellId: "Type / " + r.role
                    spacing: 24
                    height: 44
                    Column {
                        width: 200
                        AeText { objectName: "boardLabel"; role: "meta"; color: Ae.text2; text: rl.r.role + "  " + Ae.roleOf(rl.r.role).size + " / " + Ae.roleOf(rl.r.role).line + ", " + Ae.roleOf(rl.r.role).weight }
                        AeText { objectName: "boardLabel"; role: "meta"; text: "tracking " + Ae.roleOf(rl.r.role).track + " px"; width: 200 }
                    }
                    AeText { id: sample; role: rl.r.role; text: rl.r.sample; width: 360; elide: Text.ElideNone }
                    AeText {
                        objectName: "boardLabel"
                        role: "meta"
                        width: 380
                        text: "Drew " + sample.fontInfo.family + ", " + sample.fontInfo.styleName + ", weight " + sample.fontInfo.weight + ", " + sample.fontInfo.pixelSize + " px"
                    }
                    AeText { objectName: "boardLabel"; role: "meta"; width: 380; text: rl.r.use }
                }
            }
        }
        Column {
            spacing: 8
            AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "Each size in each weight (12, 13, 15, 18 at 400, 500, 600)" }
            Repeater {
                model: [12, 13, 15, 18]
                Row {
                    id: sizeRow
                    required property int modelData
                    property string cellId: "Type / " + modelData + " px"
                    spacing: 24
                    AeText { objectName: "boardLabel"; role: "meta"; width: 200; text: sizeRow.modelData + " px" }
                    Repeater {
                        model: [400, 500, 600]
                        AeText {
                            id: w
                            required property int modelData
                            text: "Exterior with planting, 2× (" + modelData + ")"
                            color: Ae.text1
                            font.family: Ae.familyFor(modelData)
                            font.styleName: Ae.styleFor(modelData)
                            font.weight: modelData
                            font.pixelSize: sizeRow.modelData
                            lineHeight: sizeRow.modelData + 6
                            width: 330
                            elide: Text.ElideNone
                        }
                    }
                }
            }
        }
        Column {
            spacing: 8
            AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "Figures: tabular on every figure that changes or aligns (left), against the default proportional figures (right)" }
            Row {
                spacing: 64
                Column {
                    property string cellId: "Type / tabular"
                    Repeater {
                        model: b.figures
                        AeText { required property string modelData; width: 220; horizontalAlignment: Text.AlignRight; tabular: true; color: Ae.text1; text: Ae.nb(modelData) }
                    }
                }
                Column {
                    Repeater {
                        model: b.figures
                        AeText { required property string modelData; objectName: "boardLabel"; width: 220; horizontalAlignment: Text.AlignRight; tabular: false; color: Ae.text2; text: Ae.nb(modelData) }
                    }
                }
                Column {
                    spacing: 4
                    property string cellId: "Type / tabular stack"
                    AeText { objectName: "boardLabel"; role: "meta"; text: "A column of changing figures stays put" }
                    Repeater {
                        model: ["11.1 %", "64.0 %", "100.0 %", "7.8 %"]
                        AeText { required property string modelData; width: 120; horizontalAlignment: Text.AlignRight; tabular: true; color: Ae.text1; text: Ae.nb(modelData) }
                    }
                }
            }
        }
        Column {
            spacing: 8
            AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "Stems at 60 px (the weight steps a stem-width test measures: SemiBold about 1.5 times Regular, Medium about 1.3 times)" }
            Row {
                spacing: 48
                Repeater {
                    model: [400, 500, 600]
                    Column {
                        required property int modelData
                        AeText {
                            id: big
                            text: "Il 1"
                            color: Ae.text1
                            font.family: Ae.familyFor(parent.modelData)
                            font.styleName: Ae.styleFor(parent.modelData)
                            font.weight: parent.modelData
                            font.pixelSize: 60
                            lineHeight: 72
                            elide: Text.ElideNone
                        }
                        AeText { objectName: "boardLabel"; role: "meta"; elide: Text.ElideNone; text: big.fontInfo.styleName + ", " + parent.modelData }
                    }
                }
            }
        }
    }
}
