import QtQuick

// Activity row: one entry in the Activity window's plain timeline: the clock time (12 px, tabular,
// text3), a glyph, what happened in plain words (13 px text1) and, when "Show technical details" is on, the engine's
// own line under it (12 px text3). Failures take the danger glyph and say what to do. Not interactive: the window's
// "Problems only", "Show technical details" and Copy act on the whole list.
// The glyph says what happened: added (add), started (play), done (check), failed (failed), warning
// (warning, also for a batch that finished with failures). A past event never wears the working spinner, and the
// activity pulse stays on the control that opens this window. info has no glyph; its column stays, so lines align.
Item {
    id: ar
    property string time: ""
    property string kind: "info"      // info, added, started, done, failed, warning
    property string text: ""
    property string technical: ""
    property bool showTechnical: false
    property color ground: Ae.panel
    // one condition, one glyph: failed, warning and done take their kind's glyph and tone (Ae.kinds)
    readonly property string glyph: ({ info: "", added: "add", started: "play", done: Ae.kindGlyph("done"), failed: Ae.kindGlyph("failed"),
                                       warning: Ae.kindGlyph("warning") })[kind] || ""
    readonly property bool aeSaid: kind === "failed" || kind === "warning" || kind === "done"
    readonly property string saidText: text
    readonly property string saidGlyph: glyph
    readonly property string saidTone: kind === "failed" ? "danger" : "plain"
    width: 560
    implicitHeight: Math.max(32, col.height + 12)
    height: implicitHeight
    Accessible.role: Accessible.ListItem
    Accessible.name: time + ", " + text
    AeText { x: 0; y: 7; width: 64; role: "meta"; tabular: true; text: ar.time; color: Ae.ink("text3", ar.ground) }
    AeIcon {
        x: 72
        y: 7
        iconName: ar.glyph
        color: Ae.ink(ar.kind === "failed" ? "danger" : (ar.kind === "done" ? "text1" : (ar.kind === "warning" ? "text2" : "text3")), ar.ground)
    }
    Column {
        id: col
        x: 72 + Ae.icon + Ae.sp8
        y: 6
        width: ar.width - x
        spacing: 2
        AeLines { words: Ae.nb(ar.text); color: Ae.ink(ar.kind === "failed" ? "danger" : "text1", ar.ground); width: parent.width; wrapMode: Text.Wrap; elide: Text.ElideNone }
        AeLines { visible: ar.showTechnical && ar.technical !== ""; role: "meta"; words: Ae.nb(ar.technical); color: Ae.ink("text3", ar.ground); width: parent.width; wrapMode: Text.Wrap; elide: Text.ElideNone }
    }
}
