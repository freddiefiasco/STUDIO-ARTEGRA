import QtQuick

// Status cell: every row always shows an icon, a word and one measure, never colour alone.
// status, with its glyph and tone from one table (Ae.kinds' grammar: one condition, one glyph, one tone):
//   ready       the empty ring, text3          "Ready"                      (v5; the clock stays Queued's)
//   queued      clock, text3                   "Queued, 3rd"
//   waiting     clock, text3                   "Waiting for memory" (or for the engine, for the output folder)
//   starting    working, text1                 "Starting"                   (preparing)
//   working     working, text1                 "GPU 1, adding detail 64 %"
//   saving      working, text1                 "Saving 48 MB"               (finishing)
//   done        check, text1                   "Done, saved beside it"      (never green)
//   failed      failed, danger                 the cause: "Out of memory"   ("Failed" is the glyph and the name)
//   stopped     stop, text3                    "Stopped at detail 64 %"
//   resume      play, text3                     "Will resume at detail 31 %"
//   paused      pause, text3                    "Paused after part 1 of 2"    (held by Pause; the service's parts; the band's pause glyph, as Will resume takes its play glyph)
//   notStarted  clock, text3                   "Not started"
//   limit       warning, text2 (the limit kind)  "Over 9 MP, in Redux"
//   unreadable  warning, text2                 "Can't read"
//   cantUse     warning, text2                 "Can't use"                  (refused at add)
//   tooLarge    warning, danger (the refusal kind, as under the scale control)  "Too large for 4×" 
// Under Reduce motion the working glyph is the static clock.
// One join for the column: the word and its measure read as one phrase, set a word space apart
// in two tones (the word text1, the measure text2): a comma after the word ("Queued, 3rd"), "at" for a stop or a resume
// ("Stopped at detail 64 %"), nothing for Saving ("Saving 48 MB"). The comma is drawn only when the measure is (v6 drew
// "GPU 1," alone in a cell without a set width).
// The cell keeps to its column: the word comes first and keeps its room; the measure takes what is left. A
// measure that ends in a figure loses its leading words first ("adding detail 64 %", "detail 64 %", "64 %"),
// any other is cut between words. fullText is the whole sentence; the row puts it in its tooltip and accessible name
// when anything is cut (cut). Callers give the column its short form, cause first; a danger word is never cut.
// Its implicit size is its parts' implicit sizes (v6 counted the measure only once it was drawn, and drew it only once
// it had room, so a cell without a set width dropped it). A measure given but not drawn fails the board.
Item {
    id: sc
    property string status: "ready"
    property string word: ""
    property string measure: ""
    property bool onBody: false
    property color ground: onBody ? Ae.raised : Ae.panel
    property bool reduceMotionShown: Ae.reduceMotion
    property bool aeBounds: true
    // Ready takes the design's clock (the empty ring read as an unchosen radio button beside the row's checkbox); the
    // word tells Ready from Queued
    readonly property var glyphFor: ({ ready: "clock", queued: "clock", waiting: "clock", starting: "working", working: "working",
                                       saving: "working", done: "check", failed: "failed", stopped: "stop", resume: "play", paused: "pause", notStarted: "clock",
                                       limit: "warning", unreadable: "warning", cantUse: "warning", tooLarge: "warning" })
    readonly property var wordFor: ({ ready: "Ready", queued: "Queued", waiting: Ae.say.engineWaiting, starting: Ae.say.cellStarting,
                                      working: "", saving: Ae.say.cellSaving, done: "Done", failed: "Failed", stopped: "Stopped",
                                      resume: "Will resume", paused: "Paused", notStarted: "Not started", limit: "", unreadable: Ae.say.fileUnreadableCell,
                                      cantUse: Ae.say.cantUseCell, tooLarge: "Too large" })
    // the glyph's tone: danger for a failure and a refusal; text1 while it works or when done; text2 for the limit kind
    readonly property string glyphTone: bad || refused ? "danger" : (["done", "working", "starting", "saving"].indexOf(status) >= 0 ? "text1"
                                        : (["limit", "unreadable", "cantUse"].indexOf(status) >= 0 ? "text2" : "text3"))
    readonly property string shownWord: word !== "" ? word : (wordFor[status] || "")
    readonly property bool bad: status === "failed"
    readonly property bool refused: status === "tooLarge"
    // the join: "at" for a stop or a resume, nothing for Saving, a comma for every other measure
    readonly property bool atJoin: (status === "stopped" || status === "resume") && measure !== ""
    readonly property bool bareJoin: status === "saving" || status === "paused"
    readonly property bool commaJoin: !atJoin && !bareJoin && shownWord !== "" && measure !== ""
    readonly property string shownMeasure: atJoin && !/^at /.test(measure) ? "at " + measure : measure
    readonly property string fullText: (bad && !/^Failed/.test(shownWord) ? "Failed, " : "") + shownWord
                                       + (measure !== "" ? (shownWord !== "" ? (commaJoin ? ", " : " ") : "") + shownMeasure : "")
    readonly property real room: Math.max(0, width - Ae.icon - Ae.sp8)
    // the word space of the face as Text draws it ("0 0" less "00", both tabular), for the gap between word and measure
    readonly property real wordSpace: Math.max(0, spaceProbe.implicitWidth - pairProbe.implicitWidth)
    readonly property real wordW: Math.ceil(wordProbe.implicitWidth)
    readonly property real commaW: commaJoin ? Math.max(0, Math.ceil(wordCommaProbe.implicitWidth) - wordW) : 0
    // the measure's forms, longest first, measured as drawn (D15: font metrics scaled by the ratio the whole measure shows)
    FontMetrics { id: meter; font: Ae.font("body", true) }
    readonly property real drawScale: shownMeasure !== "" && meter.advanceWidth(Ae.nb(shownMeasure)) > 0
                                      ? measureProbe.implicitWidth / meter.advanceWidth(Ae.nb(shownMeasure)) : 1
    function drawnW(s) { return Math.ceil(meter.advanceWidth(Ae.nb(s)) * drawScale) }
    // a word too long for the room is cut between words too ("Waiting for the output…"), measured the same way
    FontMetrics { id: wordMeter; font: Ae.font("body") }
    readonly property real wordScale: shownWord !== "" && wordMeter.advanceWidth(Ae.nb(shownWord)) > 0 ? wordProbe.implicitWidth / wordMeter.advanceWidth(Ae.nb(shownWord)) : 1
    readonly property string fitWord: wordW <= room + 0.5 ? shownWord
                                      : Ae.elideWords(shownWord, room, function (s) { return Math.ceil(wordMeter.advanceWidth(Ae.nb(s)) * sc.wordScale) })
    readonly property var measureForms: {
        if (shownMeasure === "") return []
        var words = shownMeasure.split(" "), out = [shownMeasure]
        if (/\d/.test(shownMeasure)) {
            // keep the figure: drop the leading words, keeping "at" at the front of a stop or a resume
            var lead = atJoin ? 1 : 0
            for (var k = lead + 1; k < words.length; ++k) {
                var tail = words.slice(k).join(" ")
                if (!/\d/.test(tail)) break
                out.push((lead ? "at " : "") + tail)
            }
        }
        return out
    }
    readonly property real measureRoom: Math.max(0, room - wordW - commaW - (shownWord !== "" ? wordSpace : 0))
    readonly property string chosenMeasure: {
        if (shownMeasure === "" || wordW > room + 0.5) return ""
        for (var i = 0; i < measureForms.length; ++i) if (drawnW(measureForms[i]) <= measureRoom + 0.5) return measureForms[i]
        if (/\d/.test(shownMeasure)) return ""
        return Ae.elideWords(shownMeasure, measureRoom, function (s) { return drawnW(s) })
    }
    readonly property bool measureShown: chosenMeasure !== ""
    readonly property bool cut: wordText.truncated || wordText.shortened || measureText.truncated || (shownMeasure !== "" && chosenMeasure !== shownMeasure)
    // one condition, one glyph and tone (v5): the census reads what the cell says with its glyph
    readonly property bool aeSaid: visible && (bad || refused || status === "limit" || status === "unreadable" || status === "cantUse")
    readonly property string saidText: fullText
    readonly property string saidGlyph: glyphFor[status] !== undefined ? glyphFor[status] : "clock"
    readonly property string saidTone: bad || refused ? "danger" : "plain"
    // a measure given to the cell must be drawn; the census fails the board when it is not
    readonly property var aeRules: visible && shownMeasure !== "" && !measureShown ? ["a measure given but not drawn: '" + shownMeasure + "'"] : []
    implicitWidth: Ae.icon + Ae.sp8 + wordW + (shownMeasure !== "" ? commaW + (shownWord !== "" ? wordSpace : 0) + Math.ceil(measureProbe.implicitWidth) : 0)
    implicitHeight: 18
    clip: false
    Accessible.ignored: true          // the row's accessible name says the whole status

    AeText { id: wordProbe; visible: false; text: Ae.nb(sc.shownWord); elide: Text.ElideNone }
    AeText { id: wordCommaProbe; visible: false; text: Ae.nb(sc.shownWord) + ","; elide: Text.ElideNone }
    AeText { id: measureProbe; visible: false; text: Ae.nb(sc.shownMeasure); tabular: true; elide: Text.ElideNone }
    AeText { id: spaceProbe; visible: false; text: "0 0"; tabular: true; elide: Text.ElideNone }
    AeText { id: pairProbe; visible: false; text: "00"; tabular: true; elide: Text.ElideNone }

    AeIcon {
        id: glyph
        anchors.verticalCenter: parent.verticalCenter
        iconName: sc.glyphFor[sc.status] !== undefined ? sc.glyphFor[sc.status] : "clock"
        reduceMotion: sc.reduceMotionShown
        color: Ae.ink(sc.glyphTone, sc.ground)
    }
    AeText {
        id: wordText
        x: Ae.icon + Ae.sp8
        anchors.verticalCenter: parent.verticalCenter
        text: Ae.nb(sc.fitWord !== "" ? sc.fitWord : sc.shownWord) + (sc.commaJoin && sc.measureShown ? "," : "")
        color: sc.bad || sc.refused ? Ae.ink("danger", sc.ground) : Ae.ink("text1", sc.ground)
        visible: text !== ""
        fullTextElsewhere: true
        shortened: sc.fitWord !== "" && sc.fitWord !== sc.shownWord
        width: Math.min(Math.ceil(implicitWidth), sc.room)
    }
    AeText {
        id: measureText
        visible: sc.measureShown
        x: wordText.x + (wordText.visible ? wordText.width + sc.wordSpace : 0)
        anchors.verticalCenter: parent.verticalCenter
        text: Ae.nb(sc.chosenMeasure)
        tabular: true
        fullTextElsewhere: true
        shortened: sc.chosenMeasure !== sc.shownMeasure
        color: sc.bad || sc.refused ? Ae.ink("danger", sc.ground) : Ae.ink("text2", sc.ground)
        width: Math.max(0, Math.min(Math.ceil(implicitWidth), sc.width - x))
    }
}
