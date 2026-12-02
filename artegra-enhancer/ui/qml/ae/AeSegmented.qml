import QtQuick
import QtQuick.Window

// Segmented control: a canvas track holding one cell per choice. The chosen cell is a raised body inset 2 px
// with a 1 px chosenEdge inside its edge (3.55:1 against the track) and its word in text1 at 500 against text2 at 400.
// Cells are sized by their words: each word, measured at 500 so choosing never reflows, gets at
// least 8 px each side, and what is left of the track is shared out equally. Bodies keep a 2 px gap between cells, so a
// hovered cell never merges with the chosen one.
// When the words cannot fit with that padding (the Look's five words, measured on the choices board, which prints the
// figures this render lays out), the control takes its select form: the same 32 px canvas well as AeSelect, the chosen word
// and a chevron; a click, Space, Enter or Alt+Down asks for its menu (openRequested; the screen places an AeMenu that
// lists every choice and says why a refused one is refused). Arrow keys step the choice in both forms, skipping cells
// that cannot be chosen.
// A cell that cannot be chosen keeps its word in text4 and says why on hover and on keyboard focus.
// Busy: the choice is locked; the line under the track says what it waits for. Error: the chosen value is refused for
// some of the checked images; the line says why, with the warning glyph (no red ring on the cell). The line wraps
// at its words and is never cut (mustShow); reserveLine keeps two lines' room in the panel and the control
// grows if a sentence needs a third. Its accessible name says the chosen value in both forms ("Scale, 2×").
// Contrast themes: the chosen cell is the highlight fill with no outer edge, a hovered cell keeps the track and draws
// the 2 px highlight outline, so the two never look alike on any palette.
AeControl {
    id: seg
    stateWords: busy ? busyText : (error ? errorText : "")
    property var cells: []
    property int current: 0
    property string label: ""
    property string busyText: ""
    property int forceHoverCell: -1
    property int tipCell: -1
    property bool reserveLine: false
    property bool forceSelectForm: false
    // Rows form: when the words do
    // not fit one row, a control that sets wrapRows lays its cells out in two rows (five: three over two), every choice
    // in sight with its state, as the design and its S13 sheet draw the Look, instead of the select form. Each row
    // shares its width as one row would; the rows sit 2 px apart inside the one track.
    property bool wrapRows: false
    // One grid (opt-in): every cell the same width, the column's, in one row or in the rows form, where
    // the second row's cells stand under the first row's first columns (Heavy and Extreme under Light and Default) and
    // the track stays one piece. Version 6 shared each row's width as one row would, so three cells of about 88 px sat
    // over two of 132: two grids in one ordered scale.
    property bool equalCells: false
    // The hovered cell's line in the owner's own line, not a floating tooltip (opt-in): lineHint is the
    // hovered cell's hint or reason, for the owner to draw where its line is; the control's tooltip is then only its
    // generalTip, shown while no cell is hovered.
    property bool hintInLine: false
    // Mixed: the checked images differ, so no cell is chosen and the label row says "Mixed"; an
    // arrow key or a click chooses a cell for all of them (Right or Down the first usable cell, Left or Up the last)
    property bool mixed: false
    // what the select form says when no cell is chosen and the value is not Mixed (the Look when its sliders were moved:
    // "Custom"; the select was blank)
    property string noneText: ""
    // the label row the panel draws over the track (24 px: the label at the left, "Mixed" at the right when mixed)
    property bool labelRow: false
    readonly property real rowH: labelRow ? 28 : 0       // 24 for the words and 4 clear of the track's focus ring
    readonly property int shownCurrent: mixed ? -1 : current
    readonly property real dpr: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
    readonly property real hair: Ae.devPx("line", dpr) / dpr
    readonly property int count: cells ? cells.length : 0
    readonly property int minPad: Ae.sp8
    readonly property real inner: width - 4 - 2 * Math.max(0, count - 1)
    // each word as Text draws it (D15): font metrics scaled by the ratio the words show drawn together.
    // v6 used the raw metrics, 11 % under the drawn width (the five Looks: 185 px measured, 208 drawn), so the control
    // chose its cell form between inner widths of 265 and 288 px, where the words need 288 with their padding
    readonly property string allWords: { var t = []; for (var i = 0; i < count; ++i) t.push(cells[i].text); return t.join(" ") }
    readonly property real drawScale: allWords !== "" && meter.advanceWidth(allWords) > 0 ? wordsProbe.implicitWidth / meter.advanceWidth(allWords) : 1
    readonly property var wordWs: {
        var out = []
        for (var i = 0; i < count; ++i) out.push(Math.ceil(meter.advanceWidth(cells[i].text) * drawScale))
        return out
    }
    readonly property real wordsW: { var t = 0; for (var i = 0; i < wordWs.length; ++i) t += wordWs[i]; return t }
    readonly property real maxWordW: { var m = 0; for (var i = 0; i < wordWs.length; ++i) m = Math.max(m, wordWs[i]); return m }
    readonly property bool oneRowFits: count > 0 && (equalCells ? (maxWordW + 2 * minPad) * count <= inner + 0.01
                                                                : wordsW + count * 2 * minPad <= inner + 0.01)
    readonly property bool rowsForm: wrapRows && !forceSelectForm && count > 3 && !oneRowFits
    readonly property bool selectForm: forceSelectForm || (!rowsForm && count > 0 && !oneRowFits)
    readonly property real share: count > 0 ? Math.max(0, (inner - wordsW - count * 2 * minPad) / count) : 0
    // the rows: [first, end) of each, the first row the longer (five: 0-3 and 3-5)
    readonly property int perRow: rowsForm ? Math.ceil(count / 2) : count
    function rowOf(i) { return rowsForm && i >= perRow ? 1 : 0 }
    readonly property real cellH: Ae.hControl - 4
    readonly property real trackH: rowsForm ? 2 * cellH + 2 + 4 : Ae.hControl
    // one grid: the columns' width when every cell is the same (perRow columns, 2 px apart, 2 px inside the track)
    readonly property real colW: (width - 4 - 2 * Math.max(0, perRow - 1)) / Math.max(1, perRow)
    function colOf(i) { return rowsForm && i >= perRow ? i - perRow : i }
    readonly property var cellXs: {
        var xs = []
        if (equalCells) {
            for (var e = 0; e < count; ++e) xs.push(Math.round((2 + colOf(e) * (colW + 2)) * dpr) / dpr)
            xs.push(width - 2 + 2)
            return xs
        }
        var rows = rowsForm ? [[0, perRow], [perRow, count]] : [[0, count]]
        for (var r = 0; r < rows.length; ++r) {
            var a = rows[r][0], b = rows[r][1], n = b - a, words = 0
            for (var k = a; k < b; ++k) words += wordWs[k]
            var inn = width - 4 - 2 * Math.max(0, n - 1), sh = n > 0 ? Math.max(0, (inn - words - n * 2 * minPad) / n) : 0, x = 2
            for (var j = a; j < b; ++j) { xs.push(Math.round(x * dpr) / dpr); x += wordWs[j] + 2 * minPad + sh + 2 }
        }
        xs.push(width - 2 + 2)
        return xs
    }
    function cellX(i) { return i < cellXs.length ? cellXs[i] : 0 }
    function cellY(i) { return 2 + rowOf(i) * (cellH + 2) }
    function cellW(i) {
        if (i + 1 >= cellXs.length) return 0
        if (equalCells) return colOf(i) === perRow - 1 ? (width - 2) - cellXs[i] : Math.round((2 + (colOf(i) + 1) * (colW + 2)) * dpr) / dpr - 2 - cellXs[i]
        var lastInRow = i === count - 1 || (rowsForm && i === perRow - 1)
        return lastInRow ? (width - 2) - cellXs[i] : cellXs[i + 1] - 2 - cellXs[i]
    }
    function cellAt(px, py) {
        var r = rowsForm && py !== undefined && py >= cellH + 3 ? 1 : 0
        for (var i = 0; i < count; ++i) if (rowOf(i) === r && px >= cellX(i) - 1 && px < cellX(i) + cellW(i) + 1) return i
        return -1
    }
    readonly property int hotCell: selectForm ? -1 : (forceHoverCell >= 0 ? forceHoverCell
                                   : (forceHover ? (Math.max(0, shownCurrent) + 1) % Math.max(1, count)
                                   : (hoverArea.containsMouse && hoverArea.mouseY >= rowH ? cellAt(hoverArea.mouseX, hoverArea.mouseY - rowH) : -1)))
    readonly property bool showLine: (busy && busyText !== "") || (error && errorText !== "")
    readonly property real lineRoom: reserveLine ? Math.max(2 * Ae.lineOf("meta"), showLine ? message.height : 0) : (showLine ? message.height : 0)
    readonly property color wellBody: chosen || (down && selectForm) ? Ae.raised : (hovered && !blocked && selectForm ? Ae.band : Ae.canvas)
    signal picked(int index, var value)
    signal openRequested()
    keyActivates: selectForm
    errorInTip: false
    onActivated: if (selectForm) openRequested()
    width: Ae.panelContent
    implicitHeight: rowH + trackH + (showLine || reserveLine ? Ae.sp4 + lineRoom : 0)
    height: implicitHeight
    // a refused cell says why; an available one may carry a hint (what a Look does), shown while it is hovered
    function cellTip(i) { return i >= 0 && cells[i] ? (cells[i].reason || cells[i].hint || "") : "" }
    // what the whole control is for, shown when no cell says more (the Look's "How much new detail the engine invents")
    property string generalTip: ""
    readonly property string lineHint: hintInLine ? cellTip(tipCell >= 0 ? tipCell : hotCell) : ""
    tip: hintInLine ? (hotCell >= 0 || tipCell >= 0 ? "" : generalTip) : ((tipCell >= 0 ? cellTip(tipCell) : cellTip(hotCell)) || generalTip)
    tipX: tipCell >= 0 ? cellX(tipCell) : (hotCell >= 0 ? cellX(hotCell) : 0)
    Accessible.role: selectForm ? Accessible.ComboBox : Accessible.Grouping
    a11yName: label + (mixed ? ", " + Ae.say.mixed : (count > 0 && current >= 0 && current < count ? ", " + cells[current].text : (noneText !== "" ? ", " + noneText : "")))

    function usable(i) { return i >= 0 && i < count && !(cells[i].reason) }
    function choose(i) { if (!blocked && usable(i) && (i !== current || mixed)) { if (!controlled) { mixed = false; current = i } picked(i, cells[i].value) } }
    function step(dir) {
        var from = mixed || current < 0 ? (dir > 0 ? -1 : count) : current
        for (var i = from + dir; i >= 0 && i < count; i += dir) if (usable(i)) { choose(i); return }
    }
    Keys.onLeftPressed: step(-1)
    Keys.onRightPressed: step(1)
    Keys.onUpPressed: step(-1)
    Keys.onDownPressed: (e) => { if (selectForm && (e.modifiers & Qt.AltModifier)) { if (!blocked) openRequested() } else step(1) }
    Connections {
        target: seg.hoverArea
        function onClicked(mouse) { if (!seg.selectForm && mouse.y >= seg.rowH) seg.choose(seg.cellAt(mouse.x, mouse.y - seg.rowH)) }
    }
    FontMetrics { id: meter; font: Ae.font("bodyStrong", true) }
    AeText { id: wordsProbe; visible: false; role: "bodyStrong"; tabular: true; text: seg.allWords; elide: Text.ElideNone }

    AeText {
        visible: seg.labelRow
        y: 3
        width: seg.width - (mixedWord.visible ? mixedWord.implicitWidth + Ae.sp8 : 0)
        text: seg.label
        color: Ae.ink(seg.disabled ? "text4" : (seg.hovered || seg.kbFocus ? "text1" : "text2"), seg.restGround)
    }
    AeText {
        id: mixedWord
        // said once: in the select form the value says Mixed, so the label row does not
        visible: seg.labelRow && seg.mixed && !seg.selectForm
        anchors.right: parent.right
        y: 3
        role: "meta"
        text: Ae.say.mixed
        elide: Text.ElideNone
        color: Ae.ink(seg.disabled ? "text4" : "text2", seg.restGround)
    }
    Rectangle {
        id: track
        y: seg.rowH
        width: parent.width
        height: seg.trackH
        radius: Ae.rControl
        antialiasing: true
        color: seg.selectForm ? seg.wellBody : Ae.canvas
        border.width: seg.selectForm && seg.chosen ? seg.hair : 0
        border.color: Ae.contrastTheme ? Ae.ink("text1", seg.wellBody) : Ae.chosenEdge
        Repeater {
            model: seg.selectForm ? 0 : seg.count
            Item {
                id: cell
                required property int index
                readonly property bool isChosen: index === seg.shownCurrent
                readonly property bool usable: seg.usable(index)
                readonly property bool hot: index === seg.hotCell && usable && !seg.blocked
                readonly property bool pressedHere: hot && seg.down
                readonly property color body: isChosen ? (seg.disabled ? Ae.band : Ae.raised) : (pressedHere ? Ae.raised : (hot ? Ae.hoverOver(Ae.canvas) : Ae.canvas))
                x: seg.cellX(index)
                y: seg.cellY(index)
                width: seg.cellW(index)
                height: seg.cellH
                Accessible.role: Accessible.RadioButton
                Accessible.name: seg.cells[index].text + (usable ? "" : ", unavailable")
                Accessible.checkable: true
                Accessible.checked: isChosen
                Accessible.description: seg.cells[index].reason || ""
                Rectangle {
                    anchors.fill: parent
                    radius: Ae.rInner
                    antialiasing: true
                    visible: cell.isChosen || cell.hot || cell.pressedHere
                    color: cell.body
                    border.width: cell.isChosen && !seg.disabled && !Ae.contrastTheme ? seg.hair : 0
                    border.color: Ae.chosenEdge
                }
                AeHoverEdge { shown: cell.hot && !cell.isChosen && !cell.pressedHere; radius: Ae.rInner }
                AeText {
                    anchors.centerIn: parent
                    role: cell.isChosen ? "bodyStrong" : "body"
                    tabular: true
                    elide: Text.ElideNone
                    text: seg.cells[cell.index].text
                    color: (seg.disabled || !cell.usable || (seg.busy && !cell.isChosen)) ? Ae.ink("text4", cell.body)
                           : Ae.ink(cell.isChosen || cell.hot ? "text1" : "text2", cell.body)
                }
            }
        }
        AeText {
            visible: seg.selectForm
            x: Ae.sp8
            width: parent.width - x - Ae.sp8 - Ae.icon - Ae.sp4
            anchors.verticalCenter: parent.verticalCenter
            text: seg.mixed ? Ae.say.mixed : (seg.count > 0 && seg.current >= 0 && seg.current < seg.count ? seg.cells[seg.current].text : seg.noneText)
            color: Ae.ink(seg.disabled ? "text4" : (seg.busy || seg.mixed ? "text2" : "text1"), seg.wellBody)
        }
        AeIcon {
            visible: seg.selectForm
            anchors.right: parent.right
            anchors.rightMargin: Ae.sp8
            anchors.verticalCenter: parent.verticalCenter
            // one spinner for one wait: when the message line says what it waits for, the field keeps its chevron
            iconName: seg.busy && !seg.showLine ? "working" : (seg.chosen ? "chevronUp" : "chevronDown")
            color: seg.disabled ? Ae.ink("text4", seg.wellBody)
                   : Ae.ink(seg.hovered || seg.chosen || seg.down || seg.kbFocus ? "text1" : "text2", seg.wellBody)
        }
    }
    AeMessageLine {
        id: message
        visible: seg.showLine
        y: seg.rowH + seg.trackH + Ae.sp4
        width: seg.width
        busy: seg.busy
        ground: seg.restGround
        text: seg.busy ? seg.busyText : seg.errorText
        kind: seg.errorKind
    }
    AeFocusRing { target: track; shown: seg.kbFocus }
}
