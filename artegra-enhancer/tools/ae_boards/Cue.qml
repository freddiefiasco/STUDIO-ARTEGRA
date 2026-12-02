import QtQuick
import "../../ui/qml/ae"

// One measured pair on the colour sheet: a stage on its real ground holding the real component, and its label with the
// token ratio and, on the second pass, the ratio the renderer measured from the picture (boardMeasured).
Row {
    id: cue
    property string name: ""
    property string pair: ""
    property real need: 4.5
    property color ground: Ae.panel
    property int stageW: 232
    property int stageH: 48
    property string cellId: "Colour / " + name
    default property alias content: stage.data
    readonly property var measured: typeof boardMeasured !== "undefined" && boardMeasured ? boardMeasured : ({})
    spacing: 16
    Rectangle { id: stage; width: cue.stageW; height: cue.stageH; color: cue.ground; clip: true }
    Column {
        width: 400
        anchors.verticalCenter: parent.verticalCenter
        AeText { objectName: "boardLabel"; role: "meta"; color: Ae.text1; text: cue.name; width: parent.width }
        AeText {
            objectName: "boardLabel"
            role: "meta"
            tabular: true
            width: parent.width
            wrapMode: Text.Wrap
            elide: Text.ElideNone
            text: cue.pair + ". Needs " + cue.need + ":1. "
                  + (cue.measured[cue.name] ? "Measured " + cue.measured[cue.name] + ":1." : "Measured on the second pass.")
        }
    }
}
