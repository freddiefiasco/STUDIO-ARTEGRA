import QtQuick

// File table: the header, the rows and the scroll track, under the canvas on
// the panel tone. The header is one row of AeTableHeaderCell: the check-all box (mixed when some are checked), then a
// cell per column from Ae.tableFull or Ae.tableCompact (the same widths the rows use), sorted by a chevron, never by
// colour; Status is a filter menu with counts. The rows are a ListView (virtualised: only visible rows exist), each an
// AeTableRow; a version row sits under its source. The scroll track shows whenever the rows overflow.
// rows: [{ name, thumb, thumbState, note, input, scale, output, mode, look, status, statusWord, measure, statusSentence, time,
//          checked, chosen, busy, error, progress, passBoundary, version }].
// Its form follows its own width (v5; V11): the full set from 1400 px (Ae.tableFullFrom), so widening the window never
// gives a name less room than the compact set gave it; the compact set from 984; under 984 the two-line list
// (Ae.tableListBelow), whose header keeps the check-all box, Image and the Status filter.
// The header's cells take the rows' widths, the scroll track's 12 px included, so a right-aligned heading ends where
// its values end (the census checks heading against values). Each row is told its neighbours' names, so a cut
// name keeps the word that tells it from them.
// States live on its parts: header cells (hover, press, focus, sorted), rows (every row state), the check-all box.
Item {
    id: table
    property var rows: []
    readonly property bool list: width < Ae.tableListBelow
    readonly property bool compact: !list && width < Ae.tableFullFrom
    property string sortKey: "image"
    property bool ascending: true
    property string statusFilter: "All"
    property int focusRow: -1
    readonly property var cols: compact || list ? Ae.tableCompact : Ae.tableFull
    readonly property real rowW: table.width - (bar.visible ? 12 : 0)
    readonly property real fixedW: { var t = 0; for (var i = 0; i < cols.length; ++i) if (cols[i][1] > 0) t += cols[i][1]; return t }
    readonly property int checkedCount: { var n = 0; for (var i = 0; i < rows.length; ++i) if (rows[i].checked) ++n; return n }
    // the rows a check can be on: a version row is never checked, so Check all counts the image rows only
    // (with stacked versions it showed Mixed with every image checked, and could never uncheck them)
    readonly property int checkableCount: { var n = 0; for (var i = 0; i < rows.length; ++i) if (!rows[i].version) ++n; return n }
    // a file that can't be read is not ready: it is left out of the ready count the cost band and commit use
    readonly property int readyCount: { var n = 0; for (var i = 0; i < rows.length; ++i) if ((rows[i].status || "ready") === "ready" && rows[i].thumbState !== "unreadable" && !rows[i].version) ++n; return n }
    readonly property real rowH: list ? Ae.hListRow : Ae.hRow
    signal sortRequested(string key)
    signal filterRequested(var cell)      // the Status header cell, so its menu opens at it
    signal checkAll(bool on)
    // a row's acts, for the screen that owns the table (v6 screens): click (with its modifier keys), its checkbox, its
    // menu (the "more" button or a right-click), its open-folder button, and the arrow keys between rows
    signal rowClicked(int index, int modifiers)
    signal rowCheckToggled(int index, bool on)
    signal rowMenuRequested(int index, real x, real y)
    // the same menu with its trigger: the row's "⋯" button, or the row and the pointer for a right-click, so the
    // window places the menu on the control it was opened from
    signal rowMenuFrom(int index, Item trigger, real x, real y, bool pointer)
    property int menuRow: -1                // the row whose menu is open (the screen sets and clears it)
    signal rowOpenFolder(int index)
    signal rowStep(int index, int dir)
    readonly property alias view: rowsView
    width: 1624
    height: Ae.hRow + Math.min(rows.length, 8) * rowH
    Accessible.role: Accessible.Table
    Accessible.name: "Images, " + rows.length + ", " + checkedCount + " checked"

    Rectangle { anchors.fill: parent; color: Ae.panel }
    Row {
        id: header
        width: table.rowW
        height: Ae.hRow
        Item {
            width: 40
            height: Ae.hRow
            AeCheckBox {
                x: (40 - Ae.check) / 2
                anchors.verticalCenter: parent.verticalCenter
                accessibleName: "Check all"
                chosen: table.checkableCount > 0 && table.checkedCount === table.checkableCount
                mixed: table.checkedCount > 0 && table.checkedCount < table.checkableCount
                onToggled: (on) => table.checkAll(on)
            }
        }
        Repeater {
            model: table.list ? 0 : table.cols.length - 1
            AeTableHeaderCell {
                id: headCell
                required property int index
                readonly property var col: table.cols[index + 1]
                objectName: col[0] === "status" ? "statusFilter" : "header_" + col[0]
                width: col[1] > 0 ? col[1] : table.rowW - table.fixedW
                label: col[2]
                visible: col[2] !== ""
                alignRight: ["input", "scale", "output", "time"].indexOf(col[0]) >= 0
                columnKey: col[0]
                filter: col[0] === "status"
                filterValue: table.statusFilter
                chosen: !filter && table.sortKey === col[0]
                ascending: table.ascending
                onActivated: filter ? table.filterRequested(headCell) : table.sortRequested(col[0])
            }
        }
        // the list form's header: Image, then the Status filter over the status
        AeTableHeaderCell {
            visible: table.list
            width: 44 + 172 + Ae.sp12
            label: "Image"
            columnKey: "image"
            chosen: table.sortKey === "image"
            ascending: table.ascending
            onActivated: table.sortRequested("image")
        }
        AeTableHeaderCell {
            id: listStatusCell
            objectName: "statusFilter"
            visible: table.list
            width: Math.max(0, table.rowW - 40 - (44 + 172 + Ae.sp12) - 72)
            label: "Status"
            columnKey: "status"
            filter: true
            filterValue: table.statusFilter
            onActivated: table.filterRequested(listStatusCell)
        }
    }
    Rectangle { y: Ae.hRow - 1; width: table.width; height: 1; color: Ae.line }
    // The rows as a keyed model: a row's key (rows[i].key: its image id, or its version's; its place when it has
    // none) stays with its delegate, so a change of how many rows there are (an image added, a filter while a batch runs,
    // a version row) inserts, removes or moves only those rows. With a count for a model, every change of the count made
    // every delegate again: the list jumped to its top and the focused row became the first, whose next arrow key viewed
    // the second image. The unchanged case, every poll, makes no model change at all.
    ListModel { id: keyModel }
    function rowKey(r, i) { return r && r.key !== undefined && r.key !== null && String(r.key) !== "" ? String(r.key) : "#" + i }
    // the rows' delegates are laid out at once, as the count model's were, so a row exists for whoever asks for it next
    // (itemAtIndex) without waiting for a frame
    // A focused row that goes (removed with the Delete key, hidden by a filter) gives the focus to the row now in its
    // place, so the keyboard is never left on nothing; a focused row that stays keeps it.
    function syncKeys() {
        var focusAt = -1, focusKey = ""
        if (rowsView.activeFocus) for (var i = 0; i < keyModel.count && focusAt < 0; ++i) {
            var it = rowsView.itemAtIndex(i)
            if (it && it.activeFocus) { focusAt = i; focusKey = keyModel.get(i).key }
        }
        syncModel()
        rowsView.forceLayout()
        if (focusAt < 0 || keyModel.count === 0) return
        for (var k = 0; k < keyModel.count; ++k) if (keyModel.get(k).key === focusKey) return
        var to = Math.min(focusAt, keyModel.count - 1)
        rowsView.positionViewAtIndex(to, ListView.Contain)
        rowsView.forceLayout()
        var next = rowsView.itemAtIndex(to)
        if (next) next.forceActiveFocus(Qt.TabFocusReason)
    }
    function syncModel() {
        var want = []
        for (var i = 0; i < rows.length; ++i) want.push(rowKey(rows[i], i))
        if (keyModel.count === want.length) {
            var same = true
            for (var j = 0; j < want.length && same; ++j) same = keyModel.get(j).key === want[j]
            if (same) return
        }
        var wanted = {}
        for (var w = 0; w < want.length; ++w) wanted[want[w]] = true
        for (var r = keyModel.count - 1; r >= 0; --r) if (!wanted[keyModel.get(r).key]) keyModel.remove(r)
        for (var t = 0; t < want.length; ++t) {
            if (t < keyModel.count && keyModel.get(t).key === want[t]) continue
            var from = -1
            for (var s = t + 1; s < keyModel.count && from < 0; ++s) if (keyModel.get(s).key === want[t]) from = s
            if (from >= 0) keyModel.move(from, t, 1)
            else keyModel.insert(t, { key: want[t] })
        }
    }
    onRowsChanged: syncKeys()
    Component.onCompleted: syncKeys()
    ListView {
        id: rowsView
        readonly property bool aeScrolls: true        // its clip is the list scrolling: rows past it are under the track
        onContentYChanged: Ae.layoutTick++             // a focused row's ring and bar find their device pixels again
        y: Ae.hRow
        width: table.rowW
        height: table.height - Ae.hRow
        clip: true
        model: keyModel
        boundsBehavior: Flickable.StopAtBounds
        delegate: AeTableRow {
            required property int index
            // (while the model catches up with new rows, an index can be past them for a moment: an empty row then)
            readonly property var r: table.rows[index] || ({})
            width: rowsView.width
            compact: table.compact
            list: table.list
            name: r.name || ""
            neighbours: [index > 0 && table.rows[index - 1] ? table.rows[index - 1].name : "",
                         index + 1 < table.rows.length && table.rows[index + 1] ? table.rows[index + 1].name : ""].concat(r.alike || [])
            thumb: r.thumb || ""
            thumbState: r.thumbState || ""
            statusSentence: r.statusSentence || ""
            note: r.note || ""
            input: r.input || ""
            scale: r.scale || ""
            output: r.output || ""
            mode: r.mode || "standard"
            look: r.look || ""
            halo: r.halo || ""
            status: r.status || "ready"
            statusWord: r.statusWord || ""
            measure: r.measure || ""
            time: r.time || ""
            timeShort: r.timeShort || ""
            checked: !!r.checked
            chosen: !!r.chosen
            busy: !!r.busy
            error: !!r.error
            version: !!r.version
            progress: r.progress || 0
            passBoundary: r.passBoundary !== undefined ? r.passBoundary : -1
            forceFocus: table.focusRow === index
            controlled: true
            // the row a menu was opened for keeps its hover look while the menu is open
            forceHover: !!r.hover || table.menuRow === index
            onActivated: table.rowClicked(index, clickModifiers)
            onCheckToggled: (on) => table.rowCheckToggled(index, on)
            onMenuRequested: { table.rowMenuFrom(index, moreButton, 0, 0, false); table.rowMenuRequested(index, width - 40, height) }
            onOpenFolder: table.rowOpenFolder(index)
            Keys.onUpPressed: table.rowStep(index, -1)
            Keys.onDownPressed: table.rowStep(index, 1)
            MouseArea {
                anchors.fill: parent
                acceptedButtons: Qt.RightButton
                onClicked: (m) => { table.rowMenuFrom(index, parent, m.x, m.y, true); table.rowMenuRequested(index, m.x, m.y) }
            }
        }
    }
    // the time row i draws (null while its delegate is not made), for the capture's clock gate
    function drawnTime(i) { var it = rowsView.itemAtIndex(i); return it ? it.drawnTime : null }
    AeScrollBar {
        id: bar
        x: table.width - 12
        y: Ae.hRow
        height: rowsView.height
        visible: rowsView.contentHeight > rowsView.height + 0.5
        size: rowsView.visibleArea.heightRatio
        position: rowsView.visibleArea.yPosition
        onMoved: (p) => rowsView.contentY = p * rowsView.contentHeight
    }
}
