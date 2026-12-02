import QtQuick
import "../../ui/qml/ae"

// no Windows setting is changed). The light palette is contrast-theme-light.
Board {
    title: "Contrast theme, dark: the components on an injected system palette (window, window text, highlight, highlight text, button face, button text, grey text)"
    note: "Injected palette (W9) in the shape of a dark Windows contrast theme. On any body that maps to the system highlight, words, glyphs, ticks, the NE1 bar and an inset ring are highlight text; disabled is grey text; every hairline and cue is 2 px. Every word and glyph is measured (census). Left out of the hue scan only: these colours are the person's."
    hueScan: false
    ContrastStage {
        systemPalette: ({ window: "#000000", windowText: "#FFFFFF", highlight: "#D6B4FD", highlightText: "#2B2B2B",
                    buttonFace: "#000000", buttonText: "#FFFF00", grayText: "#A6A6A6" })
    }
}
