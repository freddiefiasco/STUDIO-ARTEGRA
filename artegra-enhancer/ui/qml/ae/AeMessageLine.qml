import QtQuick

// The line under a control that says what is wrong or what it waits for (errors at the item):
// 12 px with its glyph. It wraps at its words with no line cap and is never cut (mustShow; the census fails it if it
// is): the owner reserves two lines' room where a message must not move what is under it, and grows if a
// sentence needs a third line, so a word is never dropped. The owner keeps the same words in its accessible
// description. Figures keep their units. Lines break between sentences first (Ae.setLines): a sentence is
// broken inside only when it is longer than the room, and then it is balanced, so its last line is never one word.
// kind (v5): the sentence's kind from Ae.kinds, so one sentence has one glyph and one tone in every
// component that says it.
//   refused  (the default for an error) a request can't be made as asked: the warning glyph and the words in danger
//            ("WebP can't hold 16-bit results. Choose PNG or TIFF.", "That folder can't be written to. Choose another.")
//   limit    a limit bites and the run goes ahead: the warning glyph and the words in text2, never danger
//            ("1 of 4 is over 9 MP and stays in Redux.", "4× and above are Redux only.")
//   busy     what it waits for: the working glyph, text3
Item {
    id: ml
    property string text: ""
    property bool busy: false
    property string kind: "refused"
    property color ground: Ae.panel
    readonly property string shownKind: busy ? "working" : kind
    readonly property string tone: shownKind === "working" ? "text3" : Ae.kindTone(shownKind)
    readonly property real lineH: Ae.lineOf("meta")
    // what the census reads to hold one sentence to one glyph and one tone (v5)
    readonly property bool aeSaid: visible && text !== ""
    readonly property string saidText: text
    readonly property string saidGlyph: Ae.kindGlyph(shownKind)
    readonly property string saidTone: tone === "danger" ? "danger" : "plain"
    implicitHeight: Math.max(lineH, words.height)
    height: implicitHeight
    Accessible.ignored: true
    FontMetrics { id: meter; font: Ae.font("meta") }
    AeText { id: probe; visible: false; role: "meta"; text: Ae.nb(ml.text); elide: Text.ElideNone }
    readonly property real room: Math.max(1, ml.width - Ae.icon - Ae.sp8)
    readonly property real drawScale: text !== "" && meter.advanceWidth(probe.text) > 0 ? probe.implicitWidth / meter.advanceWidth(probe.text) : 1
    // lines set by meaning: sentences first, the whole room of the field (never balanced narrower)
    readonly property string setText: Ae.setLines(probe.text, room - 0.5, function (s) { return meter.advanceWidth(s) * ml.drawScale })
    AeIcon { iconName: Ae.kindGlyph(ml.shownKind); color: Ae.ink(ml.tone, ml.ground) }
    AeText {
        id: words
        x: Ae.icon + Ae.sp8
        width: ml.room
        role: "meta"
        mustShow: true
        wrapMode: Text.Wrap
        text: ml.setText
        color: Ae.ink(ml.tone, ml.ground)
    }
}
