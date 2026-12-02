import QtQuick
import "../../ui/qml/ae"

// no Windows setting is changed).
Board {
    title: "Contrast theme, light: the same components on a light injected system palette"
    note: "Injected palette (W9) in the shape of a light Windows contrast theme. The same rules as the dark board; every word and glyph is measured (census). Left out of the hue scan only."
    hueScan: false
    color: "#FFFAEF"
    ContrastStage {
        systemPalette: ({ window: "#FFFAEF", windowText: "#3D3D3D", highlight: "#903909", highlightText: "#FFFAEF",
                    buttonFace: "#FFFAEF", buttonText: "#3D3D3D", grayText: "#6D6D6D" })
    }
}
