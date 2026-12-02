import QtQuick
import "../../ui/qml/ae"

Board {
    id: b
    title: "Icon sheet: the Artegra glyph set on the 16 grid, at true size"
    note: "Drawn for this app from whole device pixels (one stroke: 1, 2, 2 device px at 100, 125, 150 %), none traced from another product. Each glyph in its tones: rest text3, hover text1 and disabled text4 on the panel, rest on the canvas, chosen text1 on a raised body. The renderer checks that every glyph box holds only its ground and its ink, that each symmetric glyph equals its mirror, that each chevron equals its rotated twin (so none fills into a wedge), and that the three dots of more are equal in size and spacing."
    zoom: 0
    readonly property var symmetric: ({ add: "h", close: "h", chevronUp: "h", chevronDown: "h", warning: "h", stop: "h", single: "h", split: "h",
        sideBySide: "h", compare: "h", failed: "h", more: "h", pause: "h", protect: "h", before: "h", chevronLeft: "v", chevronRight: "v", play: "v" })
    readonly property var tones: [
        { label: "Rest, panel", ink: Ae.text3, ground: Ae.panel },
        { label: "Hover, panel", ink: Ae.text1, ground: Ae.panel },
        { label: "Disabled, panel", ink: Ae.text4, ground: Ae.panel },
        { label: "Rest, canvas", ink: Ae.text3, ground: Ae.canvas },
        { label: "Chosen, raised", ink: Ae.text1, ground: Ae.raised }
    ]
    // pairs the renderer compares pixel for pixel (text1 on panel): transposed or mirrored twins must be equal
    readonly property var twins: [["chevronDown", "chevronRight", "transpose"], ["chevronUp", "chevronLeft", "transpose"],
                                  ["chevronLeft", "chevronRight", "mirror"], ["undo", "redo", "mirror"]]
    Column {
        spacing: 32
        Row {
            spacing: 56
            Repeater {
                model: 2
                Column {
                    id: half
                    required property int index
                    readonly property var names: index === 0 ? Ae.glyphs.slice(0, Math.ceil(Ae.glyphs.length / 2)) : Ae.glyphs.slice(Math.ceil(Ae.glyphs.length / 2))
                    spacing: 0
                    Row {
                        Item { width: 208; height: 32 }
                        Repeater {
                            model: b.tones.length
                            // each heading keeps an 8 px gap to the next column, so headings never run together (P12)
                            Item { required property int index; width: 72; height: 32
                                   AeText { objectName: "boardLabel"; role: "meta"; width: 62; text: b.tones[parent.index].label; wrapMode: Text.Wrap; elide: Text.ElideNone } }
                        }
                    }
                    Item { width: 1; height: 8 }
                    Repeater {
                        model: half.names.length
                        Row {
                            id: line
                            required property int index
                            readonly property string g: half.names[index]
                            property string cellId: "Glyph / " + g
                            height: 28
                            AeText {
                                objectName: "boardLabel"; role: "meta"; color: Ae.text2; width: 208; y: 6; elide: Text.ElideNone
                                text: line.g + (b.symmetric[line.g] === "h" ? ", mirror left to right" : (b.symmetric[line.g] === "v" ? ", mirror top to bottom" : ""))
                            }
                            Repeater {
                                model: b.tones.length
                                Item {
                                    required property int index
                                    width: 72
                                    height: 28
                                    GlyphBox { glyph: line.g; ink: b.tones[index].ink; color: b.tones[index].ground; symmetric: b.symmetric[line.g] || "" }
                                }
                            }
                        }
                    }
                }
            }
        }
        Column {
            spacing: 8
            property string cellId: "Glyph / working under Reduce motion"
            AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "The working glyph, and what Reduce motion shows instead" }
            AeText { objectName: "boardLabel"; role: "meta"; width: 760; wrapMode: Text.Wrap; elide: Text.ElideNone
                     text: "Working turns in quarter steps while real work runs (its four positions below). Under Reduce motion (Windows' Animation effects off, or the Preferences override) it is the static clock and the words carry the state." }
            Row {
                spacing: 24
                Repeater {
                    model: 4
                    Column {
                        required property int index
                        spacing: 4
                        Rectangle { width: 40; height: 32; color: Ae.panel
                            AeIcon { x: 12; y: 8; iconName: "working"; spinning: false; quarter: parent.parent.index; color: Ae.text1 } }
                        AeText { objectName: "boardLabel"; role: "meta"; text: "Quarter " + (parent.index + 1) }
                    }
                }
                Column {
                    spacing: 4
                    Rectangle { width: 40; height: 32; color: Ae.panel
                        AeIcon { x: 12; y: 8; iconName: "clock"; color: Ae.text1 } }
                    AeText { objectName: "boardLabel"; role: "meta"; text: "Reduce motion" }
                }
                Column {
                    spacing: 4
                    Rectangle { width: 260; height: 32; color: Ae.panel
                        AeStatusCell { x: 8; y: 7; width: 244; status: "working"; word: "Adding detail"; measure: "64 %"; reduceMotionShown: true } }
                    AeText { objectName: "boardLabel"; role: "meta"; text: "A status cell under Reduce motion: the clock, and the words" }
                }
            }
        }
    }
    function collectTwins() { return b.twins }
}
