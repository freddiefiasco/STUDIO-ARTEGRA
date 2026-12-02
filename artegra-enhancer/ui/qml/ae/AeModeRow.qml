import QtQuick
import QtQuick.Window

// Mode row: a 64 px pitch, every row the same. The mark (16) at the content line, the name in 13/500, at
// the right the time for the checked images in this mode (13/400 text2) and a quiet chevron; under it, one line of
// 12/400, the mode's job and its limits in words (text3; text2 on a body). Chosen: raised body, the 2 px accent bar at
// its left edge (NE1), mark and words text1. A click chooses the mode for the checked images and opens its settings in
// place.
//   disabled  the mode cannot be used now; the line says what to do ("Needs Repair installation."), the
//             tooltip and accessible description the cause and the place of the fix. The name and mark are dimmed
//             (text2 and text4; grayText in a contrast theme: P13).
//   dimmed    it can take none of the checked images; same look, but it still opens to read its settings.
//   busy      its files are being checked ("Checking Bolt's files…"): shown, not choosable, no request is sent.
//   error     a limit bites for the checked images: the limit kind (the warning glyph and text2, the tone that sentence
// takes everywhere; P11) and the consequence replace the job line ("1 of 4 is over 9 MP and stays in Redux."); the
// standing limits move to the tooltip.
// One line, always (v5): the line is never cut and never wraps. A line
// longer than the row's 220 px takes its one-line form (lineShort: the purpose and the first limit, or the consequence
// in fewer words, "3 images over 9 MP stay in Redux."), and the whole sentence moves to the tooltip and the accessible
// description; the standing limits that do not fit the job line are jobTip. A line that still needs two lines fails
// every board (aeRules), so the rows keep their pitch whatever they say.
// Busy always says what it waits for: busyText, or Ae.say.modeChecking when the caller gives none, so a busy row
// never draws a bare spinner and its accessible name never ends in an empty line.
// The rows of a panel are one radio group for the keyboard: one Tab stop (the chosen row, or the first that can
// be used), Up and Down move between the rows that can be used, Space or Enter chooses and opens.
// NE1 meets the inset focus ring flush: while the row has keyboard focus the bar sits just inside the ring, so it
// leaves no stubs above or below the ring. In a contrast theme the bar sits inside the highlight body, never on
// its outer edge, and hover is the highlight outline, never the fill chosen uses.
// Every tone is Ae.ink on the row's real body; on a highlight body in a contrast theme it is highlightText.
AeControl {
    id: mr
    stateWords: busy || error ? shownLine : ""
    property string mode: "standard"
    property string name: Ae.modeLabel(mode)
    property string jobLine: ""
    property string jobTip: ""
    property string lineShort: ""
    property string limitsTip: ""
    property string time: "Estimating…"
    property string busyText: ""
    property bool dimmed: false
    property string dimmedText: ""
    property string disabledLine: ""
    property string turboSketch: "B"
    // the row's pitch (opt-in): Ae.hModeRow, or 56 in a short panel, where the rows, the Halo Reduction
    // (beta) switch and the bands must share the floor's height; the words keep their places relative to the row's middle
    property int pitch: Ae.hModeRow
    readonly property real lift: (Ae.hModeRow - pitch) / 2
    readonly property real dpr: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
    readonly property bool body: chosen || down || (hovered && !blocked)
    readonly property bool quiet: disabled || dimmed
    readonly property color surface: chosen ? Ae.raised : (down ? Ae.raised : (body ? Ae.hoverOver(restGround) : restGround))
    readonly property string shownBusyText: busyText !== "" ? busyText : Ae.say.modeChecking
    readonly property string line: disabled ? (disabledLine !== "" ? disabledLine : disabledReason) : (busy ? shownBusyText : (dimmed ? dimmedText : (error ? errorText : jobLine)))
    // the line the row draws: the whole line when it fits one line at the row's width (measured as Text draws it,
    // D15), else its one-line form, whose whole sentence then moves to the tooltip
    // a limit's or a check's glyph leads the line it marks (v2 stacked it under the mark, so the mark column held two
    // glyphs); the line's room is what is left after it
    readonly property bool lineGlyph: (error && !disabled && !busy) || busy
    readonly property real lineRoom: width - 40 - Ae.sp4 - (lineGlyph ? Ae.icon + Ae.sp4 : 0)
    readonly property bool lineFits: lineMeter.implicitWidth <= lineRoom + 0.01
    readonly property string shownLine: lineFits || lineShort === "" ? line : lineShort
    readonly property bool shortened: shownLine !== line
    readonly property var aeRules: visible && lineText.lineCount > 1 ? ["a mode row's line on two lines"] : []
    readonly property int ringGap: Math.max(1, Math.round(2 * dpr))
    // the radio group: the other mode rows that share this row's parent
    function groupRows() {
        var out = [], kids = parent ? parent.children : []
        for (var i = 0; i < kids.length; ++i) if (kids[i] && kids[i].isModeRow === true && kids[i].visible) out.push(kids[i])
        return out
    }
    function usableRow(r) { return r && !r.disabled && !r.busy }
    readonly property bool tabStop: {
        // the focused row stays a tab stop until the focus leaves it (the list hides row by row when a mode opens;
        // Up and Down move the focus before the choice): Qt refuses to drop the focused item and warns
        if (!visible || activeFocus) return true
        var g = groupRows(), anyChosen = false
        for (var i = 0; i < g.length; ++i) if (g[i].chosen) anyChosen = true
        if (anyChosen) return chosen
        for (var j = 0; j < g.length; ++j) if (usableRow(g[j]) || j === g.length - 1) return g[j] === mr
        return true
    }
    function moveInGroup(dir) {
        var g = groupRows(), at = g.indexOf(mr)
        for (var i = at + dir; i >= 0 && i < g.length; i += dir) {
            if (usableRow(g[i])) { Ae.noteKeyboard(); g[i].forceActiveFocus(Qt.TabFocusReason); return true }
        }
        return false
    }
    readonly property bool isModeRow: true
    activeFocusOnTab: tabStop
    Keys.onUpPressed: (e) => { e.accepted = moveInGroup(-1) }
    Keys.onDownPressed: (e) => { e.accepted = moveInGroup(1) }
    readonly property bool lineMatters: disabled || error || dimmed
    // a limit is said in the limit kind (text2 and the warning glyph), the same tone it takes under the segmented
    // control and in the table, never danger (v5)
    errorKind: "limit"
    readonly property string lineTone: error && !disabled && !busy ? Ae.kindTone(errorKind) : "text3"
    readonly property bool aeSaid: visible && (error || disabled) && shownLine !== ""
    readonly property string saidText: shownLine
    readonly property string saidGlyph: error && !disabled && !busy ? Ae.kindGlyph(errorKind) : ""
    readonly property string saidTone: lineTone === "danger" ? "danger" : "plain"
    // the tooltip: the whole sentence when the row shows its one-line form, then the standing limits
    function joined(a, b) { return a === "" ? b : (b === "" ? a : a + " " + b) }
    tip: joined(shortened ? line : "", error ? limitsTip : jobTip)
    width: Ae.panelContent
    // one pitch on every row (Ae.hModeRow 64): the line is one line, so no row moves the rows under it
    implicitHeight: Math.max(pitch, lineText.y + lineText.height + 14 - lift)
    height: implicitHeight
    Accessible.role: Accessible.RadioButton
    a11yName: name + ", " + line + (time !== "" && !disabled && !busy ? ", " + time : "")
    Accessible.checkable: true
    Accessible.checked: chosen
    Accessible.description: tipText !== "" ? tipText : line
    Connections {
        target: mr.hoverArea
        function onClicked(mouse) { if (mr.dimmed && !mr.blocked) mr.activated() }
    }

    Rectangle {
        anchors.fill: parent
        visible: mr.body
        radius: Ae.rControl
        antialiasing: true
        color: mr.surface
        Rectangle { width: Ae.rControl; height: parent.height; color: parent.color }
    }
    Rectangle {
        objectName: "aePart"
        property string partName: "NE1 bar"
        property string partAgainst: "both sides"
        visible: mr.chosen
        // with keyboard focus NE1 sits just inside the inset ring, so the two never leave stubs
        x: mr.kbFocus ? (mr.ringGap + Ae.devPx("ring", mr.dpr)) / mr.dpr : Ae.cueInset(mr.dpr)
        y: mr.kbFocus ? (mr.ringGap + Ae.devPx("ring", mr.dpr)) / mr.dpr : Ae.cueInset(mr.dpr)
        width: Ae.devPx("bar", mr.dpr) / mr.dpr
        height: parent.height - 2 * y
        color: Ae.ink("accent", mr.surface)
    }
    AeHoverEdge { shown: mr.hovered && !mr.blocked && !mr.chosen && !mr.down }
    AeModeMark {
        x: Ae.sp12
        y: 14 - mr.lift
        mode: mr.mode
        turboSketch: mr.turboSketch
        chosen: mr.chosen
        color: mr.disabled || mr.dimmed ? Ae.ink("text4", mr.surface) : Ae.ink(mr.chosen || mr.hovered || mr.kbFocus ? "text1" : "text3", mr.surface)
        restColor: Ae.ink("text3", mr.surface)    // its motion starts from text2 on the chosen (raised) row, never text3
    }
    AeText {
        x: 40
        y: 12 - mr.lift
        role: "bodyStrong"
        text: mr.name
        color: mr.disabled && Ae.contrastTheme ? Ae.ink("text4", mr.surface) : Ae.ink(mr.quiet ? "text2" : "text1", mr.surface)
        width: mr.width - x - timeText.implicitWidth - 40
    }
    AeText {
        id: timeText
        anchors.right: chevron.left
        anchors.rightMargin: Ae.sp8
        y: 12 - mr.lift
        tabular: true
        text: mr.disabled || mr.busy ? "" : Ae.nb(mr.time)
        color: Ae.ink(mr.quiet ? "text3" : "text2", mr.surface)
        elide: Text.ElideNone
    }
    AeIcon {
        id: chevron
        anchors.right: parent.right
        anchors.rightMargin: Ae.sp8
        y: 13 - mr.lift
        iconName: "chevronRight"
        color: mr.disabled || mr.busy ? Ae.ink("text4", mr.surface) : Ae.ink(mr.body || mr.kbFocus ? "text1" : "text3", mr.surface)
    }
    AeIcon {
        visible: mr.lineGlyph
        x: 40
        y: 34 - mr.lift
        iconName: mr.busy ? "working" : Ae.kindGlyph(mr.errorKind)
        color: Ae.ink(mr.busy ? "text3" : mr.lineTone, mr.surface)
    }
    AeText {
        id: lineMeter
        visible: false
        role: "meta"
        text: Ae.nb(mr.line)
        elide: Text.ElideNone
    }
    AeText {
        id: lineText
        x: 40 + (mr.lineGlyph ? Ae.icon + Ae.sp4 : 0)
        y: 34 - mr.lift
        role: "meta"
        text: Ae.nb(mr.shownLine)
        mustShow: mr.lineMatters
        wrapMode: Text.Wrap
        color: Ae.ink(mr.lineTone, mr.surface)
        width: mr.lineRoom
    }
    AeFocusRing { shown: mr.kbFocus; inset: true; ground: mr.surface }
}
