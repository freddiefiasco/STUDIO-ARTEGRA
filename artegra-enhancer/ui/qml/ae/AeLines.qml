import QtQuick

// Words that wrap, with their lines set by meaning: an AeText whose lines break between
// sentences first, each sentence on a line of its own when it fits, and only a sentence longer than the room is broken
// inside, balanced so its last line is never one word alone and no line ends on an article or a preposition; a file
// name breaks after an underscore (Ae.setLines). Give it words instead of text; room is its width unless set. The
// widths are measured as Text draws them: the font's metrics scaled by the ratio the whole words show (D15). The board
// census holds every wrapped text to the same three rules.
AeText {
    id: lines
    property string words: ""
    property real room: width
    // a paragraph set as running text (Ae.setRunning): sentences run on to the measure
    property bool running: false
    wrapMode: Text.Wrap
    elide: Text.ElideNone
    FontMetrics { id: meter; font: lines.font }
    AeText { id: probe; visible: false; role: lines.role; tabular: lines.tabular; text: lines.words.split("\n")[0]; elide: Text.ElideNone; wrapMode: Text.NoWrap }
    readonly property real drawScale: probe.text !== "" && meter.advanceWidth(probe.text) > 0 ? probe.implicitWidth / meter.advanceWidth(probe.text) : 1
    text: running ? Ae.setRunning(words, room - 0.5, function (s) { return meter.advanceWidth(s) * lines.drawScale })
                  : Ae.setLines(words, room - 0.5, function (s) { return meter.advanceWidth(s) * lines.drawScale })
}
